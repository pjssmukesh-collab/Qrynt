import { useCallback, useEffect, useState } from "react";
import { fetchEtlJobs } from "../services/etlService";
import type { EtlJob } from "../types/etl";

interface EtlJobsListPanelProps {
  refreshToken: number;
}

function formatDate(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString() : "—";
}

export function EtlJobsListPanel({ refreshToken }: EtlJobsListPanelProps) {
  const [jobs, setJobs] = useState<EtlJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadJobs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchEtlJobs();
      setJobs(res.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load ETL jobs.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadJobs();
  }, [loadJobs, refreshToken]);

  return (
    <section className="card" aria-labelledby="etl-jobs-heading">
      <div className="card-header">
        <h2 id="etl-jobs-heading">ETL Transformation Runs</h2>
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
        <p className="status-text">Loading ETL jobs...</p>
      ) : jobs.length === 0 ? (
        <p className="status-text">No ETL transformation runs recorded yet.</p>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Job ID</th>
                <th>Status</th>
                <th>Rows (Before &rarr; After)</th>
                <th>Cols (Before &rarr; After)</th>
                <th>Started</th>
                <th>Completed</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.id}>
                  <td>
                    <code>{job.id.slice(0, 8)}</code>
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
                    {job.rows_before.toLocaleString()} &rarr;{" "}
                    {job.rows_after.toLocaleString()}
                  </td>
                  <td>
                    {job.columns_before} &rarr; {job.columns_after}
                  </td>
                  <td className="meta">{formatDate(job.started_at)}</td>
                  <td className="meta">{formatDate(job.completed_at)}</td>
                  <td className="meta">
                    {job.error_message ? (
                      <span className="text-error">{job.error_message}</span>
                    ) : (
                      "Completed"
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
