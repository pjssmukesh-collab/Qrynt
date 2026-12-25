import { useCallback, useEffect, useState } from "react";
import {
  analyzeSchemas,
  fetchSchemaOverview,
  reviewSchemaRelationship,
} from "../services/schemaService";
import type {
  RelationshipStatus,
  SchemaOverview,
  SchemaTable,
} from "../types/schema";

interface SchemaExplorerPanelProps {
  refreshToken: number;
  canWrite?: boolean;
}

export function SchemaExplorerPanel({
  refreshToken,
  canWrite = true,
}: SchemaExplorerPanelProps) {
  const [overview, setOverview] = useState<SchemaOverview | null>(null);
  const [selectedTableId, setSelectedTableId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSchema = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchSchemaOverview();
      setOverview(res);
      setSelectedTableId((prev) => {
        if (prev && res.tables.some((t) => t.id === prev)) return prev;
        return res.tables[0]?.id ?? null;
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load schema metadata.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSchema();
  }, [loadSchema, refreshToken]);

  const handleAnalyze = async () => {
    setAnalyzing(true);
    setError(null);
    try {
      const res = await analyzeSchemas();
      setOverview(res);
      setSelectedTableId((prev) => {
        if (prev && res.tables.some((t) => t.id === prev)) return prev;
        return res.tables[0]?.id ?? null;
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Schema analysis failed.",
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const handleReviewRelationship = async (
    relationshipId: string,
    status: RelationshipStatus,
  ) => {
    setError(null);
    try {
      await reviewSchemaRelationship(relationshipId, { status });
      await loadSchema();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to update relationship status.",
      );
    }
  };

  const selectedTable: SchemaTable | null =
    overview?.tables.find((t) => t.id === selectedTableId) ?? null;

  return (
    <div className="panel-stack">
      <section className="card" aria-labelledby="schema-overview-heading">
        <div className="card-header">
          <div>
            <h2 id="schema-overview-heading">Database Schema Intelligence</h2>
            <p className="subtitle-sm">
              Discover tables, columns, primary/foreign keys, sample records,
              and cross-table relationships stored in PostgreSQL.
            </p>
          </div>
          {canWrite && (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void handleAnalyze()}
              disabled={analyzing}
            >
              {analyzing ? "Analyzing..." : "Analyze Imported Schemas"}
            </button>
          )}
        </div>

        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        {overview && (
          <div className="metrics-grid">
            <div className="metric-box">
              <span className="status-label">Analyzed Tables</span>
              <strong>{overview.total_tables}</strong>
            </div>
            <div className="metric-box">
              <span className="status-label">Total Columns</span>
              <strong>{overview.total_columns}</strong>
            </div>
            <div className="metric-box">
              <span className="status-label">Detected Relationships</span>
              <strong>{overview.total_relationships}</strong>
            </div>
          </div>
        )}

        {loading && !overview ? (
          <p className="status-text">Loading schema catalog...</p>
        ) : !overview || overview.tables.length === 0 ? (
          <p className="status-text">
            No analyzed schemas yet. Import a dataset and click{" "}
            <strong>Analyze Imported Schemas</strong> above.
          </p>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Dataset / Table</th>
                  <th>PostgreSQL Table</th>
                  <th>Rows / Cols</th>
                  <th>Primary Key(s)</th>
                  <th>Description</th>
                </tr>
              </thead>
              <tbody>
                {overview.tables.map((tbl) => {
                  const isSelected = tbl.id === selectedTableId;
                  return (
                    <tr
                      key={tbl.id}
                      className={isSelected ? "row-selected" : "row-clickable"}
                      onClick={() => setSelectedTableId(tbl.id)}
                    >
                      <td>
                        <strong>{tbl.display_name}</strong>
                      </td>
                      <td>
                        <code>
                          {tbl.schema_name
                            ? `${tbl.schema_name}.${tbl.table_name}`
                            : tbl.table_name}
                        </code>
                      </td>
                      <td>
                        {tbl.row_count.toLocaleString()} / {tbl.column_count}
                      </td>
                      <td>
                        {tbl.primary_key_columns.length > 0 ? (
                          tbl.primary_key_columns.map((pk) => (
                            <span key={pk} className="pill pill-ok">
                              PK: {pk}
                            </span>
                          ))
                        ) : (
                          <span className="meta">None detected</span>
                        )}
                      </td>
                      <td className="meta">{tbl.description ?? "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selectedTable && (
        <section className="card" aria-labelledby="schema-columns-heading">
          <div className="card-header">
            <h2 id="schema-columns-heading">
              Columns: {selectedTable.display_name}
            </h2>
            <span className="meta">
              Analyzed {new Date(selectedTable.analyzed_at).toLocaleString()}
            </span>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Column</th>
                  <th>SQL / Semantic Type</th>
                  <th>Keys</th>
                  <th>Unique</th>
                  <th>Nulls</th>
                  <th>Sample Values</th>
                  <th>Description</th>
                </tr>
              </thead>
              <tbody>
                {selectedTable.columns.map((col) => (
                  <tr key={col.id}>
                    <td>
                      <strong>{col.column_name}</strong>
                    </td>
                    <td>
                      <code>{col.data_type}</code>{" "}
                      <span className="pill pill-info">
                        {col.semantic_type}
                      </span>
                    </td>
                    <td>
                      <div className="table-actions">
                        {col.is_primary_key && (
                          <span className="pill pill-ok">PK</span>
                        )}
                        {col.is_foreign_key && (
                          <span className="pill pill-warn">FK</span>
                        )}
                        {!col.is_primary_key && !col.is_foreign_key && (
                          <span className="meta">—</span>
                        )}
                      </div>
                    </td>
                    <td>{col.unique_count.toLocaleString()}</td>
                    <td>
                      {col.null_count} ({col.null_percentage}%)
                    </td>
                    <td className="meta">
                      {col.sample_values.length > 0
                        ? col.sample_values.map((v) => String(v)).join(", ")
                        : "—"}
                    </td>
                    <td className="meta">{col.description ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {selectedTable.sample_records.length > 0 && (
            <div className="subpanel">
              <h3>Sample Records ({selectedTable.sample_records.length})</h3>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      {selectedTable.columns.map((c) => (
                        <th key={c.id}>{c.column_name}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {selectedTable.sample_records.map((rec, idx) => (
                      <tr key={idx}>
                        {selectedTable.columns.map((c) => {
                          const val = rec[c.column_name];
                          return (
                            <td key={c.id}>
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
            </div>
          )}
        </section>
      )}

      {overview && overview.relationships.length > 0 && (
        <section
          className="card"
          aria-labelledby="schema-relationships-heading"
        >
          <h2 id="schema-relationships-heading">
            Detected &amp; Confirmed Relationships
          </h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Target</th>
                  <th>Type</th>
                  <th>Method &amp; Confidence</th>
                  <th>Status</th>
                  {canWrite && <th>Review</th>}
                </tr>
              </thead>
              <tbody>
                {overview.relationships.map((rel) => (
                  <tr key={rel.id}>
                    <td>
                      <strong>{rel.source_display_name}</strong>.
                      <code>{rel.source_column}</code>
                    </td>
                    <td>
                      <strong>{rel.target_display_name}</strong>.
                      <code>{rel.target_column}</code>
                    </td>
                    <td>
                      <span className="pill pill-info">
                        {rel.relationship_type}
                      </span>
                    </td>
                    <td className="meta">
                      {rel.detection_method.replace(/_/g, " ")} (
                      {Math.round(rel.confidence * 100)}%)
                    </td>
                    <td>
                      <span
                        className={`pill ${
                          rel.status === "confirmed"
                            ? "pill-ok"
                            : rel.status === "rejected"
                              ? "pill-error"
                              : "pill-warn"
                        }`}
                      >
                        {rel.status}
                      </span>
                    </td>
                    {canWrite && (
                      <td>
                        <div className="table-actions">
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() =>
                              void handleReviewRelationship(rel.id, "confirmed")
                            }
                            disabled={rel.status === "confirmed"}
                          >
                            Confirm
                          </button>
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() =>
                              void handleReviewRelationship(rel.id, "rejected")
                            }
                            disabled={rel.status === "rejected"}
                          >
                            Reject
                          </button>
                        </div>
                      </td>
                    )}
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
