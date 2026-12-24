import { useCallback, useEffect, useState } from "react";
import { env } from "../config/env";
import { fetchHealthStatus } from "../services/healthService";
import type { HealthResponse } from "../types/health";

type LoadState = "loading" | "ready" | "error";

const PLANNED_MODULES = [
  {
    name: "Data Ingestion",
    description: "Connectors and upload pipelines for structured and semi-structured sources.",
  },
  {
    name: "ETL Pipelines",
    description: "Modular transformation, validation, and scheduling workflows.",
  },
  {
    name: "Text-to-SQL",
    description: "Natural language query translation over PostgreSQL schemas.",
  },
  {
    name: "AI Agents & Analytics",
    description: "Autonomous reasoning, insight generation, and interactive dashboards.",
  },
];

export function HomePage() {
  const [state, setState] = useState<LoadState>("loading");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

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

  const isHealthy = health?.status === "ok";
  const isDbConnected = health?.database.status === "connected";

  return (
    <main className="container">
      <header className="hero">
        <span className="badge">Foundation Phase</span>
        <h1>DataMind AI</h1>
        <p className="subtitle">
          Modular data intelligence platform built with React, TypeScript, Vite,
          FastAPI, SQLAlchemy, and PostgreSQL.
        </p>
      </header>

      <section className="card" aria-labelledby="system-status-heading">
        <div className="card-header">
          <h2 id="system-status-heading">System Status</h2>
          <button
            type="button"
            className="refresh-btn"
            onClick={() => void checkHealth()}
            disabled={state === "loading"}
          >
            {state === "loading" ? "Checking..." : "Refresh"}
          </button>
        </div>

        <p className="endpoint-hint">
          API Endpoint: <code>{env.apiBaseUrl}/health</code>
        </p>

        {state === "loading" && (
          <p className="status-text">Checking backend and database connectivity...</p>
        )}

        {state === "error" && (
          <div className="status-box status-error">
            <strong>Backend Unreachable</strong>
            <p>{errorMessage}</p>
            <p className="hint">
              Ensure the FastAPI server is running on{" "}
              <code>{env.apiBaseUrl}</code>.
            </p>
          </div>
        )}

        {state === "ready" && health && (
          <div className="status-grid">
            <div
              className={`status-box ${isHealthy ? "status-ok" : "status-warn"}`}
            >
              <span className="status-label">Backend API</span>
              <strong>{isHealthy ? "Healthy" : "Degraded"}</strong>
              <span className="meta">
                {health.app_name} v{health.version} ({health.environment})
              </span>
            </div>

            <div
              className={`status-box ${isDbConnected ? "status-ok" : "status-error"}`}
            >
              <span className="status-label">PostgreSQL ({health.database.dialect})</span>
              <strong>
                {isDbConnected ? "Connected" : "Disconnected"}
              </strong>
              <span className="meta">
                {health.database.detail ?? "SQLAlchemy connection verified"}
              </span>
            </div>
          </div>
        )}
      </section>

      <section className="card" aria-labelledby="roadmap-heading">
        <h2 id="roadmap-heading">Architecture Foundation</h2>
        <p className="subtitle-sm">
          The following modules are planned for upcoming phases:
        </p>
        <div className="modules-grid">
          {PLANNED_MODULES.map((mod) => (
            <div key={mod.name} className="module-item">
              <h3>{mod.name}</h3>
              <p>{mod.description}</p>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}
