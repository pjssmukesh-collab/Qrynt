import { useCallback, useEffect, useState } from "react";
import { fetchImportJobs } from "../services/ingestionService";
import type { ImportJob } from "../types/ingestion";

interface ImportJobsPanelProps {
  refreshToken: number;
}

function formatDate(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : "—";
}

export function ImportJobsPanel({ refreshToken }: ImportJobsPanelProps) {
  const [jobs, setJobs] = useState<ImportJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadJobs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchImportJobs();
      setJobs(res.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load import jobs.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadJobs();
  }, [loadJobs, refreshToken]);

  return (
    <section className="card" aria-labelledby="jobs-heading">
      <div className="card-header">
        <h2 id="jobs-heading">Import Status &amp; History</h2>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => void loadJobs()}
          disabled={loading}
        >
          {loading ? "Loading..." : "Refresh"}
        </button>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {loading && jobs.length === 0 ? (
        <p className="status-text">Loading import jobs...</p>
      ) : jobs.length === 0 ? (
        <p className="status-text">No import runs recorded yet.</p>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Source</th>
                <th>Type</th>
                <th>Status</th>
                <th>Rows / Cols</th>
                <th>Started</th>
                <th>Completed</th>
                <th>Notes</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.id}>
                  <td>
                    <strong>{job.source_name}</strong>
                  </td>
                  <td>
                    <span className="pill pill-info">{job.source_type}</span>
                  </td>
                  <td>
                    <span
                      className={`pill ${
                        job.status === "completed"
                          ? "pill-ok"
                          : job.status === "failed"
                            ? "pill-error"
                            : "pill-warn"
                      }`}
                    >
                      {job.status}
                    </span>
                  </td>
                  <td>
                    {job.rows_imported.toLocaleString()} / {job.columns_imported}
                  </td>
                  <td className="meta">{formatDate(job.started_at)}</td>
                  <td className="meta">{formatDate(job.completed_at)}</td>
                  <td className="meta">
                    {job.error_message ? (
                      <span className="text-error">{job.error_message}</span>
                    ) : (
                      "OK"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
