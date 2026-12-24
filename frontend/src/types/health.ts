export interface DatabaseStatus {
  status: "connected" | "disconnected";
  dialect: string;
  detail: string | null;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  app_name: string;
  version: string;
  environment: string;
  timestamp: string;
  database: DatabaseStatus;
}
