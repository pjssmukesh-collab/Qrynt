from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _new_uuid() -> str:
    return str(uuid4())


class SchemaTable(Base):
    """Discovered table-level schema and metadata for an imported or processed dataset."""

    __tablename__ = "schema_tables"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    dataset_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("datasets.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    schema_name: Mapped[str | None] = mapped_column(String(63), nullable=True)
    table_name: Mapped[str] = mapped_column(String(63), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    column_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    primary_key_columns: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    sample_records: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    analyzed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    dataset = relationship("Dataset")
    columns: Mapped[list["SchemaColumn"]] = relationship(
        "SchemaColumn",
        back_populates="schema_table",
        cascade="all, delete-orphan",
        order_by="SchemaColumn.ordinal_position",
    )


class SchemaColumn(Base):
    """Discovered column-level schema, statistics, and key indicators."""

    __tablename__ = "schema_columns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    schema_table_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("schema_tables.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    column_name: Mapped[str] = mapped_column(String(63), nullable=False)
    data_type: Mapped[str] = mapped_column(String(64), nullable=False)
    semantic_type: Mapped[str] = mapped_column(String(32), nullable=False)
    is_nullable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_primary_key: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_foreign_key: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    unique_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    null_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    null_percentage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    sample_values: Mapped[list[Any]] = mapped_column(
        JSON, nullable=False, default=list
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    ordinal_position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    schema_table: Mapped[SchemaTable] = relationship(
        "SchemaTable", back_populates="columns"
    )


class SchemaRelationship(Base):
    """Detected or confirmed relationship between two schema tables."""

    __tablename__ = "schema_relationships"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    source_table_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("schema_tables.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_column: Mapped[str] = mapped_column(String(63), nullable=False)
    target_table_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("schema_tables.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_column: Mapped[str] = mapped_column(String(63), nullable=False)
    relationship_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="many_to_one"
    )
    detection_method: Mapped[str] = mapped_column(
        String(32), nullable=False, default="naming_and_overlap"
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.8)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="detected", index=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    source_table: Mapped[SchemaTable] = relationship(
        "SchemaTable", foreign_keys=[source_table_id]
    )
    target_table: Mapped[SchemaTable] = relationship(
        "SchemaTable", foreign_keys=[target_table_id]
    )
