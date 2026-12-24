import { useCallback, useEffect, useState, type FormEvent } from "react";
import { fetchDatasets } from "../services/ingestionService";
import {
  executeSql,
  fetchQueryHistory,
  generateSql,
  validateSql,
} from "../services/text2sqlService";
import type { Dataset } from "../types/ingestion";
import type {
  QueryHistoryItem,
  SqlValidationResult,
  TextToSqlExecuteResponse,
} from "../types/text2sql";

interface TextToSqlPanelProps {
  refreshToken: number;
}

export function TextToSqlPanel({ refreshToken }: TextToSqlPanelProps) {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>("");
  const [question, setQuestion] = useState("");
  const [generating, setGenerating] = useState(false);

  const [queryId, setQueryId] = useState<string | null>(null);
  const [sql, setSql] = useState("");
  const [explanation, setExplanation] = useState<string | null>(null);
  const [validation, setValidation] = useState<SqlValidationResult | null>(
    null,
  );
  const [executing, setExecuting] = useState(false);
  const [result, setResult] = useState<TextToSqlExecuteResponse | null>(null);
  const [history, setHistory] = useState<QueryHistoryItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadContext = useCallback(async () => {
    try {
      const [dsRes, histRes] = await Promise.all([
        fetchDatasets(),
        fetchQueryHistory(),
      ]);
      setDatasets(dsRes.items.filter((d) => d.status === "completed"));
      setHistory(histRes.items);
    } catch {
      // Non-blocking on initial mount; errors surface on user action
    }
  }, []);

  useEffect(() => {
    void loadContext();
  }, [loadContext, refreshToken]);

  const handleGenerate = async (event: FormEvent) => {
    event.preventDefault();
    if (!question.trim()) return;

    setGenerating(true);
    setError(null);
    setResult(null);

    try {
      const res = await generateSql(
        question.trim(),
        selectedDatasetId ? [selectedDatasetId] : undefined,
      );
      setQueryId(res.query_id);
      setSql(res.sql);
      setExplanation(res.explanation);
      setValidation(res.validation);
      const histRes = await fetchQueryHistory();
      setHistory(histRes.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to generate SQL query.",
      );
    } finally {
      setGenerating(false);
    }
  };

  const handleValidate = async () => {
    if (!sql.trim()) return;
    setError(null);
    try {
      const res = await validateSql(sql);
      setValidation(res);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to validate SQL query.",
      );
    }
  };

  const handleExecute = async () => {
    if (!sql.trim()) return;
    setExecuting(true);
    setError(null);
    setResult(null);

    try {
      const res = await executeSql(sql, queryId);
      setResult(res);
      setValidation({
        is_valid: true,
        normalized_sql: res.sql,
        errors: [],
      });
      const histRes = await fetchQueryHistory();
      setHistory(histRes.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to execute SQL query.",
      );
      const histRes = await fetchQueryHistory();
      setHistory(histRes.items);
    } finally {
      setExecuting(false);
    }
  };

  const loadFromHistory = (item: QueryHistoryItem) => {
    setQuestion(item.question);
    setQueryId(item.id);
    setSql(item.executed_sql ?? item.generated_sql);
    setExplanation(item.explanation);
    setValidation(null);
    setResult(null);
    setError(null);
  };

  return (
    <div className="panel-stack">
      <section className="card" aria-labelledby="text2sql-heading">
        <h2 id="text2sql-heading">Ask Questions in Natural Language</h2>
        <p className="subtitle-sm">
          Gemini translates your question into a read-only SQL query using your
          discovered schemas and table relationships. Review the SQL before
          executing.
        </p>

        <form className="form-stack" onSubmit={(e) => void handleGenerate(e)}>
          <div className="form-grid">
            <label className="field">
              <span>Dataset Scope (optional)</span>
              <select
                value={selectedDatasetId}
                onChange={(e) => setSelectedDatasetId(e.target.value)}
              >
                <option value="">All analyzed datasets</option>
                {datasets.map((ds) => (
                  <option key={ds.id} value={ds.id}>
                    {ds.name} ({ds.dataset_kind}, {ds.row_count.toLocaleString()}{" "}
                    rows)
                  </option>
                ))}
              </select>
            </label>
          </div>

          <label className="field">
            <span>Your Question</span>
            <textarea
              className="question-input"
              rows={3}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. Show total order amount per customer sorted from highest to lowest"
              required
            />
          </label>

          {error && (
            <div className="alert alert-error" role="alert">
              {error}
            </div>
          )}

          <div className="actions-row">
            <button
              type="submit"
              className="btn btn-primary"
              disabled={generating || !question.trim()}
            >
              {generating ? "Generating SQL..." : "Generate SQL"}
            </button>
          </div>
        </form>
      </section>

      {sql && (
        <section className="card" aria-labelledby="sql-review-heading">
          <div className="card-header">
            <h2 id="sql-review-heading">Review Generated SQL</h2>
            {validation && (
              <span
                className={`pill ${
                  validation.is_valid ? "pill-ok" : "pill-error"
                }`}
              >
                {validation.is_valid ? "Read-Only Validated" : "Blocked / Unsafe"}
              </span>
            )}
          </div>

          {explanation && <p className="subtitle-sm">{explanation}</p>}

          <label className="field">
            <span>SQL Query (read-only SELECT only)</span>
            <textarea
              className="sql-editor"
              rows={6}
              value={sql}
              onChange={(e) => {
                setSql(e.target.value);
                setValidation(null);
              }}
            />
          </label>

          {validation && !validation.is_valid && (
            <div className="alert alert-error" role="alert">
              <strong>Validation failed:</strong>{" "}
              {validation.errors.join(" ")}
            </div>
          )}

          <div className="actions-row" style={{ marginTop: "0.9rem" }}>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => void handleValidate()}
              disabled={executing || !sql.trim()}
            >
              Validate SQL
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void handleExecute()}
              disabled={executing || !sql.trim()}
            >
              {executing ? "Executing..." : "Execute Read-Only Query"}
            </button>
          </div>
        </section>
      )}

      {result && (
        <section className="card" aria-labelledby="sql-results-heading">
          <div className="card-header">
            <h2 id="sql-results-heading">Query Results</h2>
            <span className="meta">
              {result.row_count.toLocaleString()} row(s) &middot;{" "}
              {result.execution_time_ms} ms
              {result.truncated ? " (truncated to row limit)" : ""}
            </span>
          </div>

          {result.rows.length === 0 ? (
            <p className="status-text">Query returned 0 rows.</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    {result.columns.map((col) => (
                      <th key={col}>{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {result.rows.map((row, idx) => (
                    <tr key={idx}>
                      {result.columns.map((col) => {
                        const val = row[col];
                        return (
                          <td key={col}>
                            {val === null || val === undefined ? (
                              <span className="null-val">null</span>
                            ) : (
                              String(val)
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {history.length > 0 && (
        <section className="card" aria-labelledby="sql-history-heading">
          <h2 id="sql-history-heading">Recent Queries</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Question</th>
                  <th>Status</th>
                  <th>Rows</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {history.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <strong>{item.question}</strong>
                      <div className="meta">
                        <code>{item.generated_sql}</code>
                      </div>
                    </td>
                    <td>
                      <span
                        className={`pill ${
                          item.status === "executed"
                            ? "pill-ok"
                            : item.status === "rejected" ||
                                item.status === "failed"
                              ? "pill-error"
                              : "pill-info"
                        }`}
                      >
                        {item.status}
                      </span>
                    </td>
                    <td>{item.row_count ?? "—"}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => loadFromHistory(item)}
                      >
                        Load
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
