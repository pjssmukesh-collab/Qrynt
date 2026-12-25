from datetime import datetime, timezone
import logging
import re

import pandas as pd
from sqlalchemy import Engine, MetaData, Table, inspect, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.db.models.ingestion import Dataset
from app.db.models.schema_metadata import (
    SchemaColumn,
    SchemaRelationship,
    SchemaTable,
)
from app.db.models.user import User
from app.schemas.schema_metadata import (
    SchemaAnalyzeRequest,
    SchemaOverviewResponse,
    SchemaRelationshipCreateRequest,
    SchemaRelationshipResponse,
    SchemaRelationshipUpdateRequest,
    SchemaTableResponse,
    SchemaTableUpdateRequest,
)
from app.services.auth_service import assert_owner_or_admin, scoped_owner_id
from app.services.etl_engine import _infer_column_type
from app.services.exceptions import IngestionValidationError, ResourceNotFoundError
from app.services.table_storage import _to_json_safe_value

logger = logging.getLogger(__name__)

_MAX_SAMPLE_VALUES = 5
_MAX_SAMPLE_RECORDS = 5


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _get_bind_engine(db: Session) -> Engine:
    bind = db.get_bind()
    if not isinstance(bind, Engine):
        return bind.engine
    return bind


def _singularize(name: str) -> str:
    lowered = name.strip().lower()
    if lowered.endswith("ies") and len(lowered) > 4:
        return lowered[:-3] + "y"
    if lowered.endswith("s") and not lowered.endswith("ss") and len(lowered) > 2:
        return lowered[:-1]
    return lowered


def _table_stem(display_name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_]+", "_", display_name.strip().lower()).strip("_")
    cleaned = re.sub(r"_cleaned_v\d+$", "", cleaned)
    return cleaned


def _detect_candidate_primary_key(
    df: pd.DataFrame, explicit_pks: list[str]
) -> list[str]:
    if explicit_pks:
        return explicit_pks

    row_count = len(df)
    if row_count == 0:
        return []

    best_col: str | None = None
    best_score = -1

    for col in df.columns:
        series = df[col]
        if pd.api.types.is_float_dtype(series.dtype) or pd.api.types.is_bool_dtype(
            series.dtype
        ):
            continue
        if series.isna().any():
            continue
        if series.nunique(dropna=True) != row_count:
            continue

        col_lower = str(col).lower()
        if col_lower == "id":
            score = 3
        elif col_lower.endswith("_id") or col_lower.endswith("_key"):
            score = 2
        elif col_lower.endswith("_code"):
            score = 1
        else:
            score = 0

        if score > best_score and score > 0:
            best_score = score
            best_col = str(col)

    return [best_col] if best_col else []


def _build_column_description(
    col_name: str,
    semantic_type: str,
    is_pk: bool,
    is_fk: bool,
    unique_count: int,
    null_count: int,
) -> str:
    roles: list[str] = []
    if is_pk:
        roles.append("primary key")
    if is_fk:
        roles.append("foreign key")
    role_prefix = f"{' & '.join(roles).capitalize()}; " if roles else ""
    return (
        f"{role_prefix}{semantic_type} column '{col_name}' with "
        f"{unique_count} unique value(s) and {null_count} null(s)."
    )


def _analyze_single_dataset(
    db: Session, engine: Engine, dataset: Dataset
) -> SchemaTable:
    """Inspect a stored dataset table and persist its SchemaTable and SchemaColumn rows."""
    effective_schema = (
        dataset.target_schema if engine.dialect.name == "postgresql" else None
    )
    inspector = inspect(db.connection())

    try:
        sa_cols = inspector.get_columns(
            dataset.target_table_name, schema=effective_schema
        )
        pk_info = inspector.get_pk_constraint(
            dataset.target_table_name, schema=effective_schema
        )
        explicit_pks = list(pk_info.get("constrained_columns") or [])
        fk_infos = inspector.get_foreign_keys(
            dataset.target_table_name, schema=effective_schema
        )
    except SQLAlchemyError as exc:
        raise IngestionValidationError(
            f"Unable to inspect table '{dataset.target_table_name}' for dataset '{dataset.name}'."
        ) from exc

    explicit_fk_cols = {
        col_name
        for fk in fk_infos
        for col_name in (fk.get("constrained_columns") or [])
    }

    metadata = MetaData()
    table = Table(
        dataset.target_table_name,
        metadata,
        schema=effective_schema,
        autoload_with=db.connection(),
    )
    result = db.execute(select(table))
    col_names = list(result.keys())
    rows = result.fetchall()

    df = pd.DataFrame(rows, columns=col_names)
    row_count = int(len(df))
    column_count = int(len(col_names))
    pk_cols = _detect_candidate_primary_key(df, explicit_pks)

    sample_records = [
        {col: _to_json_safe_value(val) for col, val in zip(col_names, row)}
        for row in rows[:_MAX_SAMPLE_RECORDS]
    ]

    sa_type_map = {c["name"]: str(c["type"]) for c in sa_cols}
    sa_nullable_map = {c["name"]: bool(c.get("nullable", True)) for c in sa_cols}

    existing = db.scalar(
        select(SchemaTable)
        .options(selectinload(SchemaTable.columns))
        .where(SchemaTable.dataset_id == dataset.id)
    )

    existing_col_descriptions = (
        {c.column_name: c.description for c in existing.columns} if existing else {}
    )

    if existing is None:
        schema_table = SchemaTable(
            dataset_id=dataset.id,
            schema_name=dataset.target_schema,
            table_name=dataset.target_table_name,
            display_name=dataset.name,
            description=(
                f"{dataset.dataset_kind.capitalize()} table '{dataset.name}' "
                f"({row_count} rows, {column_count} columns) from {dataset.source_type}."
            ),
            row_count=row_count,
            column_count=column_count,
            primary_key_columns=pk_cols,
            sample_records=sample_records,
            analyzed_at=_utc_now(),
        )
        db.add(schema_table)
        db.flush()
    else:
        schema_table = existing
        schema_table.schema_name = dataset.target_schema
        schema_table.table_name = dataset.target_table_name
        schema_table.display_name = dataset.name
        if not schema_table.description:
            schema_table.description = (
                f"{dataset.dataset_kind.capitalize()} table '{dataset.name}' "
                f"({row_count} rows, {column_count} columns) from {dataset.source_type}."
            )
        schema_table.row_count = row_count
        schema_table.column_count = column_count
        schema_table.primary_key_columns = pk_cols
        schema_table.sample_records = sample_records
        schema_table.analyzed_at = _utc_now()
        schema_table.columns.clear()
        db.flush()

    for idx, col_name in enumerate(col_names):
        series = df[col_name] if col_name in df.columns else pd.Series(dtype="object")
        null_count = int(series.isna().sum()) if row_count else 0
        null_pct = round((null_count / row_count) * 100, 2) if row_count else 0.0
        unique_count = int(series.nunique(dropna=True)) if row_count else 0
        semantic_type, _ = _infer_column_type(series)
        samples = [
            _to_json_safe_value(v)
            for v in series.dropna().drop_duplicates().head(_MAX_SAMPLE_VALUES).tolist()
        ]

        is_pk = col_name in pk_cols
        is_fk = col_name in explicit_fk_cols
        data_type = sa_type_map.get(col_name, str(series.dtype))
        is_nullable = sa_nullable_map.get(col_name, True)

        description = existing_col_descriptions.get(
            col_name
        ) or _build_column_description(
            col_name=col_name,
            semantic_type=semantic_type,
            is_pk=is_pk,
            is_fk=is_fk,
            unique_count=unique_count,
            null_count=null_count,
        )

        schema_table.columns.append(
            SchemaColumn(
                column_name=col_name,
                data_type=data_type,
                semantic_type=semantic_type,
                is_nullable=is_nullable,
                is_primary_key=is_pk,
                is_foreign_key=is_fk,
                unique_count=unique_count,
                null_count=null_count,
                null_percentage=null_pct,
                sample_values=samples,
                description=description,
                ordinal_position=idx,
            )
        )

    db.flush()
    return schema_table


def _load_column_values(
    db: Session, engine: Engine, table: SchemaTable, column_name: str
) -> list[str]:
    effective_schema = (
        table.schema_name if engine.dialect.name == "postgresql" else None
    )
    metadata = MetaData()
    sa_table = Table(
        table.table_name,
        metadata,
        schema=effective_schema,
        autoload_with=db.connection(),
    )
    if column_name not in sa_table.c:
        return []
    rows = db.execute(
        select(sa_table.c[column_name])
        .where(sa_table.c[column_name].is_not(None))
        .limit(5000)
    ).scalars()
    return [str(v).strip() for v in rows if v is not None]


def _are_types_compatible(type_a: str, type_b: str) -> bool:
    numeric = {"integer", "float"}
    if type_a in numeric and type_b in numeric:
        return True
    return type_a == type_b


def _detect_relationships(
    db: Session,
    engine: Engine,
    schema_tables: list[SchemaTable],
    dataset_map: dict[str, Dataset],
) -> None:
    """Detect candidate relationships across analyzed SchemaTable entries."""
    # Remove previously auto-detected (unreviewed) relationships for these tables
    table_ids = [t.id for t in schema_tables]
    if not table_ids:
        return

    existing_rels = list(
        db.scalars(
            select(SchemaRelationship).where(
                SchemaRelationship.source_table_id.in_(table_ids),
                SchemaRelationship.target_table_id.in_(table_ids),
            )
        ).all()
    )

    preserved_keys: set[tuple[str, str, str, str]] = set()
    for rel in existing_rels:
        if rel.status in ("confirmed", "rejected") or rel.detection_method == "manual":
            preserved_keys.add(
                (
                    rel.source_table_id,
                    rel.source_column,
                    rel.target_table_id,
                    rel.target_column,
                )
            )
        else:
            db.delete(rel)
    db.flush()

    value_cache: dict[tuple[str, str], set[str]] = {}

    def get_values(t: SchemaTable, col: str) -> set[str]:
        key = (t.id, col)
        if key not in value_cache:
            value_cache[key] = set(_load_column_values(db, engine, t, col))
        return value_cache[key]

    for source_table in schema_tables:
        source_ds = dataset_map.get(source_table.dataset_id)
        for target_table in schema_tables:
            if source_table.id == target_table.id:
                continue
            target_ds = dataset_map.get(target_table.dataset_id)

            # Skip direct parent/child raw-vs-processed pairs of the same dataset
            if source_ds and target_ds:
                if (
                    source_ds.parent_dataset_id == target_ds.id
                    or target_ds.parent_dataset_id == source_ds.id
                ):
                    continue

            target_stem = _singularize(_table_stem(target_table.display_name))
            target_pk_cols = [c for c in target_table.columns if c.is_primary_key]
            if not target_pk_cols:
                continue

            for target_col in target_pk_cols:
                expected_fk_names = {f"{target_stem}_{target_col.column_name}"}
                if target_col.column_name != "id":
                    expected_fk_names.add(target_col.column_name)

                for source_col in source_table.columns:
                    if source_col.column_name.lower() not in expected_fk_names:
                        continue
                    if not _are_types_compatible(
                        source_col.semantic_type, target_col.semantic_type
                    ):
                        continue

                    rel_key = (
                        source_table.id,
                        source_col.column_name,
                        target_table.id,
                        target_col.column_name,
                    )
                    if rel_key in preserved_keys:
                        continue

                    src_vals = get_values(source_table, source_col.column_name)
                    tgt_vals = get_values(target_table, target_col.column_name)

                    if src_vals and tgt_vals:
                        overlap = len(src_vals & tgt_vals) / len(src_vals)
                        if overlap < 0.5:
                            continue
                        confidence = round(min(0.99, 0.65 + 0.35 * overlap), 2)
                        method = "naming_and_overlap"
                    else:
                        confidence = 0.6
                        method = "naming_convention"

                    rel_type = (
                        "one_to_one"
                        if source_col.is_primary_key
                        or (
                            source_table.row_count > 0
                            and source_col.unique_count == source_table.row_count
                            and source_col.null_count == 0
                        )
                        else "many_to_one"
                    )

                    db.add(
                        SchemaRelationship(
                            source_table_id=source_table.id,
                            source_column=source_col.column_name,
                            target_table_id=target_table.id,
                            target_column=target_col.column_name,
                            relationship_type=rel_type,
                            detection_method=method,
                            confidence=confidence,
                            status="detected",
                            notes=(
                                f"Auto-detected via {method.replace('_', ' ')} "
                                f"({int(confidence * 100)}% confidence)."
                            ),
                        )
                    )
                    source_col.is_foreign_key = True
                    preserved_keys.add(rel_key)

    db.flush()


def analyze_schemas(
    db: Session,
    request: SchemaAnalyzeRequest | None = None,
    current_user: User | None = None,
) -> SchemaOverviewResponse:
    """Analyze completed datasets, store schema metadata, and detect relationships."""
    owner_filter = scoped_owner_id(current_user)
    stmt = select(Dataset).where(Dataset.status == "completed").order_by(
        Dataset.created_at.asc()
    )
    if owner_filter is not None:
        stmt = stmt.where(Dataset.owner_id == owner_filter)
    if request and request.dataset_ids:
        stmt = stmt.where(Dataset.id.in_(request.dataset_ids))

    datasets = list(db.scalars(stmt).all())
    engine = _get_bind_engine(db)

    analyzed_tables: list[SchemaTable] = []
    dataset_map: dict[str, Dataset] = {}
    for ds in datasets:
        schema_table = _analyze_single_dataset(db, engine, ds)
        analyzed_tables.append(schema_table)
        dataset_map[ds.id] = ds

    # Detect relationships only within the user's own tables (or all tables for admin)
    tables_stmt = select(SchemaTable).options(selectinload(SchemaTable.columns))
    ds_all_stmt = select(Dataset)
    if owner_filter is not None:
        owned_ds_ids = select(Dataset.id).where(Dataset.owner_id == owner_filter)
        tables_stmt = tables_stmt.where(SchemaTable.dataset_id.in_(owned_ds_ids))
        ds_all_stmt = ds_all_stmt.where(Dataset.owner_id == owner_filter)

    all_tables = list(db.scalars(tables_stmt).all())
    all_datasets = {ds.id: ds for ds in db.scalars(ds_all_stmt).all()}
    _detect_relationships(db, engine, all_tables, all_datasets)

    db.commit()
    return get_schema_overview(db, current_user=current_user)


def _serialize_relationship(
    rel: SchemaRelationship, table_map: dict[str, SchemaTable]
) -> SchemaRelationshipResponse:
    src = table_map.get(rel.source_table_id)
    tgt = table_map.get(rel.target_table_id)
    return SchemaRelationshipResponse(
        id=rel.id,
        source_table_id=rel.source_table_id,
        source_table_name=src.table_name if src else None,
        source_display_name=src.display_name if src else None,
        source_column=rel.source_column,
        target_table_id=rel.target_table_id,
        target_table_name=tgt.table_name if tgt else None,
        target_display_name=tgt.display_name if tgt else None,
        target_column=rel.target_column,
        relationship_type=rel.relationship_type,  # type: ignore[arg-type]
        detection_method=rel.detection_method,  # type: ignore[arg-type]
        confidence=rel.confidence,
        status=rel.status,  # type: ignore[arg-type]
        notes=rel.notes,
        created_at=rel.created_at,
        updated_at=rel.updated_at,
    )


def get_schema_overview(
    db: Session, current_user: User | None = None
) -> SchemaOverviewResponse:
    """Return stored schema tables, columns, and relationships authorized for current_user."""
    owner_filter = scoped_owner_id(current_user)
    tables_stmt = (
        select(SchemaTable)
        .options(selectinload(SchemaTable.columns))
        .order_by(SchemaTable.created_at.desc())
    )
    if owner_filter is not None:
        owned_ds_ids = select(Dataset.id).where(Dataset.owner_id == owner_filter)
        tables_stmt = tables_stmt.where(SchemaTable.dataset_id.in_(owned_ds_ids))

    tables = list(db.scalars(tables_stmt).all())
    table_map = {t.id: t for t in tables}

    rel_stmt = select(SchemaRelationship).order_by(
        SchemaRelationship.confidence.desc(),
        SchemaRelationship.created_at.desc(),
    )
    if owner_filter is not None:
        allowed_ids = list(table_map.keys())
        if allowed_ids:
            rel_stmt = rel_stmt.where(
                SchemaRelationship.source_table_id.in_(allowed_ids),
                SchemaRelationship.target_table_id.in_(allowed_ids),
            )
        else:
            rel_stmt = rel_stmt.where(SchemaRelationship.id == "")

    relationships = list(db.scalars(rel_stmt).all())

    total_columns = sum(len(t.columns) for t in tables)
    return SchemaOverviewResponse(
        total_tables=len(tables),
        total_columns=total_columns,
        total_relationships=len(relationships),
        tables=[SchemaTableResponse.model_validate(t) for t in tables],
        relationships=[
            _serialize_relationship(r, table_map) for r in relationships
        ],
    )


def get_schema_table(
    db: Session, table_id: str, current_user: User | None = None
) -> SchemaTable:
    table = db.scalar(
        select(SchemaTable)
        .options(selectinload(SchemaTable.columns))
        .where(SchemaTable.id == table_id)
    )
    if table is None:
        raise ResourceNotFoundError(f"Schema table '{table_id}' not found.")
    if current_user is not None and current_user.role != "admin":
        ds = db.get(Dataset, table.dataset_id)
        assert_owner_or_admin(ds.owner_id if ds else None, current_user, "schema table")
    return table


def update_schema_table(
    db: Session,
    table_id: str,
    payload: SchemaTableUpdateRequest,
    current_user: User | None = None,
) -> SchemaTable:
    table = get_schema_table(db, table_id, current_user=current_user)
    if payload.description is not None:
        table.description = payload.description.strip() or None

    if payload.columns:
        col_map = {c.column_name: c for c in table.columns}
        for col_update in payload.columns:
            if col_update.column_name not in col_map:
                raise IngestionValidationError(
                    f"Column '{col_update.column_name}' not found in table '{table.display_name}'."
                )
            col_map[col_update.column_name].description = (
                col_update.description.strip() if col_update.description else None
            )

    db.commit()
    db.refresh(table)
    return get_schema_table(db, table.id)


def create_manual_relationship(
    db: Session,
    payload: SchemaRelationshipCreateRequest,
    current_user: User | None = None,
) -> SchemaRelationshipResponse:
    if payload.source_table_id == payload.target_table_id:
        raise IngestionValidationError(
            "Source and target tables must be different."
        )

    source_table = get_schema_table(
        db, payload.source_table_id, current_user=current_user
    )
    target_table = get_schema_table(
        db, payload.target_table_id, current_user=current_user
    )

    source_cols = {c.column_name: c for c in source_table.columns}
    target_cols = {c.column_name: c for c in target_table.columns}

    if payload.source_column not in source_cols:
        raise IngestionValidationError(
            f"Column '{payload.source_column}' not found in '{source_table.display_name}'."
        )
    if payload.target_column not in target_cols:
        raise IngestionValidationError(
            f"Column '{payload.target_column}' not found in '{target_table.display_name}'."
        )

    rel = SchemaRelationship(
        source_table_id=source_table.id,
        source_column=payload.source_column,
        target_table_id=target_table.id,
        target_column=payload.target_column,
        relationship_type=payload.relationship_type,
        detection_method="manual",
        confidence=1.0,
        status="confirmed",
        notes=payload.notes,
    )
    source_cols[payload.source_column].is_foreign_key = True
    db.add(rel)
    db.commit()
    db.refresh(rel)

    return _serialize_relationship(
        rel, {source_table.id: source_table, target_table.id: target_table}
    )


def update_relationship_status(
    db: Session,
    relationship_id: str,
    payload: SchemaRelationshipUpdateRequest,
    current_user: User | None = None,
) -> SchemaRelationshipResponse:
    rel = db.get(SchemaRelationship, relationship_id)
    if rel is None:
        raise ResourceNotFoundError(
            f"Schema relationship '{relationship_id}' not found."
        )

    src = get_schema_table(db, rel.source_table_id, current_user=current_user)
    tgt = get_schema_table(db, rel.target_table_id, current_user=current_user)

    rel.status = payload.status
    if payload.relationship_type is not None:
        rel.relationship_type = payload.relationship_type
    if payload.notes is not None:
        rel.notes = payload.notes

    db.commit()
    db.refresh(rel)

    table_map = {t.id: t for t in (src, tgt) if t is not None}
    return _serialize_relationship(rel, table_map)
