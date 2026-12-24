import { useRef, useState, type DragEvent, type FormEvent } from "react";
import {
  inspectExcelSheets,
  uploadDatasetFile,
} from "../services/ingestionService";
import type { UploadImportResponse } from "../types/ingestion";

interface FileUploadPanelProps {
  onImportComplete: (result: UploadImportResponse) => void;
}

const ACCEPTED_EXTENSIONS = [".csv", ".xlsx", ".xls"];

function isExcelFile(name: string): boolean {
  const lower = name.toLowerCase();
  return lower.endsWith(".xlsx") || lower.endsWith(".xls");
}

function hasAllowedExtension(name: string): boolean {
  const lower = name.toLowerCase();
  return ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function FileUploadPanel({ onImportComplete }: FileUploadPanelProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState("");
  const [sheets, setSheets] = useState<string[]>([]);
  const [selectedSheet, setSelectedSheet] = useState("");
  const [loadingSheets, setLoadingSheets] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<UploadImportResponse | null>(null);

  const handleFileSelected = async (file: File | null) => {
    setError(null);
    setSuccess(null);
    setSheets([]);
    setSelectedSheet("");

    if (!file) {
      setSelectedFile(null);
      return;
    }

    if (!hasAllowedExtension(file.name)) {
      setSelectedFile(null);
      setError("Unsupported file format. Please choose a .csv, .xlsx, or .xls file.");
      return;
    }

    setSelectedFile(file);
    const stem = file.name.replace(/\.[^.]+$/, "");
    setDatasetName(stem);

    if (isExcelFile(file.name)) {
      setLoadingSheets(true);
      try {
        const res = await inspectExcelSheets(file);
        setSheets(res.sheets);
        setSelectedSheet(res.sheets[0] ?? "");
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Unable to inspect sheets in the selected Excel file.",
        );
      } finally {
        setLoadingSheets(false);
      }
    }
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    const dropped = event.dataTransfer.files?.[0] ?? null;
    void handleFileSelected(dropped);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!selectedFile) {
      setError("Please select a CSV or Excel file to upload.");
      return;
    }

    setUploading(true);
    setError(null);
    setSuccess(null);

    try {
      const result = await uploadDatasetFile(selectedFile, {
        datasetName: datasetName.trim() || undefined,
        sheetName: selectedSheet || undefined,
      });
      setSuccess(result);
      onImportComplete(result);
      setSelectedFile(null);
      setDatasetName("");
      setSheets([]);
      setSelectedSheet("");
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to upload and import file.",
      );
    } finally {
      setUploading(false);
    }
  };

  return (
    <section className="card" aria-labelledby="file-upload-heading">
      <h2 id="file-upload-heading">Upload CSV or Excel File</h2>
      <p className="subtitle-sm">
        Upload structured files (<code>.csv</code>, <code>.xlsx</code>,{" "}
        <code>.xls</code>). Contents are validated, parsed with Pandas, and stored
        in PostgreSQL.
      </p>

      <form className="form-stack" onSubmit={(e) => void handleSubmit(e)}>
        <div
          className={`dropzone ${isDragging ? "dropzone-active" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              fileInputRef.current?.click();
            }
          }}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,.xlsx,.xls"
            className="hidden-input"
            onChange={(e) => void handleFileSelected(e.target.files?.[0] ?? null)}
          />
          {selectedFile ? (
            <div className="dropzone-content">
              <strong>{selectedFile.name}</strong>
              <span className="meta">
                {formatBytes(selectedFile.size)} &middot; Click to change file
              </span>
            </div>
          ) : (
            <div className="dropzone-content">
              <strong>Drag &amp; drop a file here, or click to browse</strong>
              <span className="meta">Supported: CSV, XLSX, XLS</span>
            </div>
          )}
        </div>

        <div className="form-grid">
          <label className="field">
            <span>Dataset Name</span>
            <input
              type="text"
              value={datasetName}
              onChange={(e) => setDatasetName(e.target.value)}
              placeholder="e.g. Sales Q4 2026"
            />
          </label>

          {selectedFile && isExcelFile(selectedFile.name) && (
            <label className="field">
              <span>Excel Sheet</span>
              {loadingSheets ? (
                <div className="field-note">Reading sheets...</div>
              ) : (
                <select
                  value={selectedSheet}
                  onChange={(e) => setSelectedSheet(e.target.value)}
                  disabled={sheets.length === 0}
                >
                  {sheets.map((sheet) => (
                    <option key={sheet} value={sheet}>
                      {sheet}
                    </option>
                  ))}
                </select>
              )}
            </label>
          )}
        </div>

        {error && (
          <div className="alert alert-error" role="alert">
            <strong>Upload failed:</strong> {error}
          </div>
        )}

        {success && (
          <div className="alert alert-ok" role="status">
            <strong>Import completed!</strong> Stored{" "}
            <strong>{success.dataset.row_count.toLocaleString()}</strong> rows and{" "}
            <strong>{success.dataset.column_count}</strong> columns in table{" "}
            <code>
              {success.dataset.target_schema
                ? `${success.dataset.target_schema}.${success.dataset.target_table_name}`
                : success.dataset.target_table_name}
            </code>
            .
          </div>
        )}

        <div className="actions-row">
          <button
            type="submit"
            className="btn btn-primary"
            disabled={!selectedFile || uploading || loadingSheets}
          >
            {uploading ? "Importing..." : "Upload & Import"}
          </button>
        </div>
      </form>
    </section>
  );
}
