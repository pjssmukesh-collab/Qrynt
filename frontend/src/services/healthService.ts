import type { HealthResponse } from "../types/health";
import { ApiError, apiRequest } from "./apiClient";

export async function fetchHealthStatus(): Promise<HealthResponse> {
  try {
    const { data } = await apiRequest<HealthResponse>("/health");
    return data;
  } catch (error) {
    // Backend returns 503 with a valid HealthResponse payload when DB is unreachable
    if (
      error instanceof ApiError &&
      error.status === 503 &&
      typeof error.data === "object" &&
      error.data !== null &&
      "database" in error.data
    ) {
      return error.data as HealthResponse;
    }
    throw error;
  }
}
