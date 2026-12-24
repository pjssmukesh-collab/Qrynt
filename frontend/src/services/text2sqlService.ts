import type {
  QueryHistoryListResponse,
  SqlValidationResult,
  TextToSqlExecuteResponse,
  TextToSqlGenerateResponse,
} from "../types/text2sql";
import { apiRequest } from "./apiClient";

export async function generateSql(
  question: string,
  datasetIds?: string[],
): Promise<TextToSqlGenerateResponse> {
  const { data } = await apiRequest<TextToSqlGenerateResponse>(
    "/text2sql/generate",
    {
      method: "POST",
      body: JSON.stringify({
        question,
        dataset_ids: datasetIds && datasetIds.length > 0 ? datasetIds : null,
      }),
    },
  );
  return data;
}

export async function validateSql(sql: string): Promise<SqlValidationResult> {
  const { data } = await apiRequest<SqlValidationResult>(
    "/text2sql/validate",
    {
      method: "POST",
      body: JSON.stringify({ sql }),
    },
  );
  return data;
}

export async function executeSql(
  sql: string,
  queryId?: string | null,
  maxRows?: number,
): Promise<TextToSqlExecuteResponse> {
  const { data } = await apiRequest<TextToSqlExecuteResponse>(
    "/text2sql/execute",
    {
      method: "POST",
      body: JSON.stringify({
        sql,
        query_id: queryId ?? null,
        max_rows: maxRows ?? null,
      }),
    },
  );
  return data;
}

export async function fetchQueryHistory(): Promise<QueryHistoryListResponse> {
  const { data } = await apiRequest<QueryHistoryListResponse>(
    "/text2sql/history",
  );
  return data;
}
