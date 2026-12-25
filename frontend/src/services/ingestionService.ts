import type {
  DatabaseImportPayload,
  DatabaseTablesResponse,
  Dataset,
  DatasetListResponse,
  DatasetPreview,
  DataSource,
  DataSourceListResponse,
  DataSourcePayload,
  DataSourceTestResponse,
  ExcelSheetsResponse,
  ImportJob,
  ImportJobListResponse,
  UploadImportResponse,
} from "../types/ingestion";
import { apiRequest } from "./apiClient";

export async function inspectExcelSheets(
  file: File,
): Promise<ExcelSheetsResponse> {
  const formData = new FormData();
  formData.append("file", file);
  const { data } = await apiRequest<ExcelSheetsResponse>(
    "/datasets/excel-sheets",
    {
      method: "POST",
      body: formData,
    },
  );
  return data;
}

export async function uploadDatasetFile(
  file: File,
  options: { datasetName?: string; sheetName?: string } = {},
): Promise<UploadImportResponse> {
  const formData = new FormData();
  formData.append("file", file);
  if (options.datasetName?.trim()) {
    formData.append("dataset_name", options.datasetName.trim());
  }
  if (options.sheetName?.trim()) {
    formData.append("sheet_name", options.sheetName.trim());
  }
  const { data } = await apiRequest<UploadImportResponse>("/datasets/upload", {
    method: "POST",
    body: formData,
  });
  return data;
}

export async function fetchDatasets(): Promise<DatasetListResponse> {
  const { data } = await apiRequest<DatasetListResponse>("/datasets");
  return data;
}

export async function fetchDataset(datasetId: string): Promise<Dataset> {
  const { data } = await apiRequest<Dataset>(`/datasets/${datasetId}`);
  return data;
}

export async function fetchDatasetPreview(
  datasetId: string,
  limit = 25,
  offset = 0,
): Promise<DatasetPreview> {
  const { data } = await apiRequest<DatasetPreview>(
    `/datasets/${datasetId}/preview?limit=${limit}&offset=${offset}`,
  );
  return data;
}

export async function deleteDataset(datasetId: string): Promise<void> {
  await apiRequest<void>(`/datasets/${datasetId}`, { method: "DELETE" });
}

export async function testDatabaseConnection(
  payload: DataSourcePayload,
): Promise<DataSourceTestResponse> {
  const { data } = await apiRequest<DataSourceTestResponse>(
    "/data-sources/test",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function createDataSource(
  payload: DataSourcePayload & { name: string },
): Promise<DataSource> {
  const { data } = await apiRequest<DataSource>("/data-sources", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return data;
}

export async function fetchDataSources(): Promise<DataSourceListResponse> {
  const { data } = await apiRequest<DataSourceListResponse>("/data-sources");
  return data;
}

export async function testSavedDataSource(
  sourceId: string,
): Promise<DataSourceTestResponse> {
  const { data } = await apiRequest<DataSourceTestResponse>(
    `/data-sources/${sourceId}/test`,
    { method: "POST" },
  );
  return data;
}

export async function fetchDataSourceTables(
  sourceId: string,
): Promise<DatabaseTablesResponse> {
  const { data } = await apiRequest<DatabaseTablesResponse>(
    `/data-sources/${sourceId}/tables`,
  );
  return data;
}

export async function importDatabaseTable(
  sourceId: string,
  payload: DatabaseImportPayload,
): Promise<UploadImportResponse> {
  const { data } = await apiRequest<UploadImportResponse>(
    `/data-sources/${sourceId}/import`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
  return data;
}

export async function deleteDataSource(sourceId: string): Promise<void> {
  await apiRequest<void>(`/data-sources/${sourceId}`, { method: "DELETE" });
}

export async function fetchImportJobs(): Promise<ImportJobListResponse> {
  const { data } = await apiRequest<ImportJobListResponse>("/import-jobs");
  return data;
}

export async function fetchImportJob(jobId: string): Promise<ImportJob> {
  const { data } = await apiRequest<ImportJob>(`/import-jobs/${jobId}`);
  return data;
}


export async function assignDatasetOwner(
  datasetId: string,
  ownerId: string,
): Promise<Dataset> {
  const { data } = await apiRequest<Dataset>(`/datasets/${datasetId}/owner`, {
    method: "PATCH",
    body: JSON.stringify({ owner_id: ownerId }),
  });
  return data;
}
