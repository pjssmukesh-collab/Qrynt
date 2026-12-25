from io import BytesIO
from pathlib import Path
from typing import Literal

import pandas as pd
from pandas.errors import EmptyDataError, ParserError

from app.services.exceptions import FileTooLargeError, IngestionValidationError

FileKind = Literal["csv", "excel"]

ALLOWED_CSV_EXTENSIONS = {".csv"}
ALLOWED_EXCEL_EXTENSIONS = {".xlsx", ".xls"}
ALLOWED_EXTENSIONS = ALLOWED_CSV_EXTENSIONS | ALLOWED_EXCEL_EXTENSIONS


def detect_file_type(filename: str) -> FileKind:
    """Validate file extension and return normalized file kind."""
    if not filename or not filename.strip():
        raise IngestionValidationError("Filename is missing.")

    ext = Path(filename).suffix.lower()
    if ext in ALLOWED_CSV_EXTENSIONS:
        return "csv"
    if ext in ALLOWED_EXCEL_EXTENSIONS:
        return "excel"

    allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
    raise IngestionValidationError(
        f"Unsupported file format '{ext or 'none'}'. Supported formats: {allowed}."
    )


def validate_file_upload(filename: str, content: bytes, max_size_bytes: int) -> FileKind:
    """Validate uploaded filename, extension, non-empty content, and size limit."""
    file_kind = detect_file_type(filename)

    if not content:
        raise IngestionValidationError("Uploaded file is empty.")

    if len(content) > max_size_bytes:
        max_mb = max_size_bytes / (1024 * 1024)
        raise FileTooLargeError(
            f"File exceeds the maximum allowed size of {max_mb:.0f} MB."
        )

    return file_kind


def _excel_engine_for_filename(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    return "xlrd" if ext == ".xls" else "openpyxl"


def read_excel_sheet_names(content: bytes, filename: str) -> list[str]:
    """Return available sheet names from an Excel workbook."""
    if detect_file_type(filename) != "excel":
        raise IngestionValidationError("Only Excel files (.xlsx, .xls) support sheet inspection.")

    if not content:
        raise IngestionValidationError("Uploaded file is empty.")

    engine = _excel_engine_for_filename(filename)
    try:
        with pd.ExcelFile(BytesIO(content), engine=engine) as workbook:
            sheets = list(workbook.sheet_names)
    except Exception as exc:
        raise IngestionValidationError(
            f"Unable to read Excel workbook '{filename}'. The file may be corrupted or password-protected."
        ) from exc

    if not sheets:
        raise IngestionValidationError("Excel workbook contains no readable sheets.")

    return sheets


def _detect_csv_header_row(text: str) -> int | None:
    """Detect the 0-based header row index when a CSV has a metadata preamble (e.g. NASA POWER)."""
    lines = text.splitlines()
    for idx, line in enumerate(lines[:100]):
        if line.strip().upper() == "-END HEADER-":
            for next_idx in range(idx + 1, min(idx + 10, len(lines))):
                if lines[next_idx].strip():
                    return next_idx

    # Fallback: find the first line where >=3 comma-separated fields repeat consistently
    for idx in range(min(50, len(lines) - 1)):
        cols_here = len(lines[idx].split(","))
        cols_next = len(lines[idx + 1].split(","))
        if cols_here >= 2 and cols_here == cols_next:
            return idx if idx > 0 else None
    return None


def _parse_csv(content: bytes, filename: str) -> pd.DataFrame:
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return pd.read_csv(BytesIO(content), encoding=encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except EmptyDataError as exc:
            raise IngestionValidationError(
                f"CSV file '{filename}' contains no readable data or headers."
            ) from exc
        except ParserError as exc:
            # Retry with preamble-header detection or delimiter sniffing
            try:
                decoded = content.decode(encoding)
                skip_rows = _detect_csv_header_row(decoded)
                if skip_rows is not None:
                    return pd.read_csv(
                        BytesIO(content), encoding=encoding, skiprows=skip_rows
                    )
                return pd.read_csv(
                    BytesIO(content), encoding=encoding, sep=None, engine="python"
                )
            except Exception:
                raise IngestionValidationError(
                    f"CSV file '{filename}' could not be parsed due to malformed formatting: {exc}"
                ) from exc
        except Exception as exc:
            raise IngestionValidationError(
                f"Failed to read CSV file '{filename}': {exc}"
            ) from exc

    raise IngestionValidationError(
        f"Unable to decode CSV file '{filename}' with supported encodings (UTF-8, Latin-1)."
    ) from last_error


def _parse_excel(
    content: bytes, filename: str, sheet_name: str | None = None
) -> tuple[pd.DataFrame, str]:
    engine = _excel_engine_for_filename(filename)
    try:
        with pd.ExcelFile(BytesIO(content), engine=engine) as workbook:
            available_sheets = list(workbook.sheet_names)
            if not available_sheets:
                raise IngestionValidationError("Excel workbook contains no sheets.")

            selected_sheet = sheet_name or available_sheets[0]
            if selected_sheet not in available_sheets:
                raise IngestionValidationError(
                    f"Sheet '{selected_sheet}' was not found. Available sheets: {', '.join(available_sheets)}."
                )

            df = pd.read_excel(workbook, sheet_name=selected_sheet)
            return df, selected_sheet
    except IngestionValidationError:
        raise
    except Exception as exc:
        raise IngestionValidationError(
            f"Failed to parse Excel file '{filename}'. Ensure it is a valid .xlsx or .xls workbook."
        ) from exc


def parse_dataframe_from_bytes(
    content: bytes,
    filename: str,
    file_kind: FileKind,
    sheet_name: str | None = None,
) -> tuple[pd.DataFrame, str | None]:
    """Parse CSV or Excel bytes into a validated non-empty DataFrame."""
    resolved_sheet: str | None = None

    if file_kind == "csv":
        df = _parse_csv(content, filename)
    else:
        df, resolved_sheet = _parse_excel(content, filename, sheet_name=sheet_name)

    if df.shape[1] == 0:
        raise IngestionValidationError(
            f"File '{filename}' contains no columns."
        )

    # Drop completely empty rows that often trail CSV/Excel exports
    df = df.dropna(how="all")

    if df.empty:
        raise IngestionValidationError(
            f"File '{filename}' contains headers but no data rows to import."
        )

    return df, resolved_sheet
