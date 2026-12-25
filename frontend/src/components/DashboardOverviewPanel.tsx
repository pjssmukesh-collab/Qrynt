import { useCallback, useEffect, useState } from "react";
import { fetchEtlJobs } from "../services/etlService";
import {
  fetchDataSources,
  fetchDatasets,
  fetchImportJobs,
} from "../services/ingestionService";
import { fetchQueryHistory } from "../services/text2sqlService";
import type { User } from "../types/auth";
import type { EtlJob } from "../types/etl";
import type { Dataset, ImportJob } from "../types/ingestion";
import type { QueryHistoryItem } from "../types/text2sql";
import type { NavSection } from "./Sidebar";

interface DashboardOverviewPanelProps {
  user: User;
  refreshToken: number;
  onNavigate: (section: NavSection) => void;
}

interface DailyCount {
  date: string;
  executed: number;
  other: number;
}

function buildDailyQueryTrend(items: QueryHistoryItem[]): DailyCount[] {
  const counts = new Map<string, { executed: number; other: number }>();
  for (const item of items) {
    const day = item.created_at.slice(0, 10);
    const entry = counts.get(day) ?? { executed: 0, other: 0 };
    if (item.status === "executed") {
      entry.executed += 1;
    } else {
      entry.other += 1;
    }
    counts.set(day, entry);
  }
  return Array.from(counts.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .slice(-7)
    .map(([date, val]) => ({ date, ...val }));
}

export function DashboardOverviewPanel({
  user,
  refreshToken,
  onNavigate,
}: DashboardOverviewPanelProps) {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [dataSourcesCount, setDataSourcesCount] = useState<number | null>(null);
  const [queries, setQueries] = useState<QueryHistoryItem[]>([]);
  const [importJobs, setImportJobs] = useState<ImportJob[]>([]);
  const [etlJobs, setEtlJobs] = useState<EtlJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const canManageSources = user.role === "admin" || user.role === "analyst";

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dsRes, histRes, impRes, etlRes, srcRes] = await Promise.all([
        fetchDatasets(),
        fetchQueryHistory(),
        fetchImportJobs(),
        fetchEtlJobs(),
        canManageSources ? fetchDataSources() : Promise.resolve(null),
      ]);
      setDatasets(dsRes.items);
      setQueries(histRes.items);
      setImportJobs(impRes.items);
      setEtlJobs(etlRes.items);
      setDataSourcesCount(srcRes ? srcRes.total : null);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load dashboard analytics.",
      );
    } finally {
      setLoading(false);
    }
  }, [canManageSources]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard, refreshToken]);

  const totalRows = datasets.reduce((sum, d) => sum + d.row_count, 0);
  const executedQueries = queries.filter((q) => q.status === "executed");
  const avgExecTimeMs =
    executedQueries.length > 0
      ? Math.round(
          executedQueries.reduce(
            (sum, q) => sum + (q.execution_time_ms ?? 0),
            0,
          ) / executedQueries.length,
        )
      : 0;

  const completedJobs =
    importJobs.filter((j) => j.status === "completed").length +
    etlJobs.filter((j) => j.status === "completed").length;
  const failedJobs =
    importJobs.filter((j) => j.status === "failed").length +
    etlJobs.filter((j) => j.status === "failed").length;
  const totalJobs = importJobs.length + etlJobs.length;

  const trend = buildDailyQueryTrend(queries);
  const maxTrendVal = Math.max(
    1,
    ...trend.map((t) => t.executed + t.other),
  );

  const sourceBreakdown = [
    {
      label: "CSV",
      count: datasets.filter((d) => d.source_type === "csv").length,
    },
    {
      label: "Excel",
      count: datasets.filter((d) => d.source_type === "excel").length,
    },
    {
      label: "Database",
      count: datasets.filter((d) => d.source_type === "database").length,
    },
    {
      label: "Processed (ETL)",
      count: datasets.filter((d) => d.dataset_kind === "processed").length,
    },
  ];
  const maxSourceCount = Math.max(1, ...sourceBreakdown.map((s) => s.count));

  return (
    <div className="panel-stack">
      <section className="card welcome-banner">
        <div className="welcome-content">
          <div>
            <h2>Welcome back, {user.email.split("@")[0]}</h2>
            <p className="subtitle-sm" style={{ marginBottom: 0 }}>
              Monitor your datasets, ETL pipelines, and AI-powered SQL queries
              from one workspace.
            </p>
          </div>
          <div className="actions-row">
            {canManageSources && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => onNavigate("datasets")}
              >
                Upload Data
              </button>
            )}
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onNavigate("analyst")}
            >
              Start AI Analysis
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => void loadDashboard()}
              disabled={loading}
            >
              {loading ? "Refreshing..." : "Refresh"}
            </button>
          </div>
        </div>
      </section>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      <div className="kpi-grid">
        <div className="kpi-card">
          <span className="status-label">Total Datasets</span>
          <strong className="kpi-value">
            {loading ? "—" : datasets.length}
          </strong>
          <span className="meta">
            {totalRows.toLocaleString()} total rows stored
          </span>
        </div>

        <div className="kpi-card">
          <span className="status-label">Database Connections</span>
          <strong className="kpi-value">
            {loading
              ? "—"
              : dataSourcesCount !== null
                ? dataSourcesCount
                : "Read-only"}
          </strong>
          <span className="meta">
            {canManageSources
              ? "Encrypted external sources"
              : "Managed by Analysts & Admins"}
          </span>
        </div>

        <div className="kpi-card">
          <span className="status-label">Queries Executed</span>
          <strong className="kpi-value">
            {loading ? "—" : executedQueries.length}
          </strong>
          <span className="meta">
            {queries.length} total &middot; {avgExecTimeMs} ms avg
          </span>
        </div>

        <div className="kpi-card">
          <span className="status-label">Import &amp; ETL Jobs</span>
          <strong className="kpi-value">{loading ? "—" : totalJobs}</strong>
          <span className="meta">
            {completedJobs} completed &middot; {failedJobs} failed
          </span>
        </div>
      </div>

      <div className="dashboard-grid">
        <section className="card">
          <div className="card-header">
            <h3>Query Execution Trends</h3>
            <span className="meta">Last 7 active days</span>
          </div>
          {trend.length === 0 ? (
            <p className="status-text">
              No queries executed yet. Ask the AI Analyst or run Text-to-SQL to
              see trends.
            </p>
          ) : (
            <div className="bar-chart">
              {trend.map((day) => {
                const total = day.executed + day.other;
                const heightPct = Math.round((total / maxTrendVal) * 100);
                return (
                  <div key={day.date} className="bar-col">
                    <span className="bar-val">{total}</span>
                    <div className="bar-track">
                      <div
                        className="bar-fill"
                        style={{ height: `${Math.max(12, heightPct)}%` }}
                        title={`${day.date}: ${day.executed} executed, ${day.other} other`}
                      />
                    </div>
                    <span className="bar-label">{day.date.slice(5)}</span>
                  </div>
                );
              })}
            </div>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <h3>Dataset Breakdown</h3>
            <span className="meta">By source &amp; processing stage</span>
          </div>
          {datasets.length === 0 ? (
            <p className="status-text">
              No datasets yet. Upload a CSV/Excel file or import from a
              database.
            </p>
          ) : (
            <div className="h-bars">
              {sourceBreakdown.map((item) => (
                <div key={item.label} className="h-bar-row">
                  <div className="h-bar-meta">
                    <span>{item.label}</span>
                    <strong>{item.count}</strong>
                  </div>
                  <div className="h-bar-track">
                    <div
                      className="h-bar-fill"
                      style={{
                        width: `${Math.round((item.count / maxSourceCount) * 100)}%`,
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <div className="dashboard-grid">
        <section className="card">
          <div className="card-header">
            <h3>Recent Query Activity</h3>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate("history")}
            >
              View All
            </button>
          </div>
          {queries.length === 0 ? (
            <p className="status-text">No recent queries.</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Question</th>
                    <th>Status</th>
                    <th>Rows</th>
                  </tr>
                </thead>
                <tbody>
                  {queries.slice(0, 5).map((q) => (
                    <tr key={q.id}>
                      <td>{q.question}</td>
                      <td>
                        <span
                          className={`pill ${
                            q.status === "executed"
                              ? "pill-ok"
                              : q.status === "rejected" || q.status === "failed"
                                ? "pill-error"
                                : "pill-info"
                          }`}
                        >
                          {q.status}
                        </span>
                      </td>
                      <td>{q.row_count ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="card">
          <div className="card-header">
            <h3>Dataset Overview</h3>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onNavigate("datasets")}
            >
              Manage
            </button>
          </div>
          {datasets.length === 0 ? (
            <p className="status-text">No datasets available.</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Kind</th>
                    <th>Rows</th>
                  </tr>
                </thead>
                <tbody>
                  {datasets.slice(0, 5).map((ds) => (
                    <tr key={ds.id}>
                      <td>
                        <strong>{ds.name}</strong>
                      </td>
                      <td>
                        <span
                          className={`pill ${
                            ds.dataset_kind === "processed"
                              ? "pill-ok"
                              : "pill-info"
                          }`}
                        >
                          {ds.dataset_kind}
                        </span>
                      </td>
                      <td>{ds.row_count.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
