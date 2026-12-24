import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  executeDatasetEtl,
  fetchDatasetLineage,
  fetchDatasetProfile,
  previewDatasetEtl,
} from "../services/etlService";
import { fetchDatasets } from "../services/ingestionService";
import type {
  ColumnTypeConversion,
  DataQualitySummary,
  DatasetLineageResponse,
  DuplicateKeepStrategy,
  EtlExecuteResponse,
  EtlPreviewResponse,
  EtlTransformConfig,
  InferredDataType,
  InvalidDataStrategy,
  MissingValueStrategy,
} from "../types/etl";
import type { Dataset } from "../types/ingestion";

interface EtlStudioPanelProps {
  refreshToken: number;
  onProcessComplete: (result: EtlExecuteResponse) => void;
}

export function EtlStudioPanel({
  refreshToken,
  onProcessComplete,
}: EtlStudioPanelProps) {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [loadingDatasets, setLoadingDatasets] = useState(true);

  const [profile, setProfile] = useState<DataQualitySummary | null>(null);
  const [loadingProfile, setLoadingProfile] = useState(false);
  const [lineage, setLineage] = useState<DatasetLineageResponse | null>(null);

  // Transform options state
  const [outputName, setOutputName] = useState("");
  const [standardizeNames, setStandardizeNames] = useState(true);
  const [trimWhitespace, setTrimWhitespace] = useState(true);
  const [missingStrategy, setMissingStrategy] =
    useState<MissingValueStrategy>("none");
  const [fillValue, setFillValue] = useState("");
  const [removeDuplicates, setRemoveDuplicates] = useState(false);
  const [duplicateKeep, setDuplicateKeep] =
    useState<DuplicateKeepStrategy>("first");
  const [typeConversions, setTypeConversions] = useState<
    ColumnTypeConversion[]
  >([]);

  const [preview, setPreview] = useState<EtlPreviewResponse | null>(null);
  const [previewTab, setPreviewTab] = useState<"after" | "before">("after");
  const [previewing, setPreviewing] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<EtlExecuteResponse | null>(null);

  const loadDatasets = useCallback(async () => {
    setLoadingDatasets(true);
    try {
      const res = await fetchDatasets();
      const ready = res.items.filter((d) => d.status === "completed");
      setDatasets(ready);
      setSelectedDatasetId((prev) => {
        if (prev && ready.some((d) => d.id === prev)) return prev;
        const firstRaw = ready.find((d) => d.dataset_kind === "raw") ?? ready[0];
        return firstRaw?.id ?? "";
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load datasets.",
      );
    } finally {
      setLoadingDatasets(false);
    }
  }, []);

  useEffect(() => {
    void loadDatasets();
  }, [loadDatasets, refreshToken]);

  const loadProfileAndLineage = useCallback(async (datasetId: string) => {
    if (!datasetId) {
      setProfile(null);
      setLineage(null);
      return;
    }
    setLoadingProfile(true);
    setError(null);
    setPreview(null);
    setSuccess(null);
    try {
      const [prof, lin] = await Promise.all([
        fetchDatasetProfile(datasetId),
        fetchDatasetLineage(datasetId),
      ]);
      setProfile(prof);
      setLineage(lin);

      // Suggest type conversions for columns with detected type mismatches
      const suggested = prof.columns
        .filter((c) => c.type_mismatch_count > 0)
        .map((c) => ({
          column: c.name,
          target_type: c.inferred_type,
          invalid_strategy: "coerce_to_null" as InvalidDataStrategy,
        }));
      setTypeConversions(suggested);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to inspect dataset quality.",
      );
    } finally {
      setLoadingProfile(false);
    }
  }, []);

  useEffect(() => {
    void loadProfileAndLineage(selectedDatasetId);
  }, [selectedDatasetId, loadProfileAndLineage]);

  const buildConfig = (): EtlTransformConfig => ({
    output_dataset_name: outputName.trim() || undefined,
    standardize_column_names: standardizeNames,
    column_renames: {},
    trim_whitespace: trimWhitespace,
    missing_values: {
      strategy: missingStrategy,
      fill_value: missingStrategy === "fill_constant" ? fillValue : undefined,
      columns: null,
    },
    duplicates: {
      remove_duplicates: removeDuplicates,
      subset_columns: null,
      keep: duplicateKeep,
    },
    type_conversions: typeConversions,
    preview_limit: 25,
  });

  const handlePreview = async () => {
    if (!selectedDatasetId) return;
    setPreviewing(true);
    setError(null);
    setSuccess(null);
    try {
      const res = await previewDatasetEtl(selectedDatasetId, buildConfig());
      setPreview(res);
      setPreviewTab("after");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to generate transformation preview.",
      );
    } finally {
      setPreviewing(false);
    }
  };

  const handleExecute = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedDatasetId) return;
    setProcessing(true);
    setError(null);
    setSuccess(null);
    try {
      const res = await executeDatasetEtl(selectedDatasetId, buildConfig());
      setSuccess(res);
      setOutputName("");
      onProcessComplete(res);
      await loadProfileAndLineage(selectedDatasetId);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "ETL processing failed.",
      );
    } finally {
      setProcessing(false);
    }
  };

  const addTypeConversion = () => {
    if (!profile || profile.columns.length === 0) return;
    const unused =
      profile.columns.find(
        (c) => !typeConversions.some((t) => t.column === c.name),
      ) ?? profile.columns[0];
    setTypeConversions((prev) => [
      ...prev,
      {
        column: unused.name,
        target_type: unused.inferred_type,
        invalid_strategy: "coerce_to_null",
      },
    ]);
  };

  const updateConversion = (
    idx: number,
    patch: Partial<ColumnTypeConversion>,
  ) => {
    setTypeConversions((prev) =>
      prev.map((item, i) => (i === idx ? { ...item, ...patch } : item)),
    );
  };

  const removeConversion = (idx: number) => {
    setTypeConversions((prev) => prev.filter((_, i) => i !== idx));
  };

  return (
    <div className="panel-stack">
      <section className="card" aria-labelledby="etl-source-heading">
        <div className="card-header">
          <h2 id="etl-source-heading">Data Cleaning &amp; Transformation (ETL)</h2>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => void loadDatasets()}
            disabled={loadingDatasets}
          >
            Refresh Datasets
          </button>
        </div>
        <p className="subtitle-sm">
          Inspect data quality, preview cleaning rules, and save a new processed
          dataset in PostgreSQL without modifying the original imported data.
        </p>

        {datasets.length === 0 ? (
          <p className="status-text">
            No completed datasets available yet. Import a CSV, Excel, or
            database table first.
          </p>
        ) : (
          <div className="form-grid">
            <label className="field">
              <span>Select Source Dataset</span>
              <select
                value={selectedDatasetId}
                onChange={(e) => setSelectedDatasetId(e.target.value)}
              >
                {datasets.map((ds) => (
                  <option key={ds.id} value={ds.id}>
                    {ds.name} ({ds.dataset_kind}, {ds.row_count.toLocaleString()}{" "}
                    rows)
                  </option>
                ))}
              </select>
            </label>

            <label className="field">
              <span>Processed Dataset Name (optional)</span>
              <input
                type="text"
                value={outputName}
                onChange={(e) => setOutputName(e.target.value)}
                placeholder="Auto-generated if left blank"
              />
            </label>
          </div>
        )}
      </section>

      {loadingProfile && (
        <section className="card">
          <p className="status-text">Profiling dataset quality with Pandas...</p>
        </section>
      )}

      {profile && !loadingProfile && (
        <>
          <section className="card" aria-labelledby="quality-profile-heading">
            <h2 id="quality-profile-heading">Data Quality Profile</h2>
            <div className="metrics-grid">
              <div className="metric-box">
                <span className="status-label">Quality Score</span>
                <strong>{profile.quality_score}%</strong>
              </div>
              <div className="metric-box">
                <span className="status-label">Rows / Cols</span>
                <strong>
                  {profile.row_count.toLocaleString()} / {profile.column_count}
                </strong>
              </div>
              <div className="metric-box">
                <span className="status-label">Missing Cells</span>
                <strong>
                  {profile.total_missing_cells.toLocaleString()} (
                  {profile.missing_percentage}%)
                </strong>
              </div>
              <div className="metric-box">
                <span className="status-label">Duplicate Rows</span>
                <strong>{profile.duplicate_row_count.toLocaleString()}</strong>
              </div>
              <div className="metric-box">
                <span className="status-label">Type Mismatches</span>
                <strong>{profile.total_type_mismatches.toLocaleString()}</strong>
              </div>
            </div>

            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Column</th>
                    <th>Stored Type</th>
                    <th>Inferred Type</th>
                    <th>Missing</th>
                    <th>Unique</th>
                    <th>Detected Issues</th>
                  </tr>
                </thead>
                <tbody>
                  {profile.columns.map((col) => (
                    <tr key={col.name}>
                      <td>
                        <strong>{col.name}</strong>
                      </td>
                      <td>
                        <code>{col.dtype}</code>
                      </td>
                      <td>
                        <span className="pill pill-info">
                          {col.inferred_type}
                        </span>
                      </td>
                      <td>
                        {col.missing_count} ({col.missing_percentage}%)
                      </td>
                      <td>{col.unique_count}</td>
                      <td className="meta">
                        {col.issues.length > 0 ? (
                          col.issues.join(" · ")
                        ) : (
                          <span className="pill pill-ok">clean</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card" aria-labelledby="etl-options-heading">
            <h2 id="etl-options-heading">Cleaning &amp; Transformation Rules</h2>
            <form className="form-stack" onSubmit={(e) => void handleExecute(e)}>
              <div className="checkbox-row">
                <label className="checkbox-label">
                  <input
                    type="checkbox"
                    checked={standardizeNames}
                    onChange={(e) => setStandardizeNames(e.target.checked)}
                  />
                  Standardize column names (<code>snake_case</code>)
                </label>

                <label className="checkbox-label">
                  <input
                    type="checkbox"
                    checked={trimWhitespace}
                    onChange={(e) => setTrimWhitespace(e.target.checked)}
                  />
                  Trim whitespace &amp; normalize blank strings
                </label>
              </div>

              <div className="form-grid">
                <label className="field">
                  <span>Missing Values Handling</span>
                  <select
                    value={missingStrategy}
                    onChange={(e) =>
                      setMissingStrategy(e.target.value as MissingValueStrategy)
                    }
                  >
                    <option value="none">Keep missing values as-is</option>
                    <option value="drop_rows">Drop rows with missing values</option>
                    <option value="fill_constant">Fill with constant value</option>
                    <option value="fill_mean">Fill numeric columns with mean</option>
                    <option value="fill_median">Fill numeric columns with median</option>
                    <option value="fill_mode">Fill columns with mode (most frequent)</option>
                  </select>
                </label>

                {missingStrategy === "fill_constant" && (
                  <label className="field">
                    <span>Constant Fill Value</span>
                    <input
                      type="text"
                      value={fillValue}
                      onChange={(e) => setFillValue(e.target.value)}
                      placeholder="e.g. Unknown or 0"
                      required
                    />
                  </label>
                )}

                <label className="field">
                  <span>Duplicate Records</span>
                  <select
                    value={removeDuplicates ? duplicateKeep : "none"}
                    onChange={(e) => {
                      const val = e.target.value;
                      if (val === "none") {
                        setRemoveDuplicates(false);
                      } else {
                        setRemoveDuplicates(true);
                        setDuplicateKeep(val as DuplicateKeepStrategy);
                      }
                    }}
                  >
                    <option value="none">Keep all records</option>
                    <option value="first">Remove duplicates (keep first)</option>
                    <option value="last">Remove duplicates (keep last)</option>
                  </select>
                </label>
              </div>

              <div className="subpanel">
                <div className="card-header">
                  <h3>Column Type Conversions &amp; Invalid Data</h3>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={addTypeConversion}
                  >
                    + Add Type Rule
                  </button>
                </div>

                {typeConversions.length === 0 ? (
                  <p className="meta">
                    No explicit type conversion rules configured.
                  </p>
                ) : (
                  <div className="form-stack">
                    {typeConversions.map((rule, idx) => (
                      <div key={`${rule.column}-${idx}`} className="rule-row">
                        <select
                          value={rule.column}
                          onChange={(e) =>
                            updateConversion(idx, { column: e.target.value })
                          }
                        >
                          {profile.columns.map((c) => (
                            <option key={c.name} value={c.name}>
                              {c.name}
                            </option>
                          ))}
                        </select>

                        <select
                          value={rule.target_type}
                          onChange={(e) =>
                            updateConversion(idx, {
                              target_type: e.target.value as InferredDataType,
                            })
                          }
                        >
                          <option value="integer">integer</option>
                          <option value="float">float</option>
                          <option value="boolean">boolean</option>
                          <option value="datetime">datetime</option>
                          <option value="text">text</option>
                        </select>

                        <select
                          value={rule.invalid_strategy}
                          onChange={(e) =>
                            updateConversion(idx, {
                              invalid_strategy:
                                e.target.value as InvalidDataStrategy,
                            })
                          }
                        >
                          <option value="coerce_to_null">
                            Invalid values → null
                          </option>
                          <option value="drop_invalid_rows">
                            Drop rows with invalid values
                          </option>
                          <option value="fail_on_invalid">
                            Fail if invalid values found
                          </option>
                        </select>

                        <button
                          type="button"
                          className="btn btn-danger btn-sm"
                          onClick={() => removeConversion(idx)}
                        >
                          Remove
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {error && (
                <div className="alert alert-error" role="alert">
                  {error}
                </div>
              )}

              {success && (
                <div className="alert alert-ok" role="status">
                  <strong>Processed dataset saved!</strong> Created{" "}
                  <strong>{success.dataset.name}</strong> (v
                  {success.dataset.version}) in{" "}
                  <code>
                    {success.dataset.target_schema
                      ? `${success.dataset.target_schema}.${success.dataset.target_table_name}`
                      : success.dataset.target_table_name}
                  </code>{" "}
                  with {success.dataset.row_count.toLocaleString()} rows.
                </div>
              )}

              <div className="actions-row">
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => void handlePreview()}
                  disabled={previewing || processing}
                >
                  {previewing ? "Generating Preview..." : "Preview Before & After"}
                </button>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={processing || previewing}
                >
                  {processing
                    ? "Processing & Saving..."
                    : "Run ETL & Save Processed Dataset"}
                </button>
              </div>
            </form>
          </section>
        </>
      )}

      {preview && (
        <section className="card" aria-labelledby="etl-preview-heading">
          <div className="card-header">
            <h2 id="etl-preview-heading">Before vs. After Preview</h2>
            <div className="table-actions">
              <button
                type="button"
                className={`btn btn-sm ${
                  previewTab === "after" ? "btn-primary" : "btn-secondary"
                }`}
                onClick={() => setPreviewTab("after")}
              >
                After ({preview.quality_after.row_count.toLocaleString()} rows)
              </button>
              <button
                type="button"
                className={`btn btn-sm ${
                  previewTab === "before" ? "btn-primary" : "btn-secondary"
                }`}
                onClick={() => setPreviewTab("before")}
              >
                Before ({preview.quality_before.row_count.toLocaleString()} rows)
              </button>
            </div>
          </div>

          <div className="metrics-grid">
            <div className="metric-box">
              <span className="status-label">Quality Score</span>
              <strong>
                {preview.quality_before.quality_score}% &rarr;{" "}
                {preview.quality_after.quality_score}%
              </strong>
            </div>
            <div className="metric-box">
              <span className="status-label">Missing Cells</span>
              <strong>
                {preview.quality_before.total_missing_cells} &rarr;{" "}
                {preview.quality_after.total_missing_cells}
              </strong>
            </div>
            <div className="metric-box">
              <span className="status-label">Duplicates</span>
              <strong>
                {preview.quality_before.duplicate_row_count} &rarr;{" "}
                {preview.quality_after.duplicate_row_count}
              </strong>
            </div>
            <div className="metric-box">
              <span className="status-label">Type Mismatches</span>
              <strong>
                {preview.quality_before.total_type_mismatches} &rarr;{" "}
                {preview.quality_after.total_type_mismatches}
              </strong>
            </div>
          </div>

          <ul className="ops-list">
            {preview.operations_applied.map((op, i) => (
              <li key={i}>{op}</li>
            ))}
          </ul>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  {(previewTab === "after"
                    ? preview.after_columns
                    : preview.before_columns
                  ).map((col) => (
                    <th key={col}>{col}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(previewTab === "after"
                  ? preview.after_rows
                  : preview.before_rows
                ).map((row, rIdx) => (
                  <tr key={rIdx}>
                    {(previewTab === "after"
                      ? preview.after_columns
                      : preview.before_columns
                    ).map((col) => {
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
        </section>
      )}

      {lineage && (lineage.processed_versions.length > 0 || lineage.parent_dataset) && (
        <section className="card" aria-labelledby="lineage-heading">
          <h2 id="lineage-heading">Dataset Version Lineage</h2>
          {lineage.parent_dataset && (
            <p className="subtitle-sm">
              Derived from original dataset:{" "}
              <strong>{lineage.parent_dataset.name}</strong> (
              <code>{lineage.parent_dataset.target_table_name}</code>)
            </p>
          )}
          {lineage.processed_versions.length > 0 && (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Processed Version</th>
                    <th>PostgreSQL Table</th>
                    <th>Rows / Cols</th>
                    <th>Created</th>
                  </tr>
                </thead>
                <tbody>
                  {lineage.processed_versions.map((ver) => (
                    <tr key={ver.id}>
                      <td>
                        <strong>{ver.name}</strong>{" "}
                        <span className="pill pill-ok">v{ver.version}</span>
                      </td>
                      <td>
                        <code>
                          {ver.target_schema
                            ? `${ver.target_schema}.${ver.target_table_name}`
                            : ver.target_table_name}
                        </code>
                      </td>
                      <td>
                        {ver.row_count.toLocaleString()} / {ver.column_count}
                      </td>
                      <td className="meta">
                        {new Date(ver.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
