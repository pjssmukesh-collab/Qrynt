import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  askAgent,
  deleteAgentSession,
  executeReviewedAgentSql,
  fetchAgentSessionDetail,
  fetchAgentSessions,
} from "../services/agentService";
import { fetchDatasets } from "../services/ingestionService";
import type { AgentMessage, AgentSessionSummary } from "../types/agent";
import type { Dataset } from "../types/ingestion";

interface AiAnalystPanelProps {
  refreshToken: number;
  canWrite?: boolean;
}

export function AiAnalystPanel({
  refreshToken,
  canWrite = true,
}: AiAnalystPanelProps) {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [sessions, setSessions] = useState<AgentSessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<AgentMessage[]>([]);

  const [question, setQuestion] = useState("");
  const [autoExecute, setAutoExecute] = useState(true);
  const [asking, setAsking] = useState(false);
  const [executingMsgId, setExecutingMsgId] = useState<string | null>(null);
  const [editedSqlByMsg, setEditedSqlByMsg] = useState<Record<string, string>>(
    {},
  );
  const [error, setError] = useState<string | null>(null);

  const loadInitial = useCallback(async () => {
    try {
      const [dsRes, sessRes] = await Promise.all([
        fetchDatasets(),
        fetchAgentSessions(),
      ]);
      setDatasets(dsRes.items.filter((d) => d.status === "completed"));
      setSessions(sessRes.items);
    } catch {
      // Errors surface on user action
    }
  }, []);

  useEffect(() => {
    void loadInitial();
  }, [loadInitial, refreshToken]);

  const handleSelectSession = async (sessionId: string) => {
    setError(null);
    setActiveSessionId(sessionId);
    try {
      const detail = await fetchAgentSessionDetail(sessionId);
      setMessages(detail.messages);
      const sqlMap: Record<string, string> = {};
      for (const m of detail.messages) {
        if (m.generated_sql) sqlMap[m.id] = m.generated_sql;
      }
      setEditedSqlByMsg(sqlMap);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load conversation.",
      );
    }
  };

  const handleNewSession = () => {
    setActiveSessionId(null);
    setMessages([]);
    setEditedSqlByMsg({});
    setError(null);
  };

  const handleDeleteSession = async (sessionId: string) => {
    try {
      await deleteAgentSession(sessionId);
      if (activeSessionId === sessionId) {
        handleNewSession();
      }
      const sessRes = await fetchAgentSessions();
      setSessions(sessRes.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to delete conversation.",
      );
    }
  };

  const handleAsk = async (event: FormEvent) => {
    event.preventDefault();
    if (!question.trim()) return;

    setAsking(true);
    setError(null);

    try {
      const res = await askAgent({
        question: question.trim(),
        session_id: activeSessionId,
        dataset_ids: selectedDatasetId ? [selectedDatasetId] : null,
        auto_execute: autoExecute,
      });

      setActiveSessionId(res.session_id);
      setMessages((prev) => [
        ...prev,
        res.user_message,
        res.assistant_message,
      ]);
      if (res.assistant_message.generated_sql) {
        setEditedSqlByMsg((prev) => ({
          ...prev,
          [res.assistant_message.id]: res.assistant_message.generated_sql ?? "",
        }));
      }
      setQuestion("");

      const sessRes = await fetchAgentSessions();
      setSessions(sessRes.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "AI Analyst request failed.",
      );
    } finally {
      setAsking(false);
    }
  };

  const handleExecuteReviewed = async (msg: AgentMessage) => {
    if (!activeSessionId) return;
    const sqlToRun = (editedSqlByMsg[msg.id] ?? msg.generated_sql ?? "").trim();
    if (!sqlToRun) return;

    setExecutingMsgId(msg.id);
    setError(null);
    try {
      const updated = await executeReviewedAgentSql(activeSessionId, {
        message_id: msg.id,
        sql: sqlToRun,
      });
      setMessages((prev) =>
        prev.map((m) => (m.id === updated.id ? updated : m)),
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Query execution failed.",
      );
    } finally {
      setExecutingMsgId(null);
    }
  };

  return (
    <div className="panel-stack">
      <section className="card" aria-labelledby="ai-analyst-heading">
        <div className="card-header">
          <div>
            <h2 id="ai-analyst-heading">AI Data Analyst (Tool-Calling Agent)</h2>
            <p className="subtitle-sm">
              Ask questions or follow-ups. Qrynt selects relevant schemas,
              discovers table relationships, generates &amp; validates read-only
              SQL, executes safely, and explains the results.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={handleNewSession}
          >
            + New Conversation
          </button>
        </div>

        <div className="form-grid" style={{ marginBottom: "1rem" }}>
          <label className="field">
            <span>Conversation History</span>
            <select
              value={activeSessionId ?? ""}
              onChange={(e) => {
                const val = e.target.value;
                if (!val) {
                  handleNewSession();
                } else {
                  void handleSelectSession(val);
                }
              }}
            >
              <option value="">New conversation...</option>
              {sessions.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.title}
                </option>
              ))}
            </select>
          </label>

          <label className="field">
            <span>Dataset Scope (optional)</span>
            <select
              value={selectedDatasetId}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
            >
              <option value="">Auto-select relevant tables</option>
              {datasets.map((ds) => (
                <option key={ds.id} value={ds.id}>
                  {ds.name} ({ds.dataset_kind}, {ds.row_count.toLocaleString()}{" "}
                  rows)
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="checkbox-row" style={{ marginBottom: "0.75rem" }}>
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={!autoExecute}
              onChange={(e) => setAutoExecute(!e.target.checked)}
            />
            Review generated SQL before execution
          </label>
          {activeSessionId && canWrite && (
            <button
              type="button"
              className="btn btn-danger btn-sm"
              onClick={() => void handleDeleteSession(activeSessionId)}
            >
              Delete Conversation
            </button>
          )}
        </div>

        {messages.length > 0 && (
          <div className="chat-thread">
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`chat-bubble ${
                  msg.role === "user" ? "chat-user" : "chat-assistant"
                }`}
              >
                <div className="chat-header">
                  <strong>
                    {msg.role === "user" ? "You" : "Qrynt AI Analyst"}
                  </strong>
                  <span className="meta">
                    {new Date(msg.created_at).toLocaleTimeString()}
                  </span>
                </div>

                <p className="chat-content">{msg.content}</p>

                {msg.tool_calls.length > 0 && (
                  <details className="tool-trace">
                    <summary>
                      Tool Calls ({msg.tool_calls.length})
                    </summary>
                    <ul className="tool-trace-list">
                      {msg.tool_calls.map((tc, i) => (
                        <li key={i}>
                          <span
                            className={`pill ${
                              tc.status === "success"
                                ? "pill-ok"
                                : tc.status === "blocked"
                                  ? "pill-warn"
                                  : "pill-error"
                            }`}
                          >
                            {tc.tool_name}
                          </span>{" "}
                          <span className="meta">
                            {tc.summary} ({tc.duration_ms} ms)
                          </span>
                        </li>
                      ))}
                    </ul>
                  </details>
                )}

                {msg.generated_sql && (
                  <div className="sql-box">
                    <div className="card-header">
                      <span className="status-label">Generated SQL</span>
                      {msg.execution_status && (
                        <span
                          className={`pill ${
                            msg.execution_status === "executed"
                              ? "pill-ok"
                              : msg.execution_status === "pending_review"
                                ? "pill-warn"
                                : "pill-error"
                          }`}
                        >
                          {msg.execution_status}
                        </span>
                      )}
                    </div>

                    {msg.execution_status === "pending_review" ? (
                      <div className="form-stack">
                        <textarea
                          className="sql-editor"
                          rows={5}
                          value={editedSqlByMsg[msg.id] ?? msg.generated_sql}
                          onChange={(e) =>
                            setEditedSqlByMsg((prev) => ({
                              ...prev,
                              [msg.id]: e.target.value,
                            }))
                          }
                        />
                        <div className="actions-row">
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => void handleExecuteReviewed(msg)}
                            disabled={executingMsgId === msg.id}
                          >
                            {executingMsgId === msg.id
                              ? "Executing & Explaining..."
                              : "Execute Reviewed SQL & Explain"}
                          </button>
                        </div>
                      </div>
                    ) : (
                      <pre className="sql-pre">{msg.generated_sql}</pre>
                    )}
                  </div>
                )}

                {msg.result_preview && (
                  <div className="subpanel">
                    <p className="meta">
                      Returned {msg.result_preview.row_count.toLocaleString()}{" "}
                      row(s)
                      {msg.execution_time_ms !== null
                        ? ` in ${msg.execution_time_ms} ms`
                        : ""}
                      {msg.result_preview.truncated ? " (truncated)" : ""}
                    </p>
                    {msg.result_preview.rows.length > 0 && (
                      <div className="table-wrap">
                        <table className="data-table">
                          <thead>
                            <tr>
                              {msg.result_preview.columns.map((col) => (
                                <th key={col}>{col}</th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {msg.result_preview.rows.map((row, rIdx) => (
                              <tr key={rIdx}>
                                {msg.result_preview!.columns.map((col) => {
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
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        <form
          className="form-stack"
          style={{ marginTop: "1rem" }}
          onSubmit={(e) => void handleAsk(e)}
        >
          <label className="field">
            <span>
              {messages.length > 0
                ? "Ask a Follow-up Question"
                : "Ask a Data Question"}
            </span>
            <textarea
              className="question-input"
              rows={2}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={
                messages.length > 0
                  ? "e.g. Now show only 2026 data or limit to top 5"
                  : "e.g. Show me the top 10 customers based on total sales"
              }
              required
            />
          </label>
          <div className="actions-row">
            <button
              type="submit"
              className="btn btn-primary"
              disabled={asking || !question.trim()}
            >
              {asking ? "Analyzing & Running Tools..." : "Ask AI Analyst"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
