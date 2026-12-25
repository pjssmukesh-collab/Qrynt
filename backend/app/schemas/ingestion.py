from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SourceType = Literal["csv", "excel", "database"]
DbType = Literal["postgresql", "mysql", "sqlite"]
JobStatus = Literal["pending", "processing", "completed", "failed"]
SslMode = Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"]


class ColumnMetadata(BaseModel):
    """Metadata describing an imported column stored in PostgreSQL."""

    name: str
    original_name: str
    dtype: str
    sql_type: str
    nullable: bool = True
    sample_values: list[Any] = Field(default_factory=list)


class DatasetResponse(BaseModel):
    """Imported dataset metadata returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str | None = None
    name: str
    source_type: SourceType
    original_filename: str | None = None
    sheet_name: str | None = None
    source_table_name: str | None = None
    data_source_id: str | None = None
    parent_dataset_id: str | None = None
    dataset_kind: Literal["raw", "processed"] = "raw"
    version: int = 1
    target_schema: str | None = None
    target_table_name: str
    row_count: int
    column_count: int
    file_size_bytes: int | None = None
    columns_metadata: list[ColumnMetadata] = Field(default_factory=list)
    status: JobStatus
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class DatasetOwnerUpdateRequest(BaseModel):
    """Admin-only request to assign a dataset to a specific user."""

    owner_id: str


class DatasetListResponse(BaseModel):
    """Paginated or full list of imported datasets."""

    items: list[DatasetResponse]
    total: int


class DatasetPreviewResponse(BaseModel):
    """Sample rows fetched from an imported PostgreSQL table."""

    dataset_id: str
    name: str
    target_table_name: str
    columns: list[str]
    rows: list[dict[str, Any]]
    total_rows: int
    limit: int
    offset: int


class ImportJobResponse(BaseModel):
    """Status record for a single ingestion run."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str | None = None
    data_source_id: str | None = None
    source_type: SourceType
    source_name: str
    status: JobStatus
    rows_imported: int
    columns_imported: int
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime


class ImportJobListResponse(BaseModel):
    """List of import jobs."""

    items: list[ImportJobResponse]
    total: int


class UploadImportResponse(BaseModel):
    """Combined result returned after importing a file or database table."""

    dataset: DatasetResponse
    job: ImportJobResponse


class ExcelSheetsResponse(BaseModel):
    """Sheet names discovered inside an uploaded Excel workbook."""

    filename: str
    sheets: list[str]


class _DatabaseConnectionFields(BaseModel):
    """Shared validation rules for external database connection parameters."""

    db_type: DbType
    host: str | None = Field(default=None, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    database_name: str = Field(min_length=1, max_length=255)
    username: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, max_length=1024)
    ssl_mode: SslMode | None = None

    @field_validator("host", "database_name", "username")
    @classmethod
    def strip_and_reject_null_bytes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if "\x00" in cleaned:
            raise ValueError("Connection fields must not contain null bytes.")
        return cleaned

    @model_validator(mode="after")
    def validate_required_fields_for_db_type(self) -> "_DatabaseConnectionFields":
        if not self.database_name:
            raise ValueError("database_name is required.")

        if self.db_type in ("postgresql", "mysql"):
            if not self.host:
                raise ValueError(f"host is required for {self.db_type} connections.")
            if not self.username:
                raise ValueError(f"username is required for {self.db_type} connections.")
            if self.port is None:
                self.port = 5432 if self.db_type == "postgresql" else 3306
        elif self.db_type == "sqlite":
            self.host = None
            self.port = None
        return self


class DataSourceCreate(_DatabaseConnectionFields):
    """Payload to save a new external database connection."""

    name: str = Field(min_length=1, max_length=120)
    verify_connection: bool = False

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name must not be blank.")
        return cleaned


class DataSourceTestRequest(_DatabaseConnectionFields):
    """Payload to test database connectivity without saving credentials."""


class DataSourceTestResponse(BaseModel):
    """Result of a database connectivity test."""

    success: bool
    db_type: DbType
    message: str
    latency_ms: float | None = None


class DataSourceResponse(BaseModel):
    """Saved database connection metadata (never exposes passwords)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str | None = None
    name: str
    db_type: DbType
    host: str | None = None
    port: int | None = None
    database_name: str
    username: str | None = None
    ssl_mode: str | None = None
    last_tested_at: datetime | None = None
    last_test_status: str | None = None
    created_at: datetime
    updated_at: datetime


class DataSourceListResponse(BaseModel):
    """List of saved external database connections."""

    items: list[DataSourceResponse]
    total: int


class DatabaseTableColumn(BaseModel):
    """Basic column info reported by a remote database inspector."""

    name: str
    type: str
    nullable: bool = True


class DatabaseTableInfo(BaseModel):
    """Table discovered in an external database."""

    table_name: str
    schema_name: str | None = None
    columns: list[DatabaseTableColumn] = Field(default_factory=list)


class DatabaseTablesResponse(BaseModel):
    """Available tables for a saved database connection."""

    data_source_id: str
    db_type: DbType
    tables: list[DatabaseTableInfo]


class DatabaseImportRequest(BaseModel):
    """Request to import a single table from a saved database connection."""

    table_name: str = Field(min_length=1, max_length=255)
    schema_name: str | None = Field(default=None, max_length=128)
    dataset_name: str | None = Field(default=None, max_length=160)
    row_limit: int | None = Field(default=None, ge=1, le=500000)

    @field_validator("table_name", "schema_name", "dataset_name")
    @classmethod
    def strip_strings(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None
