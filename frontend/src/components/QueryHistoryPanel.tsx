import { useCallback, useEffect, useState } from "react";
import { fetchQueryHistory } from "../services/text2sqlService";
import type { QueryHistoryItem, QueryStatus } from "../types/text2sql";

interface QueryHistoryPanelProps {
  refreshToken: number;
}

export function QueryHistoryPanel({ refreshToken }: QueryHistoryPanelProps) {
  const [items, setItems] = useState<QueryHistoryItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<QueryStatus | "all">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchQueryHistory();
      setItems(res.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load query history.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory, refreshToken]);

  const filtered =
    statusFilter === "all"
      ? items
      : items.filter((item) => item.status === statusFilter);

  return (
    <section className="card" aria-labelledby="query-history-heading">
      <div className="card-header">
        <div>
          <h2 id="query-history-heading">Query History</h2>
          <p className="subtitle-sm" style={{ marginBottom: 0 }}>
            Audit log of natural-language questions, generated SQL, execution
            times, and statuses.
          </p>
        </div>

        <div className="table-actions">
          <select
            className="inline-select"
            value={statusFilter}
            onChange={(e) =>
              setStatusFilter(e.target.value as QueryStatus | "all")
            }
          >
            <option value="all">All statuses</option>
            <option value="executed">Executed</option>
            <option value="generated">Generated</option>
            <option value="rejected">Rejected</option>
            <option value="failed">Failed</option>
          </select>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void loadHistory()}
            disabled={loading}
          >
            {loading ? "Loading..." : "Refresh"}
          </button>
        </div>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {loading && items.length === 0 ? (
        <p className="status-text">Loading query history...</p>
      ) : filtered.length === 0 ? (
        <p className="status-text">No queries match the selected filter.</p>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Question &amp; SQL</th>
                <th>Status</th>
                <th>Rows</th>
                <th>Latency</th>
                <th>Timestamp</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((q) => (
                <tr key={q.id}>
                  <td>
                    <strong>{q.question}</strong>
                    <div className="meta">
                      <code>{q.executed_sql ?? q.generated_sql}</code>
                    </div>
                    {q.error_message && (
                      <div className="text-error meta">{q.error_message}</div>
                    )}
                  </td>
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
                  <td className="meta">
                    {q.execution_time_ms !== null
                      ? `${q.execution_time_ms} ms`
                      : "—"}
                  </td>
                  <td className="meta">
                    {new Date(q.created_at).toLocaleString()}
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
