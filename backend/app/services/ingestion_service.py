from datetime import datetime, timezone
import logging
from pathlib import Path
from uuid import uuid4

from sqlalchemy import Engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import decrypt_secret, encrypt_secret
from app.db.init_db import ensure_ingestion_schema
from app.db.models.ingestion import DataSource, Dataset, ImportJob
from app.db.models.user import User
from app.schemas.ingestion import (
    DatabaseImportRequest,
    DatabaseTablesResponse,
    DatasetPreviewResponse,
    DataSourceCreate,
    DataSourceTestRequest,
    DataSourceTestResponse,
)
from app.services.auth_service import assert_owner_or_admin, scoped_owner_id
from app.services.db_connector import (
    ConnectionConfig,
    list_remote_tables,
    read_remote_table_to_dataframe,
    test_connection,
)
from app.services.exceptions import (
    DatabaseConnectionError,
    IngestionValidationError,
    ResourceNotFoundError,
)
from app.services.file_parser import (
    parse_dataframe_from_bytes,
    validate_file_upload,
)
from app.services.identifiers import make_target_table_name
from app.services.table_storage import (
    create_and_populate_table,
    drop_ingested_table,
    fetch_table_preview,
)

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _get_bind_engine(db: Session) -> Engine:
    bind = db.get_bind()
    if not isinstance(bind, Engine):
        return bind.engine
    return bind


def _target_schema_for_engine(engine: Engine, settings: Settings) -> str | None:
    if engine.dialect.name == "postgresql":
        return ensure_ingestion_schema(engine, settings.INGESTION_SCHEMA)
    return None


def _config_from_data_source(source: DataSource, settings: Settings) -> ConnectionConfig:
    password = decrypt_secret(source.encrypted_password)
    return ConnectionConfig(
        db_type=source.db_type,  # type: ignore[arg-type]
        host=source.host,
        port=source.port,
        database_name=source.database_name,
        username=source.username,
        password=password,
        ssl_mode=source.ssl_mode,
        connect_timeout_seconds=settings.DB_CONNECT_TIMEOUT_SECONDS,
    )


def import_uploaded_file(
    db: Session,
    filename: str,
    content: bytes,
    settings: Settings,
    dataset_name: str | None = None,
    sheet_name: str | None = None,
    owner_id: str | None = None,
) -> tuple[Dataset, ImportJob]:
    """Validate, parse, and persist an uploaded CSV/Excel file into PostgreSQL."""
    file_kind = validate_file_upload(filename, content, settings.max_upload_size_bytes)
    df, resolved_sheet = parse_dataframe_from_bytes(
        content=content,
        filename=filename,
        file_kind=file_kind,
        sheet_name=sheet_name,
    )

    display_name = (dataset_name or "").strip() or Path(filename).stem or "uploaded_dataset"
    dataset_id = str(uuid4())
    target_table_name = make_target_table_name(display_name, dataset_id)
    engine = _get_bind_engine(db)
    target_schema = _target_schema_for_engine(engine, settings)

    dataset = Dataset(
        id=dataset_id,
        owner_id=owner_id,
        name=display_name[:160],
        source_type=file_kind,
        original_filename=Path(filename).name[:255],
        sheet_name=resolved_sheet,
        target_schema=target_schema,
        target_table_name=target_table_name,
        file_size_bytes=len(content),
        status="processing",
        columns_metadata=[],
    )
    job = ImportJob(
        dataset_id=dataset_id,
        source_type=file_kind,
        source_name=Path(filename).name[:255],
        status="processing",
        started_at=_utc_now(),
    )
    db.add(dataset)
    db.add(job)
    db.commit()

    try:
        rows_inserted, columns_meta = create_and_populate_table(
            engine=engine,
            df=df,
            table_name=target_table_name,
            schema_name=target_schema,
            chunk_size=settings.IMPORT_CHUNK_SIZE,
        )
    except Exception as exc:
        logger.exception("Failed to store uploaded dataset '%s'", display_name)
        err_msg = f"Failed to store imported records: {exc}"
        dataset.status = "failed"
        dataset.error_message = err_msg
        job.status = "failed"
        job.error_message = err_msg
        job.completed_at = _utc_now()
        db.commit()
        db.refresh(dataset)
        db.refresh(job)
        raise IngestionValidationError(err_msg) from exc

    dataset.row_count = rows_inserted
    dataset.column_count = len(columns_meta)
    dataset.columns_metadata = [col.model_dump() for col in columns_meta]
    dataset.status = "completed"
    dataset.error_message = None

    job.rows_imported = rows_inserted
    job.columns_imported = len(columns_meta)
    job.status = "completed"
    job.completed_at = _utc_now()
    job.error_message = None

    db.commit()
    db.refresh(dataset)
    db.refresh(job)
    return dataset, job


def test_raw_connection(
    payload: DataSourceTestRequest, settings: Settings
) -> DataSourceTestResponse:
    """Test external database credentials without saving them."""
    config = ConnectionConfig(
        db_type=payload.db_type,
        host=payload.host,
        port=payload.port,
        database_name=payload.database_name,
        username=payload.username,
        password=payload.password,
        ssl_mode=payload.ssl_mode,
        connect_timeout_seconds=settings.DB_CONNECT_TIMEOUT_SECONDS,
    )
    return test_connection(config)


def create_data_source(
    db: Session,
    payload: DataSourceCreate,
    settings: Settings,
    owner_id: str | None = None,
) -> DataSource:
    """Save an external database connection with encrypted password."""
    last_tested_at: datetime | None = None
    last_test_status: str | None = None

    if payload.verify_connection:
        test_result = test_connection(
            ConnectionConfig(
                db_type=payload.db_type,
                host=payload.host,
                port=payload.port,
                database_name=payload.database_name,
                username=payload.username,
                password=payload.password,
                ssl_mode=payload.ssl_mode,
                connect_timeout_seconds=settings.DB_CONNECT_TIMEOUT_SECONDS,
            )
        )
        if not test_result.success:
            raise DatabaseConnectionError(test_result.message)
        last_tested_at = _utc_now()
        last_test_status = "connected"

    source = DataSource(
        owner_id=owner_id,
        name=payload.name,
        db_type=payload.db_type,
        host=payload.host,
        port=payload.port,
        database_name=payload.database_name,
        username=payload.username,
        encrypted_password=encrypt_secret(payload.password),
        ssl_mode=payload.ssl_mode,
        last_tested_at=last_tested_at,
        last_test_status=last_test_status,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return source


def list_data_sources(
    db: Session, current_user: User | None = None
) -> list[DataSource]:
    stmt = select(DataSource).order_by(DataSource.created_at.desc())
    owner_filter = scoped_owner_id(current_user)
    if owner_filter is not None:
        stmt = stmt.where(DataSource.owner_id == owner_filter)
    return list(db.scalars(stmt).all())


def get_data_source(
    db: Session, source_id: str, current_user: User | None = None
) -> DataSource:
    source = db.get(DataSource, source_id)
    if source is None:
        raise ResourceNotFoundError(f"Data source '{source_id}' not found.")
    assert_owner_or_admin(source.owner_id, current_user, "data source")
    return source


def test_saved_data_source(
    db: Session,
    source_id: str,
    settings: Settings,
    current_user: User | None = None,
) -> DataSourceTestResponse:
    source = get_data_source(db, source_id, current_user=current_user)
    config = _config_from_data_source(source, settings)
    result = test_connection(config)

    source.last_tested_at = _utc_now()
    source.last_test_status = "connected" if result.success else "failed"
    db.commit()
    return result


def get_data_source_tables(
    db: Session,
    source_id: str,
    settings: Settings,
    current_user: User | None = None,
) -> DatabaseTablesResponse:
    source = get_data_source(db, source_id, current_user=current_user)
    config = _config_from_data_source(source, settings)
    tables = list_remote_tables(config)
    return DatabaseTablesResponse(
        data_source_id=source.id,
        db_type=source.db_type,  # type: ignore[arg-type]
        tables=tables,
    )


def delete_data_source(
    db: Session, source_id: str, current_user: User | None = None
) -> None:
    source = get_data_source(db, source_id, current_user=current_user)
    db.delete(source)
    db.commit()


def import_database_table(
    db: Session,
    source_id: str,
    request: DatabaseImportRequest,
    settings: Settings,
    current_user: User | None = None,
) -> tuple[Dataset, ImportJob]:
    """Import a table from a saved database connection into PostgreSQL."""
    source = get_data_source(db, source_id, current_user=current_user)
    config = _config_from_data_source(source, settings)

    display_name = request.dataset_name or f"{source.name}_{request.table_name}"
    source_label = (
        f"{request.schema_name}.{request.table_name}"
        if request.schema_name
        else request.table_name
    )
    dataset_id = str(uuid4())
    target_table_name = make_target_table_name(display_name, dataset_id)
    engine = _get_bind_engine(db)
    target_schema = _target_schema_for_engine(engine, settings)

    dataset = Dataset(
        id=dataset_id,
        owner_id=current_user.id if current_user else source.owner_id,
        name=display_name[:160],
        source_type="database",
        source_table_name=source_label[:255],
        data_source_id=source.id,
        target_schema=target_schema,
        target_table_name=target_table_name,
        status="processing",
        columns_metadata=[],
    )
    job = ImportJob(
        dataset_id=dataset_id,
        data_source_id=source.id,
        source_type="database",
        source_name=f"{source.name}: {source_label}"[:255],
        status="processing",
        started_at=_utc_now(),
    )
    db.add(dataset)
    db.add(job)
    db.commit()

    try:
        df = read_remote_table_to_dataframe(
            config=config,
            table_name=request.table_name,
            schema_name=request.schema_name,
            row_limit=request.row_limit,
        )
        if df.shape[1] == 0:
            raise IngestionValidationError(f"Source table '{source_label}' has no columns.")

        rows_inserted, columns_meta = create_and_populate_table(
            engine=engine,
            df=df,
            table_name=target_table_name,
            schema_name=target_schema,
            chunk_size=settings.IMPORT_CHUNK_SIZE,
        )
    except Exception as exc:
        logger.exception("Failed to import table '%s' from source '%s'", source_label, source.id)
        err_msg = str(exc)
        dataset.status = "failed"
        dataset.error_message = err_msg
        job.status = "failed"
        job.error_message = err_msg
        job.completed_at = _utc_now()
        db.commit()
        db.refresh(dataset)
        db.refresh(job)
        if isinstance(exc, (DatabaseConnectionError, IngestionValidationError)):
            raise
        raise DatabaseConnectionError(f"Database import failed: {err_msg}") from exc

    dataset.row_count = rows_inserted
    dataset.column_count = len(columns_meta)
    dataset.columns_metadata = [col.model_dump() for col in columns_meta]
    dataset.status = "completed"
    dataset.error_message = None

    job.rows_imported = rows_inserted
    job.columns_imported = len(columns_meta)
    job.status = "completed"
    job.completed_at = _utc_now()
    job.error_message = None

    db.commit()
    db.refresh(dataset)
    db.refresh(job)
    return dataset, job


def list_datasets(db: Session, current_user: User | None = None) -> list[Dataset]:
    stmt = select(Dataset).order_by(Dataset.created_at.desc())
    owner_filter = scoped_owner_id(current_user)
    if owner_filter is not None:
        stmt = stmt.where(Dataset.owner_id == owner_filter)
    return list(db.scalars(stmt).all())


def get_dataset(
    db: Session, dataset_id: str, current_user: User | None = None
) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise ResourceNotFoundError(f"Dataset '{dataset_id}' not found.")
    assert_owner_or_admin(dataset.owner_id, current_user, "dataset")
    return dataset


def assign_dataset_owner(db: Session, dataset_id: str, owner_id: str) -> Dataset:
    """Admin-only helper to assign a dataset (including legacy unowned datasets) to a user."""
    dataset = get_dataset(db, dataset_id)
    user = db.get(User, owner_id)
    if user is None:
        raise ResourceNotFoundError(f"User '{owner_id}' not found.")
    dataset.owner_id = user.id
    db.commit()
    db.refresh(dataset)
    return dataset


def get_dataset_preview(
    db: Session,
    dataset_id: str,
    limit: int,
    offset: int,
    settings: Settings,
    current_user: User | None = None,
) -> DatasetPreviewResponse:
    dataset = get_dataset(db, dataset_id, current_user=current_user)
    if dataset.status != "completed":
        raise IngestionValidationError(
            f"Dataset '{dataset.name}' is not ready for preview (status: {dataset.status})."
        )

    bounded_limit = max(1, min(limit, settings.PREVIEW_MAX_ROWS))
    bounded_offset = max(0, offset)
    engine = _get_bind_engine(db)

    try:
        columns, rows, total_rows = fetch_table_preview(
            engine=engine,
            table_name=dataset.target_table_name,
            schema_name=dataset.target_schema,
            limit=bounded_limit,
            offset=bounded_offset,
        )
    except SQLAlchemyError as exc:
        raise IngestionValidationError(
            f"Unable to read stored records for dataset '{dataset.name}'."
        ) from exc

    return DatasetPreviewResponse(
        dataset_id=dataset.id,
        name=dataset.name,
        target_table_name=dataset.target_table_name,
        columns=columns,
        rows=rows,
        total_rows=total_rows,
        limit=bounded_limit,
        offset=bounded_offset,
    )


def delete_dataset(
    db: Session, dataset_id: str, current_user: User | None = None
) -> None:
    dataset = get_dataset(db, dataset_id, current_user=current_user)
    engine = _get_bind_engine(db)
    try:
        drop_ingested_table(engine, dataset.target_table_name, dataset.target_schema)
    except SQLAlchemyError as exc:
        logger.warning(
            "Failed to drop ingested table '%s': %s", dataset.target_table_name, exc
        )

    db.delete(dataset)
    db.commit()


def list_import_jobs(
    db: Session,
    dataset_id: str | None = None,
    status_filter: str | None = None,
    current_user: User | None = None,
) -> list[ImportJob]:
    stmt = select(ImportJob).order_by(ImportJob.created_at.desc())
    owner_filter = scoped_owner_id(current_user)
    if owner_filter is not None:
        owned_ds = select(Dataset.id).where(Dataset.owner_id == owner_filter)
        owned_src = select(DataSource.id).where(DataSource.owner_id == owner_filter)
        stmt = stmt.where(
            ImportJob.dataset_id.in_(owned_ds) | ImportJob.data_source_id.in_(owned_src)
        )
    if dataset_id:
        stmt = stmt.where(ImportJob.dataset_id == dataset_id)
    if status_filter:
        stmt = stmt.where(ImportJob.status == status_filter)
    return list(db.scalars(stmt).all())


def get_import_job(
    db: Session, job_id: str, current_user: User | None = None
) -> ImportJob:
    job = db.get(ImportJob, job_id)
    if job is None:
        raise ResourceNotFoundError(f"Import job '{job_id}' not found.")
    if current_user is not None and current_user.role != "admin":
        owner_id = None
        if job.dataset_id:
            ds = db.get(Dataset, job.dataset_id)
            owner_id = ds.owner_id if ds else None
        elif job.data_source_id:
            src = db.get(DataSource, job.data_source_id)
            owner_id = src.owner_id if src else None
        assert_owner_or_admin(owner_id, current_user, "import job")
    return job
