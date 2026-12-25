export type SourceType = "csv" | "excel" | "database";
export type DbType = "postgresql" | "mysql" | "sqlite";
export type JobStatus = "pending" | "processing" | "completed" | "failed";
export type SslMode =
  | "disable"
  | "allow"
  | "prefer"
  | "require"
  | "verify-ca"
  | "verify-full";

export interface ColumnMetadata {
  name: string;
  original_name: string;
  dtype: string;
  sql_type: string;
  nullable: boolean;
  sample_values: unknown[];
}

export interface Dataset {
  id: string;
  owner_id?: string | null;
  name: string;
  source_type: SourceType;
  original_filename: string | null;
  sheet_name: string | null;
  source_table_name: string | null;
  data_source_id: string | null;
  parent_dataset_id: string | null;
  dataset_kind: "raw" | "processed";
  version: number;
  target_schema: string | null;
  target_table_name: string;
  row_count: number;
  column_count: number;
  file_size_bytes: number | null;
  columns_metadata: ColumnMetadata[];
  status: JobStatus;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface DatasetListResponse {
  items: Dataset[];
  total: number;
}

export interface DatasetPreview {
  dataset_id: string;
  name: string;
  target_table_name: string;
  columns: string[];
  rows: Record<string, unknown>[];
  total_rows: number;
  limit: number;
  offset: number;
}

export interface ImportJob {
  id: string;
  dataset_id: string | null;
  data_source_id: string | null;
  source_type: SourceType;
  source_name: string;
  status: JobStatus;
  rows_imported: number;
  columns_imported: number;
  started_at: string | null;
  completed_at: string | null;
  error_message: string | null;
  created_at: string;
}

export interface ImportJobListResponse {
  items: ImportJob[];
  total: number;
}

export interface UploadImportResponse {
  dataset: Dataset;
  job: ImportJob;
}

export interface ExcelSheetsResponse {
  filename: string;
  sheets: string[];
}

export interface DataSourcePayload {
  name?: string;
  db_type: DbType;
  host?: string | null;
  port?: number | null;
  database_name: string;
  username?: string | null;
  password?: string | null;
  ssl_mode?: SslMode | null;
  verify_connection?: boolean;
}

export interface DataSourceTestResponse {
  success: boolean;
  db_type: DbType;
  message: string;
  latency_ms: number | null;
}

export interface DataSource {
  id: string;
  name: string;
  db_type: DbType;
  host: string | null;
  port: number | null;
  database_name: string;
  username: string | null;
  ssl_mode: string | null;
  last_tested_at: string | null;
  last_test_status: string | null;
  created_at: string;
  updated_at: string;
}

export interface DataSourceListResponse {
  items: DataSource[];
  total: number;
}

export interface DatabaseTableColumn {
  name: string;
  type: string;
  nullable: boolean;
}

export interface DatabaseTableInfo {
  table_name: string;
  schema_name: string | null;
  columns: DatabaseTableColumn[];
}

export interface DatabaseTablesResponse {
  data_source_id: string;
  db_type: DbType;
  tables: DatabaseTableInfo[];
}

export interface DatabaseImportPayload {
  table_name: string;
  schema_name?: string | null;
  dataset_name?: string | null;
  row_limit?: number | null;
}
