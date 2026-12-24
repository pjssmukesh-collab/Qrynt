import type { Dataset, JobStatus } from "./ingestion";

export type InferredDataType =
  | "integer"
  | "float"
  | "boolean"
  | "datetime"
  | "text";

export type MissingValueStrategy =
  | "none"
  | "drop_rows"
  | "fill_constant"
  | "fill_mean"
  | "fill_median"
  | "fill_mode";

export type DuplicateKeepStrategy = "first" | "last";

export type InvalidDataStrategy =
  | "coerce_to_null"
  | "drop_invalid_rows"
  | "fail_on_invalid";

export interface ColumnQualityProfile {
  name: string;
  dtype: string;
  missing_count: number;
  missing_percentage: number;
  unique_count: number;
  inferred_type: InferredDataType;
  type_mismatch_count: number;
  whitespace_issues: number;
  sample_values: unknown[];
  issues: string[];
}

export interface DataQualitySummary {
  row_count: number;
  column_count: number;
  total_missing_cells: number;
  missing_percentage: number;
  duplicate_row_count: number;
  total_type_mismatches: number;
  quality_score: number;
  columns: ColumnQualityProfile[];
}

export interface ColumnTypeConversion {
  column: string;
  target_type: InferredDataType;
  invalid_strategy: InvalidDataStrategy;
}

export interface EtlTransformConfig {
  output_dataset_name?: string;
  standardize_column_names: boolean;
  column_renames: Record<string, string>;
  trim_whitespace: boolean;
  missing_values: {
    strategy: MissingValueStrategy;
    fill_value?: string | number | boolean | null;
    columns?: string[] | null;
  };
  duplicates: {
    remove_duplicates: boolean;
    subset_columns?: string[] | null;
    keep: DuplicateKeepStrategy;
  };
  type_conversions: ColumnTypeConversion[];
  preview_limit: number;
}

export interface EtlPreviewResponse {
  source_dataset_id: string;
  source_dataset_name: string;
  before_columns: string[];
  before_rows: Record<string, unknown>[];
  after_columns: string[];
  after_rows: Record<string, unknown>[];
  quality_before: DataQualitySummary;
  quality_after: DataQualitySummary;
  operations_applied: string[];
}

export interface EtlJob {
  id: string;
  source_dataset_id: string;
  target_dataset_id: string | null;
  status: JobStatus;
  operations: Record<string, unknown>;
  quality_report: Record<string, unknown> | null;
  rows_before: number;
  rows_after: number;
  columns_before: number;
  columns_after: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface EtlJobListResponse {
  items: EtlJob[];
  total: number;
}

export interface EtlExecuteResponse {
  dataset: Dataset;
  job: EtlJob;
  quality_before: DataQualitySummary;
  quality_after: DataQualitySummary;
  operations_applied: string[];
}

export interface DatasetLineageResponse {
  dataset: Dataset;
  parent_dataset: Dataset | null;
  processed_versions: Dataset[];
  etl_jobs: EtlJob[];
}
