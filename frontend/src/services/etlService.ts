import type {
  DataQualitySummary,
  DatasetLineageResponse,
  EtlExecuteResponse,
  EtlJobListResponse,
  EtlPreviewResponse,
  EtlTransformConfig,
} from "../types/etl";
import { apiRequest } from "./apiClient";

export async function fetchDatasetProfile(
  datasetId: string,
): Promise<DataQualitySummary> {
  const { data } = await apiRequest<DataQualitySummary>(
    `/etl/datasets/${datasetId}/profile`,
  );
  return data;
}

export async function previewDatasetEtl(
  datasetId: string,
  config: EtlTransformConfig,
): Promise<EtlPreviewResponse> {
  const { data } = await apiRequest<EtlPreviewResponse>(
    `/etl/datasets/${datasetId}/preview`,
    {
      method: "POST",
      body: JSON.stringify(config),
    },
  );
  return data;
}

export async function executeDatasetEtl(
  datasetId: string,
  config: EtlTransformConfig,
): Promise<EtlExecuteResponse> {
  const { data } = await apiRequest<EtlExecuteResponse>(
    `/etl/datasets/${datasetId}/process`,
    {
      method: "POST",
      body: JSON.stringify(config),
    },
  );
  return data;
}

export async function fetchDatasetLineage(
  datasetId: string,
): Promise<DatasetLineageResponse> {
  const { data } = await apiRequest<DatasetLineageResponse>(
    `/etl/datasets/${datasetId}/lineage`,
  );
  return data;
}

export async function fetchEtlJobs(
  sourceDatasetId?: string,
): Promise<EtlJobListResponse> {
  const query = sourceDatasetId
    ? `?source_dataset_id=${encodeURIComponent(sourceDatasetId)}`
    : "";
  const { data } = await apiRequest<EtlJobListResponse>(`/etl/jobs${query}`);
  return data;
}
