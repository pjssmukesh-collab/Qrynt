export type RelationshipType = "many_to_one" | "one_to_one" | "one_to_many";
export type DetectionMethod =
  | "foreign_key"
  | "naming_and_overlap"
  | "naming_convention"
  | "manual";
export type RelationshipStatus = "detected" | "confirmed" | "rejected";

export interface SchemaColumn {
  id: string;
  schema_table_id: string;
  column_name: string;
  data_type: string;
  semantic_type: string;
  is_nullable: boolean;
  is_primary_key: boolean;
  is_foreign_key: boolean;
  unique_count: number;
  null_count: number;
  null_percentage: number;
  sample_values: unknown[];
  description: string | null;
  ordinal_position: number;
}

export interface SchemaTable {
  id: string;
  dataset_id: string;
  schema_name: string | null;
  table_name: string;
  display_name: string;
  description: string | null;
  row_count: number;
  column_count: number;
  primary_key_columns: string[];
  sample_records: Record<string, unknown>[];
  analyzed_at: string;
  created_at: string;
  updated_at: string;
  columns: SchemaColumn[];
}

export interface SchemaRelationship {
  id: string;
  source_table_id: string;
  source_table_name: string | null;
  source_display_name: string | null;
  source_column: string;
  target_table_id: string;
  target_table_name: string | null;
  target_display_name: string | null;
  target_column: string;
  relationship_type: RelationshipType;
  detection_method: DetectionMethod;
  confidence: number;
  status: RelationshipStatus;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface SchemaOverview {
  total_tables: number;
  total_columns: number;
  total_relationships: number;
  tables: SchemaTable[];
  relationships: SchemaRelationship[];
}
