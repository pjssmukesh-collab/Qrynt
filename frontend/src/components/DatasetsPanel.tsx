import { useCallback, useEffect, useState } from "react";
import { fetchUsers } from "../services/authService";
import {
  assignDatasetOwner,
  deleteDataset,
  fetchDatasetPreview,
  fetchDatasets,
} from "../services/ingestionService";
import type { User } from "../types/auth";
import type { Dataset, DatasetPreview } from "../types/ingestion";

interface DatasetsPanelProps {
  refreshToken: number;
  canWrite?: boolean;
  isAdmin?: boolean;
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString();
}

export function DatasetsPanel({
  refreshToken,
  canWrite = true,
  isAdmin = false,
}: DatasetsPanelProps) {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [selectedDataset, setSelectedDataset] = useState<Dataset | null>(null);
  const [preview, setPreview] = useState<DatasetPreview | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(false);

  const loadDatasets = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dsRes, usersRes] = await Promise.all([
        fetchDatasets(),
        isAdmin ? fetchUsers() : Promise.resolve(null),
      ]);
      setDatasets(dsRes.items);
      if (usersRes) {
        setUsers(usersRes.items);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load imported datasets.",
      );
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    void loadDatasets();
  }, [loadDatasets, refreshToken]);

  const handlePreview = async (dataset: Dataset) => {
    setSelectedDataset(dataset);
    setPreview(null);
    setLoadingPreview(true);
    setError(null);
    try {
      const res = await fetchDatasetPreview(dataset.id, 25, 0);
      setPreview(res);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load dataset preview.",
      );
    } finally {
      setLoadingPreview(false);
    }
  };

  const handleDelete = async (dataset: Dataset) => {
    setError(null);
    setNotice(null);
    try {
      await deleteDataset(dataset.id);
      if (selectedDataset?.id === dataset.id) {
        setSelectedDataset(null);
        setPreview(null);
      }
      setNotice(`Deleted dataset "${dataset.name}".`);
      await loadDatasets();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to delete dataset.",
      );
    }
  };

  const handleAssignOwner = async (dataset: Dataset, ownerId: string) => {
    if (!ownerId) return;
    setError(null);
    setNotice(null);
    try {
      await assignDatasetOwner(dataset.id, ownerId);
      setNotice(`Updated owner for "${dataset.name}".`);
      await loadDatasets();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to assign dataset owner.",
      );
    }
  };

  const q = searchQuery.trim().toLowerCase();
  const filteredDatasets = q
    ? datasets.filter(
        (ds) =>
          ds.name.toLowerCase().includes(q) ||
          (ds.original_filename ?? "").toLowerCase().includes(q) ||
          ds.source_type.toLowerCase().includes(q) ||
          ds.target_table_name.toLowerCase().includes(q),
      )
    : datasets;

  return (
    <div className="panel-stack">
      <section className="card" aria-labelledby="datasets-heading">
        <div className="card-header">
          <h2 id="datasets-heading">Imported Datasets</h2>
          <div className="table-actions">
            <input
              type="search"
              className="inline-select"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search datasets..."
              aria-label="Search datasets"
            />
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => void loadDatasets()}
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

        {notice && (
          <div className="alert alert-ok" role="status">
            {notice}
          </div>
        )}

        {loading && datasets.length === 0 ? (
          <p className="status-text">Loading datasets...</p>
        ) : filteredDatasets.length === 0 ? (
          <p className="status-text">
            {datasets.length === 0
              ? "No datasets imported yet. Upload a CSV/Excel file or import a table from a database connection."
              : "No datasets match your search."}
          </p>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Source</th>
                  <th>PostgreSQL Table</th>
                  <th>Rows / Cols</th>
                  <th>Status</th>
                  {isAdmin && <th>Owner</th>}
                  <th>Imported At</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredDatasets.map((ds) => (
                  <tr key={ds.id}>
                    <td>
                      <strong>{ds.name}</strong>
                      {ds.original_filename && (
                        <div className="meta">{ds.original_filename}</div>
                      )}
                      {ds.sheet_name && (
                        <div className="meta">Sheet: {ds.sheet_name}</div>
                      )}
                    </td>
                    <td>
                      <span className="pill pill-info">{ds.source_type}</span>{" "}
                      <span
                        className={`pill ${
                          ds.dataset_kind === "processed"
                            ? "pill-ok"
                            : "pill-warn"
                        }`}
                      >
                        {ds.dataset_kind === "processed"
                          ? `processed v${ds.version}`
                          : "raw"}
                      </span>
                    </td>
                    <td>
                      <code>
                        {ds.target_schema
                          ? `${ds.target_schema}.${ds.target_table_name}`
                          : ds.target_table_name}
                      </code>
                    </td>
                    <td>
                      {ds.row_count.toLocaleString()} / {ds.column_count}
                    </td>
                    <td>
                      <span
                        className={`pill ${
                          ds.status === "completed"
                            ? "pill-ok"
                            : ds.status === "failed"
                              ? "pill-error"
                              : "pill-warn"
                        }`}
                      >
                        {ds.status}
                      </span>
                    </td>
                    {isAdmin && (
                      <td>
                        <select
                          className="inline-select"
                          value={ds.owner_id ?? ""}
                          onChange={(e) =>
                            void handleAssignOwner(ds, e.target.value)
                          }
                          aria-label={`Assign owner for ${ds.name}`}
                        >
                          <option value="" disabled>
                            Unowned
                          </option>
                          {users.map((u) => (
                            <option key={u.id} value={u.id}>
                              {u.email} ({u.role})
                            </option>
                          ))}
                        </select>
                      </td>
                    )}
                    <td className="meta">{formatDate(ds.created_at)}</td>
                    <td>
                      <div className="table-actions">
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => void handlePreview(ds)}
                          disabled={ds.status !== "completed"}
                        >
                          Preview
                        </button>
                        {canWrite && (
                          <button
                            type="button"
                            className="btn btn-danger btn-sm"
                            onClick={() => void handleDelete(ds)}
                          >
                            Delete
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selectedDataset && (
        <section className="card" aria-labelledby="dataset-preview-heading">
          <div className="card-header">
            <h2 id="dataset-preview-heading">
              Preview: {selectedDataset.name}
            </h2>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                setSelectedDataset(null);
                setPreview(null);
              }}
            >
              Close
            </button>
          </div>

          {selectedDataset.columns_metadata.length > 0 && (
            <div className="schema-chips">
              {selectedDataset.columns_metadata.map((col) => (
                <span key={col.name} className="schema-chip">
                  <strong>{col.name}</strong>
                  <span>{col.sql_type}</span>
                </span>
              ))}
            </div>
          )}

          {loadingPreview ? (
            <p className="status-text">Loading sample rows...</p>
          ) : preview ? (
            <>
              <p className="meta">
                Showing {preview.rows.length} of{" "}
                {preview.total_rows.toLocaleString()} stored rows.
              </p>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      {preview.columns.map((col) => (
                        <th key={col}>{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.rows.map((row, idx) => (
                      <tr key={idx}>
                        {preview.columns.map((col) => {
                          const value = row[col];
                          return (
                            <td key={col}>
                              {value === null || value === undefined ? (
                                <span className="null-val">null</span>
                              ) : (
                                String(value)
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          ) : null}
        </section>
      )}
    </div>
  );
}
