from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.ingestion import DatasetResponse, JobStatus

InferredDataType = Literal["integer", "float", "boolean", "datetime", "text"]
MissingValueStrategy = Literal[
    "none",
    "drop_rows",
    "fill_constant",
    "fill_mean",
    "fill_median",
    "fill_mode",
]
DuplicateKeepStrategy = Literal["first", "last"]
InvalidDataStrategy = Literal[
    "coerce_to_null",
    "drop_invalid_rows",
    "fail_on_invalid",
]


class ColumnQualityProfile(BaseModel):
    """Data quality diagnostics for a single column."""

    name: str
    dtype: str
    missing_count: int
    missing_percentage: float
    unique_count: int
    inferred_type: InferredDataType
    type_mismatch_count: int = 0
    whitespace_issues: int = 0
    sample_values: list[Any] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)


class DataQualitySummary(BaseModel):
    """Dataset-level data quality report."""

    row_count: int
    column_count: int
    total_missing_cells: int
    missing_percentage: float
    duplicate_row_count: int
    total_type_mismatches: int
    quality_score: float
    columns: list[ColumnQualityProfile]


class MissingValueOptions(BaseModel):
    """Options for handling missing/null values."""

    strategy: MissingValueStrategy = "none"
    fill_value: str | int | float | bool | None = None
    columns: list[str] | None = None

    @model_validator(mode="after")
    def validate_fill_constant(self) -> "MissingValueOptions":
        if self.strategy == "fill_constant" and self.fill_value is None:
            raise ValueError(
                "fill_value is required when missing_values.strategy is 'fill_constant'."
            )
        return self


class DuplicateOptions(BaseModel):
    """Options for detecting and removing duplicate records."""

    remove_duplicates: bool = False
    subset_columns: list[str] | None = None
    keep: DuplicateKeepStrategy = "first"


class ColumnTypeConversion(BaseModel):
    """Per-column type casting and invalid-value handling rule."""

    column: str = Field(min_length=1)
    target_type: InferredDataType
    invalid_strategy: InvalidDataStrategy = "coerce_to_null"


class EtlTransformConfig(BaseModel):
    """Full configuration for cleaning, validating, and transforming a dataset."""

    output_dataset_name: str | None = Field(default=None, max_length=160)
    standardize_column_names: bool = True
    column_renames: dict[str, str] = Field(default_factory=dict)
    trim_whitespace: bool = True
    missing_values: MissingValueOptions = Field(default_factory=MissingValueOptions)
    duplicates: DuplicateOptions = Field(default_factory=DuplicateOptions)
    type_conversions: list[ColumnTypeConversion] = Field(default_factory=list)
    preview_limit: int = Field(default=25, ge=1, le=100)


class EtlPreviewResponse(BaseModel):
    """Before-and-after preview of an ETL transformation (non-destructive)."""

    source_dataset_id: str
    source_dataset_name: str
    before_columns: list[str]
    before_rows: list[dict[str, Any]]
    after_columns: list[str]
    after_rows: list[dict[str, Any]]
    quality_before: DataQualitySummary
    quality_after: DataQualitySummary
    operations_applied: list[str]


class EtlJobResponse(BaseModel):
    """Persisted ETL run record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    source_dataset_id: str
    target_dataset_id: str | None = None
    status: JobStatus
    operations: dict[str, Any]
    quality_report: dict[str, Any] | None = None
    rows_before: int
    rows_after: int
    columns_before: int
    columns_after: int
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class EtlJobListResponse(BaseModel):
    """List of ETL jobs."""

    items: list[EtlJobResponse]
    total: int


class EtlExecuteResponse(BaseModel):
    """Result of executing and saving a processed dataset in PostgreSQL."""

    dataset: DatasetResponse
    job: EtlJobResponse
    quality_before: DataQualitySummary
    quality_after: DataQualitySummary
    operations_applied: list[str]


class DatasetLineageResponse(BaseModel):
    """Lineage linking an original dataset and its processed versions."""

    dataset: DatasetResponse
    parent_dataset: DatasetResponse | None = None
    processed_versions: list[DatasetResponse] = Field(default_factory=list)
    etl_jobs: list[EtlJobResponse] = Field(default_factory=list)
