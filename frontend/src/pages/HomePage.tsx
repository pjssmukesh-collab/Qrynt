import { useCallback, useEffect, useState } from "react";
import { DatabaseConnectionPanel } from "../components/DatabaseConnectionPanel";
import { DatasetsPanel } from "../components/DatasetsPanel";
import { FileUploadPanel } from "../components/FileUploadPanel";
import { ImportJobsPanel } from "../components/ImportJobsPanel";
import { env } from "../config/env";
import { fetchHealthStatus } from "../services/healthService";
import type { HealthResponse } from "../types/health";
import type { UploadImportResponse } from "../types/ingestion";

type LoadState = "loading" | "ready" | "error";
type ActiveTab = "upload" | "databases" | "datasets" | "jobs";

export function HomePage() {
  const [state, setState] = useState<LoadState>("loading");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<ActiveTab>("upload");
  const [refreshToken, setRefreshToken] = useState(0);

  const checkHealth = useCallback(async () => {
    setState("loading");
    setErrorMessage(null);
    try {
      const result = await fetchHealthStatus();
      setHealth(result);
      setState("ready");
    } catch (err) {
      setHealth(null);
      setErrorMessage(
        err instanceof Error
          ? err.message
          : "Unable to reach the DataMind AI backend.",
      );
      setState("error");
    }
  }, []);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  const handleImportComplete = (_result: UploadImportResponse) => {
    setRefreshToken((prev) => prev + 1);
  };

  const isHealthy = health?.status === "ok";
  const isDbConnected = health?.database.status === "connected";

  return (
    <main className="container">
      <header className="hero">
        <div className="hero-top">
          <div>
            <span className="badge">v0.2.0 &middot; Database &amp; Data Ingestion</span>
            <h1>DataMind AI</h1>
            <p className="subtitle">
              Import CSV, Excel, and external database tables into PostgreSQL
              for future analysis and AI-powered querying.
            </p>
          </div>

          <div className="health-strip" aria-live="polite">
            <span
              className={`pill ${
                state === "loading"
                  ? "pill-warn"
                  : isHealthy
                    ? "pill-ok"
                    : "pill-error"
              }`}
              title={`API: ${env.apiBaseUrl}/health`}
            >
              API: {state === "loading" ? "Checking" : isHealthy ? "Healthy" : "Down"}
            </span>
            <span
              className={`pill ${
                state === "loading"
                  ? "pill-warn"
                  : isDbConnected
                    ? "pill-ok"
                    : "pill-error"
              }`}
            >
              PostgreSQL:{" "}
              {state === "loading"
                ? "Checking"
                : isDbConnected
                  ? "Connected"
                  : "Disconnected"}
            </span>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => void checkHealth()}
              disabled={state === "loading"}
            >
              Refresh
            </button>
          </div>
        </div>

        {state === "error" && errorMessage && (
          <div className="alert alert-error">
            <strong>Backend unreachable:</strong> {errorMessage} (check{" "}
            <code>{env.apiBaseUrl}</code>)
          </div>
        )}
      </header>

      <nav className="tabs" role="tablist" aria-label="Data ingestion workspace">
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "upload"}
          className={`tab-btn ${activeTab === "upload" ? "tab-active" : ""}`}
          onClick={() => setActiveTab("upload")}
        >
          Upload Files
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "databases"}
          className={`tab-btn ${activeTab === "databases" ? "tab-active" : ""}`}
          onClick={() => setActiveTab("databases")}
        >
          Database Connections
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "datasets"}
          className={`tab-btn ${activeTab === "datasets" ? "tab-active" : ""}`}
          onClick={() => setActiveTab("datasets")}
        >
          Datasets
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "jobs"}
          className={`tab-btn ${activeTab === "jobs" ? "tab-active" : ""}`}
          onClick={() => setActiveTab("jobs")}
        >
          Import Status
        </button>
      </nav>

      <div className="tab-content">
        {activeTab === "upload" && (
          <FileUploadPanel onImportComplete={handleImportComplete} />
        )}
        {activeTab === "databases" && (
          <DatabaseConnectionPanel onImportComplete={handleImportComplete} />
        )}
        {activeTab === "datasets" && (
          <DatasetsPanel refreshToken={refreshToken} />
        )}
        {activeTab === "jobs" && (
          <ImportJobsPanel refreshToken={refreshToken} />
        )}
      </div>
    </main>
  );
}
