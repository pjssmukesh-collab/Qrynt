import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  createDataSource,
  deleteDataSource,
  fetchDataSources,
  fetchDataSourceTables,
  importDatabaseTable,
  testDatabaseConnection,
  testSavedDataSource,
} from "../services/ingestionService";
import type {
  DatabaseTableInfo,
  DataSource,
  DataSourceTestResponse,
  DbType,
  SslMode,
  UploadImportResponse,
} from "../types/ingestion";

interface DatabaseConnectionPanelProps {
  onImportComplete: (result: UploadImportResponse) => void;
}

const DEFAULT_PORTS: Record<DbType, string> = {
  postgresql: "5432",
  mysql: "3306",
  sqlite: "",
};

export function DatabaseConnectionPanel({
  onImportComplete,
}: DatabaseConnectionPanelProps) {
  const [sources, setSources] = useState<DataSource[]>([]);
  const [loadingSources, setLoadingSources] = useState(true);

  // Connection form state
  const [name, setName] = useState("");
  const [dbType, setDbType] = useState<DbType>("postgresql");
  const [host, setHost] = useState("localhost");
  const [port, setPort] = useState("5432");
  const [databaseName, setDatabaseName] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [sslMode, setSslMode] = useState<SslMode | "">("");

  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testResult, setTestResult] = useState<DataSourceTestResponse | null>(
    null,
  );
  const [formError, setFormError] = useState<string | null>(null);
  const [formSuccess, setFormSuccess] = useState<string | null>(null);

  // Saved source table browser state
  const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null);
  const [tables, setTables] = useState<DatabaseTableInfo[]>([]);
  const [loadingTables, setLoadingTables] = useState(false);
  const [tablesError, setTablesError] = useState<string | null>(null);
  const [selectedTableKey, setSelectedTableKey] = useState("");
  const [importDatasetName, setImportDatasetName] = useState("");
  const [rowLimit, setRowLimit] = useState("");
  const [importing, setImporting] = useState(false);
  const [importMessage, setImportMessage] = useState<{
    type: "ok" | "error";
    text: string;
  } | null>(null);

  const loadSources = useCallback(async () => {
    setLoadingSources(true);
    try {
      const res = await fetchDataSources();
      setSources(res.items);
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : "Failed to load saved connections.",
      );
    } finally {
      setLoadingSources(false);
    }
  }, []);

  useEffect(() => {
    void loadSources();
  }, [loadSources]);

  const handleDbTypeChange = (nextType: DbType) => {
    setDbType(nextType);
    setPort(DEFAULT_PORTS[nextType]);
    setTestResult(null);
    setFormError(null);
  };

  const buildPayload = () => ({
    db_type: dbType,
    host: dbType === "sqlite" ? null : host.trim() || null,
    port: dbType === "sqlite" ? null : port ? Number(port) : null,
    database_name: databaseName.trim(),
    username: dbType === "sqlite" ? null : username.trim() || null,
    password: dbType === "sqlite" ? null : password || null,
    ssl_mode: dbType === "sqlite" || !sslMode ? null : sslMode,
  });

  const handleTestConnection = async () => {
    setTesting(true);
    setTestResult(null);
    setFormError(null);
    try {
      const result = await testDatabaseConnection(buildPayload());
      setTestResult(result);
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : "Failed to test connection.",
      );
    } finally {
      setTesting(false);
    }
  };

  const handleSaveConnection = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      setFormError("Please enter a connection name.");
      return;
    }
    setSaving(true);
    setFormError(null);
    setFormSuccess(null);
    try {
      const saved = await createDataSource({
        ...buildPayload(),
        name: name.trim(),
      });
      setFormSuccess(`Saved connection "${saved.name}".`);
      setName("");
      setPassword("");
      setTestResult(null);
      await loadSources();
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : "Failed to save connection.",
      );
    } finally {
      setSaving(false);
    }
  };

  const handleInspectTables = async (sourceId: string) => {
    setSelectedSourceId(sourceId);
    setTables([]);
    setSelectedTableKey("");
    setTablesError(null);
    setImportMessage(null);
    setLoadingTables(true);
    try {
      const res = await fetchDataSourceTables(sourceId);
      setTables(res.tables);
      if (res.tables.length > 0) {
        const first = res.tables[0];
        setSelectedTableKey(`${first.schema_name ?? ""}::${first.table_name}`);
        setImportDatasetName(first.table_name);
      }
    } catch (err) {
      setTablesError(
        err instanceof Error ? err.message : "Unable to load database tables.",
      );
    } finally {
      setLoadingTables(false);
    }
  };

  const handleTestSaved = async (sourceId: string) => {
    setImportMessage(null);
    try {
      const result = await testSavedDataSource(sourceId);
      setImportMessage({
        type: result.success ? "ok" : "error",
        text: `${result.message}${result.latency_ms !== null ? ` (${result.latency_ms} ms)` : ""}`,
      });
      await loadSources();
    } catch (err) {
      setImportMessage({
        type: "error",
        text: err instanceof Error ? err.message : "Connection test failed.",
      });
    }
  };

  const handleDeleteSource = async (sourceId: string) => {
    try {
      await deleteDataSource(sourceId);
      if (selectedSourceId === sourceId) {
        setSelectedSourceId(null);
        setTables([]);
      }
      await loadSources();
    } catch (err) {
      setFormError(
        err instanceof Error ? err.message : "Failed to delete connection.",
      );
    }
  };

  const handleImportTable = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedSourceId || !selectedTableKey) {
      return;
    }
    const [schemaPart, tablePart] = selectedTableKey.split("::");
    setImporting(true);
    setImportMessage(null);
    try {
      const result = await importDatabaseTable(selectedSourceId, {
        table_name: tablePart,
        schema_name: schemaPart || null,
        dataset_name: importDatasetName.trim() || undefined,
        row_limit: rowLimit.trim() ? Number(rowLimit) : undefined,
      });
      setImportMessage({
        type: "ok",
        text: `Imported ${result.dataset.row_count.toLocaleString()} rows into ${result.dataset.target_table_name}.`,
      });
      onImportComplete(result);
    } catch (err) {
      setImportMessage({
        type: "error",
        text: err instanceof Error ? err.message : "Table import failed.",
      });
    } finally {
      setImporting(false);
    }
  };

  const selectedSource = sources.find((s) => s.id === selectedSourceId) ?? null;

  return (
    <div className="panel-stack">
      <section className="card" aria-labelledby="db-conn-heading">
        <h2 id="db-conn-heading">Add Database Connection</h2>
        <p className="subtitle-sm">
          Connect securely to PostgreSQL, MySQL, or SQLite. Passwords are
          encrypted before storage and never returned by the API.
        </p>

        <form className="form-stack" onSubmit={(e) => void handleSaveConnection(e)}>
          <div className="form-grid">
            <label className="field">
              <span>Connection Name</span>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Analytics Replica"
                required
              />
            </label>

            <label className="field">
              <span>Database Type</span>
              <select
                value={dbType}
                onChange={(e) => handleDbTypeChange(e.target.value as DbType)}
              >
                <option value="postgresql">PostgreSQL</option>
                <option value="mysql">MySQL</option>
                <option value="sqlite">SQLite (file path)</option>
              </select>
            </label>

            {dbType !== "sqlite" && (
              <>
                <label className="field">
                  <span>Host</span>
                  <input
                    type="text"
                    value={host}
                    onChange={(e) => setHost(e.target.value)}
                    placeholder="localhost"
                    required
                  />
                </label>

                <label className="field">
                  <span>Port</span>
                  <input
                    type="number"
                    min={1}
                    max={65535}
                    value={port}
                    onChange={(e) => setPort(e.target.value)}
                    required
                  />
                </label>
              </>
            )}

            <label className="field">
              <span>
                {dbType === "sqlite" ? "SQLite File Path" : "Database Name"}
              </span>
              <input
                type="text"
                value={databaseName}
                onChange={(e) => setDatabaseName(e.target.value)}
                placeholder={
                  dbType === "sqlite" ? "C:/data/sample.db" : "mydb"
                }
                required
              />
            </label>

            {dbType !== "sqlite" && (
              <>
                <label className="field">
                  <span>Username</span>
                  <input
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="postgres"
                    required
                  />
                </label>

                <label className="field">
                  <span>Password</span>
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    autoComplete="new-password"
                  />
                </label>

                <label className="field">
                  <span>SSL Mode (optional)</span>
                  <select
                    value={sslMode}
                    onChange={(e) => setSslMode(e.target.value as SslMode | "")}
                  >
                    <option value="">Default</option>
                    <option value="disable">disable</option>
                    <option value="prefer">prefer</option>
                    <option value="require">require</option>
                    <option value="verify-ca">verify-ca</option>
                    <option value="verify-full">verify-full</option>
                  </select>
                </label>
              </>
            )}
          </div>

          {testResult && (
            <div
              className={`alert ${testResult.success ? "alert-ok" : "alert-error"}`}
              role="status"
            >
              <strong>
                {testResult.success ? "Connection verified:" : "Test failed:"}
              </strong>{" "}
              {testResult.message}
              {testResult.latency_ms !== null &&
                ` (${testResult.latency_ms} ms)`}
            </div>
          )}

          {formError && (
            <div className="alert alert-error" role="alert">
              {formError}
            </div>
          )}

          {formSuccess && (
            <div className="alert alert-ok" role="status">
              {formSuccess}
            </div>
          )}

          <div className="actions-row">
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => void handleTestConnection()}
              disabled={testing || !databaseName.trim()}
            >
              {testing ? "Testing..." : "Test Connection"}
            </button>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={saving || !name.trim() || !databaseName.trim()}
            >
              {saving ? "Saving..." : "Save Connection"}
            </button>
          </div>
        </form>
      </section>

      <section className="card" aria-labelledby="saved-sources-heading">
        <div className="card-header">
          <h2 id="saved-sources-heading">Saved Connections</h2>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void loadSources()}
          >
            Refresh
          </button>
        </div>

        {loadingSources ? (
          <p className="status-text">Loading saved connections...</p>
        ) : sources.length === 0 ? (
          <p className="status-text">
            No saved database connections yet. Add one above to browse and import
            tables.
          </p>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Type</th>
                  <th>Target</th>
                  <th>Last Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {sources.map((src) => (
                  <tr key={src.id}>
                    <td>
                      <strong>{src.name}</strong>
                    </td>
                    <td>
                      <span className="pill pill-info">{src.db_type}</span>
                    </td>
                    <td>
                      <code>
                        {src.db_type === "sqlite"
                          ? src.database_name
                          : `${src.host}:${src.port}/${src.database_name}`}
                      </code>
                    </td>
                    <td>
                      {src.last_test_status ? (
                        <span
                          className={`pill ${
                            src.last_test_status === "connected"
                              ? "pill-ok"
                              : "pill-error"
                          }`}
                        >
                          {src.last_test_status}
                        </span>
                      ) : (
                        <span className="meta">Untested</span>
                      )}
                    </td>
                    <td>
                      <div className="table-actions">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => void handleTestSaved(src.id)}
                        >
                          Test
                        </button>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() => void handleInspectTables(src.id)}
                        >
                          Browse Tables
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => void handleDeleteSource(src.id)}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {selectedSource && (
          <div className="subpanel">
            <h3>Import Table from {selectedSource.name}</h3>
            {loadingTables ? (
              <p className="status-text">Inspecting remote database tables...</p>
            ) : tablesError ? (
              <div className="alert alert-error">{tablesError}</div>
            ) : tables.length === 0 ? (
              <p className="status-text">
                No readable tables found in this database.
              </p>
            ) : (
              <form
                className="form-stack"
                onSubmit={(e) => void handleImportTable(e)}
              >
                <div className="form-grid">
                  <label className="field">
                    <span>Source Table</span>
                    <select
                      value={selectedTableKey}
                      onChange={(e) => {
                        const val = e.target.value;
                        setSelectedTableKey(val);
                        const [, tablePart] = val.split("::");
                        setImportDatasetName(tablePart);
                      }}
                    >
                      {tables.map((t) => {
                        const key = `${t.schema_name ?? ""}::${t.table_name}`;
                        const label = t.schema_name
                          ? `${t.schema_name}.${t.table_name}`
                          : t.table_name;
                        return (
                          <option key={key} value={key}>
                            {label} ({t.columns.length} cols)
                          </option>
                        );
                      })}
                    </select>
                  </label>

                  <label className="field">
                    <span>Dataset Name</span>
                    <input
                      type="text"
                      value={importDatasetName}
                      onChange={(e) => setImportDatasetName(e.target.value)}
                      placeholder="Optional custom name"
                    />
                  </label>

                  <label className="field">
                    <span>Row Limit (optional)</span>
                    <input
                      type="number"
                      min={1}
                      max={500000}
                      value={rowLimit}
                      onChange={(e) => setRowLimit(e.target.value)}
                      placeholder="All rows"
                    />
                  </label>
                </div>

                <div className="actions-row">
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={importing || !selectedTableKey}
                  >
                    {importing ? "Importing Table..." : "Import Table"}
                  </button>
                </div>
              </form>
            )}
          </div>
        )}

        {importMessage && (
          <div
            className={`alert ${
              importMessage.type === "ok" ? "alert-ok" : "alert-error"
            }`}
            role="status"
          >
            {importMessage.text}
          </div>
        )}
      </section>
    </div>
  );
}
