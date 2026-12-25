import { useState } from "react";
import { env } from "../config/env";
import { apiRequest } from "../services/apiClient";
import type { User } from "../types/auth";
import type { HealthResponse } from "../types/health";

interface SettingsPanelProps {
  user: User;
  health: HealthResponse | null;
  onRefreshHealth: () => void;
}

interface EvalReportSummary {
  mode: string;
  total_cases: number;
  passed_cases: number;
  failed_cases: number;
  pass_rate_pct: number;
  unsafe_sql_rejection_rate_pct: number;
  schema_selection_accuracy_pct: number;
  summary_text: string;
}

export function SettingsPanel({
  user,
  health,
  onRefreshHealth,
}: SettingsPanelProps) {
  const [runningEval, setRunningEval] = useState(false);
  const [evalReport, setEvalReport] = useState<EvalReportSummary | null>(null);
  const [evalError, setEvalError] = useState<string | null>(null);

  const handleRunEvaluation = async () => {
    setRunningEval(true);
    setEvalError(null);
    try {
      const { data } = await apiRequest<EvalReportSummary>("/evaluation/run", {
        method: "POST",
        body: JSON.stringify({ use_live_gemini: false, save_report: true }),
      });
      setEvalReport(data);
    } catch (err) {
      setEvalError(
        err instanceof Error ? err.message : "Failed to run evaluation suite.",
      );
    } finally {
      setRunningEval(false);
    }
  };

  return (
    <div className="panel-stack">
      <section className="card" aria-labelledby="account-settings-heading">
        <h2 id="account-settings-heading">Account &amp; Role Permissions</h2>
        <div className="metrics-grid">
          <div className="metric-box">
            <span className="status-label">Email</span>
            <strong>{user.email}</strong>
          </div>
          <div className="metric-box">
            <span className="status-label">Assigned Role</span>
            <strong>{user.role.toUpperCase()}</strong>
          </div>
          <div className="metric-box">
            <span className="status-label">Account Status</span>
            <strong>{user.is_active ? "Active" : "Inactive"}</strong>
          </div>
          <div className="metric-box">
            <span className="status-label">Member Since</span>
            <strong>{new Date(user.created_at).toLocaleDateString()}</strong>
          </div>
        </div>
        <p className="meta">
          {user.role === "admin"
            ? "Admin access: manage users, assign datasets, run security evaluations, and access all platform features."
            : user.role === "analyst"
              ? "Analyst access: upload files, connect external databases, run ETL pipelines, analyze schemas, and query your own datasets."
              : "Viewer access: read-only access to assigned datasets, schemas, and AI / Text-to-SQL queries."}
        </p>
      </section>

      <section className="card" aria-labelledby="system-settings-heading">
        <div className="card-header">
          <h2 id="system-settings-heading">System &amp; API Configuration</h2>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={onRefreshHealth}
          >
            Check Health
          </button>
        </div>

        <div className="metrics-grid">
          <div className="metric-box">
            <span className="status-label">API Base URL</span>
            <code>{env.apiBaseUrl}</code>
          </div>
          <div className="metric-box">
            <span className="status-label">Backend Version</span>
            <strong>{health ? `v${health.version}` : "Unavailable"}</strong>
          </div>
          <div className="metric-box">
            <span className="status-label">PostgreSQL</span>
            <strong>
              {health?.database.status === "connected"
                ? "Connected"
                : "Disconnected"}
            </strong>
          </div>
          <div className="metric-box">
            <span className="status-label">Environment</span>
            <strong>{health?.environment ?? "unknown"}</strong>
          </div>
        </div>
      </section>

      {user.role === "admin" && (
        <section className="card" aria-labelledby="eval-settings-heading">
          <div className="card-header">
            <div>
              <h2 id="eval-settings-heading">
                Security &amp; AI Evaluation Benchmark
              </h2>
              <p className="subtitle-sm" style={{ marginBottom: 0 }}>
                Run the deterministic security &amp; SQL accuracy benchmark
                suite (Admin only).
              </p>
            </div>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void handleRunEvaluation()}
              disabled={runningEval}
            >
              {runningEval ? "Running Benchmark..." : "Run Evaluation Suite"}
            </button>
          </div>

          {evalError && (
            <div className="alert alert-error" role="alert">
              {evalError}
            </div>
          )}

          {evalReport && (
            <div className="subpanel">
              <div className="metrics-grid">
                <div className="metric-box">
                  <span className="status-label">Pass Rate</span>
                  <strong>
                    {evalReport.passed_cases}/{evalReport.total_cases} (
                    {evalReport.pass_rate_pct}%)
                  </strong>
                </div>
                <div className="metric-box">
                  <span className="status-label">Unsafe SQL Blocked</span>
                  <strong>{evalReport.unsafe_sql_rejection_rate_pct}%</strong>
                </div>
                <div className="metric-box">
                  <span className="status-label">Schema Accuracy</span>
                  <strong>{evalReport.schema_selection_accuracy_pct}%</strong>
                </div>
              </div>
              <pre className="sql-pre">{evalReport.summary_text}</pre>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
