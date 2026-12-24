export type QueryStatus = "generated" | "executed" | "failed" | "rejected";

export interface SqlValidationResult {
  is_valid: boolean;
  normalized_sql: string;
  errors: string[];
}

export interface TextToSqlGenerateResponse {
  query_id: string;
  question: string;
  sql: string;
  explanation: string | null;
  dialect: string;
  tables_referenced: string[];
  validation: SqlValidationResult;
}

export interface TextToSqlExecuteResponse {
  query_id: string | null;
  sql: string;
  columns: string[];
  rows: Record<string, unknown>[];
  row_count: number;
  truncated: boolean;
  execution_time_ms: number;
}

export interface QueryHistoryItem {
  id: string;
  question: string;
  generated_sql: string;
  executed_sql: string | null;
  explanation: string | null;
  dialect: string;
  status: QueryStatus;
  row_count: number | null;
  execution_time_ms: float | number | null;
  error_message: string | null;
  created_at: string;
}

type float = number;

export interface QueryHistoryListResponse {
  items: QueryHistoryItem[];
  total: number;
}
