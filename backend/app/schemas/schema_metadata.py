from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RelationshipType = Literal["many_to_one", "one_to_one", "one_to_many"]
DetectionMethod = Literal[
    "foreign_key",
    "naming_and_overlap",
    "naming_convention",
    "manual",
]
RelationshipStatus = Literal["detected", "confirmed", "rejected"]


class SchemaColumnResponse(BaseModel):
    """Column metadata and statistics stored by Schema Intelligence."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    schema_table_id: str
    column_name: str
    data_type: str
    semantic_type: str
    is_nullable: bool
    is_primary_key: bool
    is_foreign_key: bool
    unique_count: int
    null_count: int
    null_percentage: float
    sample_values: list[Any] = Field(default_factory=list)
    description: str | None = None
    ordinal_position: int


class SchemaTableResponse(BaseModel):
    """Table-level schema, keys, sample records, and columns."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str
    schema_name: str | None = None
    table_name: str
    display_name: str
    description: str | None = None
    row_count: int
    column_count: int
    primary_key_columns: list[str] = Field(default_factory=list)
    sample_records: list[dict[str, Any]] = Field(default_factory=list)
    analyzed_at: datetime
    created_at: datetime
    updated_at: datetime
    columns: list[SchemaColumnResponse] = Field(default_factory=list)


class SchemaRelationshipResponse(BaseModel):
    """Detected or user-reviewed relationship between two tables."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    source_table_id: str
    source_table_name: str | None = None
    source_display_name: str | None = None
    source_column: str
    target_table_id: str
    target_table_name: str | None = None
    target_display_name: str | None = None
    target_column: str
    relationship_type: RelationshipType
    detection_method: DetectionMethod
    confidence: float
    status: RelationshipStatus
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class SchemaOverviewResponse(BaseModel):
    """Full database schema catalog across analyzed datasets."""

    total_tables: int
    total_columns: int
    total_relationships: int
    tables: list[SchemaTableResponse]
    relationships: list[SchemaRelationshipResponse]


class SchemaAnalyzeRequest(BaseModel):
    """Optional filter for schema discovery."""

    dataset_ids: list[str] | None = None


class SchemaColumnDescriptionUpdate(BaseModel):
    """Update description for a single column."""

    column_name: str = Field(min_length=1, max_length=63)
    description: str | None = Field(default=None, max_length=500)


class SchemaTableUpdateRequest(BaseModel):
    """Review/update table and column descriptions."""

    description: str | None = Field(default=None, max_length=1000)
    columns: list[SchemaColumnDescriptionUpdate] = Field(default_factory=list)


class SchemaRelationshipCreateRequest(BaseModel):
    """Manually define a relationship between two analyzed tables."""

    source_table_id: str
    source_column: str = Field(min_length=1, max_length=63)
    target_table_id: str
    target_column: str = Field(min_length=1, max_length=63)
    relationship_type: RelationshipType = "many_to_one"
    notes: str | None = Field(default=None, max_length=500)


class SchemaRelationshipUpdateRequest(BaseModel):
    """Confirm, reject, or annotate a detected relationship."""

    status: RelationshipStatus
    relationship_type: RelationshipType | None = None
    notes: str | None = Field(default=None, max_length=500)
