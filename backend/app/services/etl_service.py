from datetime import datetime, timezone
import logging
from typing import Any
from uuid import uuid4

import pandas as pd
from sqlalchemy import Engine, MetaData, Table, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.init_db import ensure_ingestion_schema
from app.db.models.etl import EtlJob
from app.db.models.ingestion import Dataset
from app.db.models.user import User
from app.schemas.etl import (
    DataQualitySummary,
    DatasetLineageResponse,
    EtlExecuteResponse,
    EtlJobResponse,
    EtlPreviewResponse,
    EtlTransformConfig,
)
from app.schemas.ingestion import DatasetResponse
from app.services.auth_service import assert_owner_or_admin, scoped_owner_id
from app.services.etl_engine import apply_transformations, profile_dataframe
from app.services.exceptions import IngestionValidationError, ResourceNotFoundError
from app.services.identifiers import make_target_table_name
from app.services.ingestion_service import get_dataset
from app.services.table_storage import _to_json_safe_value, create_and_populate_table

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _get_bind_engine(db: Session) -> Engine:
    bind = db.get_bind()
    if not isinstance(bind, Engine):
        return bind.engine
    return bind


def _processed_schema_for_engine(engine: Engine, settings: Settings) -> str | None:
    if engine.dialect.name == "postgresql":
        return ensure_ingestion_schema(engine, settings.PROCESSED_SCHEMA)
    return None


def _load_dataset_dataframe(engine: Engine, dataset: Dataset) -> pd.DataFrame:
    """Load an existing stored dataset table into a Pandas DataFrame without modifying it."""
    if dataset.status != "completed":
        raise IngestionValidationError(
            f"Dataset '{dataset.name}' is not ready for processing (status: {dataset.status})."
        )

    effective_schema = (
        dataset.target_schema if engine.dialect.name == "postgresql" else None
    )
    metadata = MetaData()
    try:
        table = Table(
            dataset.target_table_name,
            metadata,
            schema=effective_schema,
            autoload_with=engine,
        )
        with engine.connect() as conn:
            result = conn.execute(select(table))
            columns = list(result.keys())
            rows = result.fetchall()
    except SQLAlchemyError as exc:
        raise IngestionValidationError(
            f"Unable to read stored records for dataset '{dataset.name}'."
        ) from exc

    return pd.DataFrame(rows, columns=columns)


def _dataframe_to_preview_rows(
    df: pd.DataFrame, limit: int
) -> tuple[list[str], list[dict[str, Any]]]:
    cols = [str(c) for c in df.columns]
    head_df = df.head(limit)
    rows = [
        {col: _to_json_safe_value(val) for col, val in zip(cols, row_tuple)}
        for row_tuple in head_df.itertuples(index=False, name=None)
    ]
    return cols, rows


def get_dataset_quality_profile(
    db: Session, dataset_id: str, current_user: User | None = None
) -> DataQualitySummary:
    """Inspect an existing dataset and return its Pandas data quality profile."""
    dataset = get_dataset(db, dataset_id, current_user=current_user)
    engine = _get_bind_engine(db)
    df = _load_dataset_dataframe(engine, dataset)
    return profile_dataframe(df)


def preview_dataset_etl(
    db: Session,
    dataset_id: str,
    config: EtlTransformConfig,
    current_user: User | None = None,
) -> EtlPreviewResponse:
    """Run ETL transformations in memory and return before/after preview without saving."""
    dataset = get_dataset(db, dataset_id, current_user=current_user)
    engine = _get_bind_engine(db)
    source_df = _load_dataset_dataframe(engine, dataset)

    outcome = apply_transformations(source_df, config)

    before_cols, before_rows = _dataframe_to_preview_rows(
        source_df, config.preview_limit
    )
    after_cols, after_rows = _dataframe_to_preview_rows(
        outcome.transformed_df, config.preview_limit
    )

    return EtlPreviewResponse(
        source_dataset_id=dataset.id,
        source_dataset_name=dataset.name,
        before_columns=before_cols,
        before_rows=before_rows,
        after_columns=after_cols,
        after_rows=after_rows,
        quality_before=outcome.quality_before,
        quality_after=outcome.quality_after,
        operations_applied=outcome.operations_applied,
    )


def execute_dataset_etl(
    db: Session,
    dataset_id: str,
    config: EtlTransformConfig,
    settings: Settings,
    current_user: User | None = None,
) -> EtlExecuteResponse:
    """Clean/transform a dataset and store the processed version separately in PostgreSQL."""
    source_dataset = get_dataset(db, dataset_id, current_user=current_user)
    engine = _get_bind_engine(db)
    source_df = _load_dataset_dataframe(engine, source_dataset)

    existing_versions = int(
        db.execute(
            select(func.count())
            .select_from(Dataset)
            .where(Dataset.parent_dataset_id == source_dataset.id)
        ).scalar()
        or 0
    )
    next_version = existing_versions + 1
    output_name = (
        (config.output_dataset_name or "").strip()
        or f"{source_dataset.name} (Cleaned v{next_version})"
    )

    target_dataset_id = str(uuid4())
    target_schema = _processed_schema_for_engine(engine, settings)
    target_table_name = make_target_table_name(
        f"proc_{output_name}", target_dataset_id
    )

    job = EtlJob(
        source_dataset_id=source_dataset.id,
        status="processing",
        operations=config.model_dump(mode="json"),
        rows_before=int(len(source_df)),
        columns_before=int(source_df.shape[1]),
        started_at=_utc_now(),
    )
    db.add(job)
    db.commit()

    try:
        outcome = apply_transformations(source_df, config)

        target_dataset = Dataset(
            id=target_dataset_id,
            owner_id=current_user.id if current_user else source_dataset.owner_id,
            name=output_name[:160],
            source_type=source_dataset.source_type,
            original_filename=source_dataset.original_filename,
            sheet_name=source_dataset.sheet_name,
            source_table_name=source_dataset.source_table_name,
            data_source_id=source_dataset.data_source_id,
            parent_dataset_id=source_dataset.id,
            dataset_kind="processed",
            version=next_version,
            target_schema=target_schema,
            target_table_name=target_table_name,
            status="processing",
            columns_metadata=[],
        )
        db.add(target_dataset)
        db.commit()

        rows_inserted, columns_meta = create_and_populate_table(
            engine=engine,
            df=outcome.transformed_df,
            table_name=target_table_name,
            schema_name=target_schema,
            chunk_size=settings.IMPORT_CHUNK_SIZE,
        )
    except Exception as exc:
        logger.exception("ETL transformation failed for dataset '%s'", source_dataset.id)
        job.status = "failed"
        job.error_message = str(exc)
        job.completed_at = _utc_now()
        db.commit()
        if isinstance(exc, IngestionValidationError):
            raise
        raise IngestionValidationError(f"ETL processing failed: {exc}") from exc

    target_dataset.row_count = rows_inserted
    target_dataset.column_count = len(columns_meta)
    target_dataset.columns_metadata = [col.model_dump() for col in columns_meta]
    target_dataset.status = "completed"
    target_dataset.error_message = None

    job.target_dataset_id = target_dataset.id
    job.status = "completed"
    job.rows_after = rows_inserted
    job.columns_after = len(columns_meta)
    job.quality_report = {
        "before": outcome.quality_before.model_dump(mode="json"),
        "after": outcome.quality_after.model_dump(mode="json"),
        "operations_applied": outcome.operations_applied,
    }
    job.completed_at = _utc_now()

    db.commit()
    db.refresh(target_dataset)
    db.refresh(job)

    return EtlExecuteResponse(
        dataset=DatasetResponse.model_validate(target_dataset),
        job=EtlJobResponse.model_validate(job),
        quality_before=outcome.quality_before,
        quality_after=outcome.quality_after,
        operations_applied=outcome.operations_applied,
    )


def get_dataset_lineage(
    db: Session, dataset_id: str, current_user: User | None = None
) -> DatasetLineageResponse:
    """Return parent/child processed versions and ETL job history for a dataset."""
    dataset = get_dataset(db, dataset_id, current_user=current_user)
    parent = (
        db.get(Dataset, dataset.parent_dataset_id)
        if dataset.parent_dataset_id
        else None
    )

    children_stmt = (
        select(Dataset)
        .where(Dataset.parent_dataset_id == dataset.id)
        .order_by(Dataset.version.asc(), Dataset.created_at.asc())
    )
    children = list(db.scalars(children_stmt).all())

    jobs_stmt = (
        select(EtlJob)
        .where(
            (EtlJob.source_dataset_id == dataset.id)
            | (EtlJob.target_dataset_id == dataset.id)
        )
        .order_by(EtlJob.created_at.desc())
    )
    jobs = list(db.scalars(jobs_stmt).all())

    return DatasetLineageResponse(
        dataset=DatasetResponse.model_validate(dataset),
        parent_dataset=DatasetResponse.model_validate(parent) if parent else None,
        processed_versions=[DatasetResponse.model_validate(c) for c in children],
        etl_jobs=[EtlJobResponse.model_validate(j) for j in jobs],
    )


def list_etl_jobs(
    db: Session,
    source_dataset_id: str | None = None,
    current_user: User | None = None,
) -> list[EtlJob]:
    stmt = select(EtlJob).order_by(EtlJob.created_at.desc())
    owner_filter = scoped_owner_id(current_user)
    if owner_filter is not None:
        owned_ds = select(Dataset.id).where(Dataset.owner_id == owner_filter)
        stmt = stmt.where(EtlJob.source_dataset_id.in_(owned_ds))
    if source_dataset_id:
        stmt = stmt.where(EtlJob.source_dataset_id == source_dataset_id)
    return list(db.scalars(stmt).all())


def get_etl_job(
    db: Session, job_id: str, current_user: User | None = None
) -> EtlJob:
    job = db.get(EtlJob, job_id)
    if job is None:
        raise ResourceNotFoundError(f"ETL job '{job_id}' not found.")
    if current_user is not None and current_user.role != "admin":
        ds = db.get(Dataset, job.source_dataset_id)
        assert_owner_or_admin(ds.owner_id if ds else None, current_user, "ETL job")
    return job
