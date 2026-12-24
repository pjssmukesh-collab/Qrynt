from dataclasses import dataclass
import warnings

import pandas as pd

from app.schemas.etl import (
    ColumnQualityProfile,
    ColumnTypeConversion,
    DataQualitySummary,
    EtlTransformConfig,
    InferredDataType,
)
from app.services.exceptions import IngestionValidationError
from app.services.identifiers import deduplicate_columns
from app.services.table_storage import _to_json_safe_value

_BOOL_TRUE = {"true", "1", "yes", "y", "t"}
_BOOL_FALSE = {"false", "0", "no", "n", "f"}


@dataclass
class TransformOutcome:
    """Result of applying ETL cleaning and transformations to a DataFrame."""

    transformed_df: pd.DataFrame
    quality_before: DataQualitySummary
    quality_after: DataQualitySummary
    operations_applied: list[str]


def _is_string_series(series: pd.Series) -> bool:
    return pd.api.types.is_string_dtype(series.dtype) or pd.api.types.is_object_dtype(
        series.dtype
    )


def _parse_boolean_series(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Parse boolean-like values into nullable BooleanDtype; return (parsed, invalid_mask)."""
    non_null = series.notna()
    lowered = series.astype("string").str.strip().str.lower()

    is_true = lowered.isin(_BOOL_TRUE)
    is_false = lowered.isin(_BOOL_FALSE)
    valid = is_true | is_false
    invalid_mask = non_null & ~valid

    result = pd.Series(pd.NA, index=series.index, dtype="boolean")
    result[is_true] = True
    result[is_false] = False
    return result, invalid_mask


def _parse_numeric_series(
    series: pd.Series, target_type: InferredDataType
) -> tuple[pd.Series, pd.Series]:
    """Parse integer/float values; return (parsed, invalid_mask)."""
    non_null = series.notna()
    cleaned = (
        series.astype("string").str.strip().str.replace(",", "", regex=False)
        if _is_string_series(series)
        else series
    )
    numeric = pd.to_numeric(cleaned, errors="coerce")
    invalid_mask = non_null & numeric.isna()

    if target_type == "integer":
        # Check fractional non-null values as invalid integers
        fractional_mask = numeric.notna() & (numeric % 1 != 0)
        invalid_mask = invalid_mask | fractional_mask
        numeric = numeric.mask(fractional_mask)
        return numeric.astype("Int64"), invalid_mask

    return numeric.astype("float64"), invalid_mask


def _parse_datetime_series(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Parse datetime values; return (parsed, invalid_mask)."""
    non_null = series.notna()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        parsed = pd.to_datetime(series, errors="coerce", utc=True)
    invalid_mask = non_null & parsed.isna()
    return parsed, invalid_mask


def _infer_column_type(series: pd.Series) -> tuple[InferredDataType, int]:
    """Infer likely semantic data type and count non-null values that fail conversion."""
    dtype = series.dtype
    if pd.api.types.is_bool_dtype(dtype):
        return "boolean", 0
    if pd.api.types.is_integer_dtype(dtype):
        return "integer", 0
    if pd.api.types.is_float_dtype(dtype):
        return "float", 0
    if pd.api.types.is_datetime64_any_dtype(dtype):
        return "datetime", 0

    non_null = series.dropna()
    total_non_null = len(non_null)
    if total_non_null == 0:
        return "text", 0

    # Check boolean-like strings (>= 70% match)
    _, bool_invalid = _parse_boolean_series(non_null)
    bool_valid_count = total_non_null - int(bool_invalid.sum())
    if bool_valid_count / total_non_null >= 0.7:
        return "boolean", int(bool_invalid.sum())

    # Check numeric-like strings (>= 70% match)
    _, float_invalid = _parse_numeric_series(non_null, "float")
    num_valid_count = total_non_null - int(float_invalid.sum())
    if num_valid_count / total_non_null >= 0.7:
        _, int_invalid = _parse_numeric_series(non_null, "integer")
        if int(int_invalid.sum()) == int(float_invalid.sum()):
            return "integer", int(int_invalid.sum())
        return "float", int(float_invalid.sum())

    # Check datetime-like strings (>= 70% match)
    _, dt_invalid = _parse_datetime_series(non_null)
    dt_valid_count = total_non_null - int(dt_invalid.sum())
    if dt_valid_count / total_non_null >= 0.7:
        return "datetime", int(dt_invalid.sum())

    return "text", 0


def profile_dataframe(df: pd.DataFrame) -> DataQualitySummary:
    """Compute dataset-level and column-level data quality diagnostics."""
    row_count = int(len(df))
    column_count = int(df.shape[1])
    total_cells = row_count * column_count
    total_missing = int(df.isna().sum().sum())
    missing_pct = round((total_missing / total_cells) * 100, 2) if total_cells else 0.0
    duplicate_rows = int(df.duplicated().sum()) if row_count > 0 else 0

    column_profiles: list[ColumnQualityProfile] = []
    total_type_mismatches = 0

    for col_name in df.columns:
        series = df[col_name]
        missing_count = int(series.isna().sum())
        col_missing_pct = round((missing_count / row_count) * 100, 2) if row_count else 0.0
        unique_count = int(series.nunique(dropna=True))
        inferred_type, mismatch_count = _infer_column_type(series)
        total_type_mismatches += mismatch_count

        whitespace_issues = 0
        if _is_string_series(series):
            str_vals = series.dropna().astype(str)
            whitespace_issues = int((str_vals != str_vals.str.strip()).sum())

        issues: list[str] = []
        if missing_count > 0:
            issues.append(f"{missing_count} missing value(s)")
        if mismatch_count > 0:
            issues.append(
                f"{mismatch_count} invalid value(s) for inferred '{inferred_type}' type"
            )
        if whitespace_issues > 0:
            issues.append(f"{whitespace_issues} value(s) with leading/trailing whitespace")

        samples = [_to_json_safe_value(v) for v in series.dropna().head(3).tolist()]

        column_profiles.append(
            ColumnQualityProfile(
                name=str(col_name),
                dtype=str(series.dtype),
                missing_count=missing_count,
                missing_percentage=col_missing_pct,
                unique_count=unique_count,
                inferred_type=inferred_type,
                type_mismatch_count=mismatch_count,
                whitespace_issues=whitespace_issues,
                sample_values=samples,
                issues=issues,
            )
        )

    if total_cells == 0:
        quality_score = 100.0
    else:
        bad_cells = total_missing + total_type_mismatches + (duplicate_rows * column_count)
        quality_score = round(max(0.0, 100.0 - (bad_cells / total_cells) * 100.0), 2)

    return DataQualitySummary(
        row_count=row_count,
        column_count=column_count,
        total_missing_cells=total_missing,
        missing_percentage=missing_pct,
        duplicate_row_count=duplicate_rows,
        total_type_mismatches=total_type_mismatches,
        quality_score=quality_score,
        columns=column_profiles,
    )


def _validate_selected_columns(df: pd.DataFrame, cols: list[str] | None, label: str) -> list[str]:
    if cols is None:
        return list(df.columns)
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise IngestionValidationError(
            f"Unknown column(s) in {label}: {', '.join(missing)}."
        )
    return cols


def _apply_type_conversions(
    df: pd.DataFrame,
    conversions: list[ColumnTypeConversion],
    operations: list[str],
) -> pd.DataFrame:
    for rule in conversions:
        if rule.column not in df.columns:
            raise IngestionValidationError(
                f"Unknown column '{rule.column}' in type_conversions."
            )

        series = df[rule.column]
        if rule.target_type == "boolean":
            converted, invalid_mask = _parse_boolean_series(series)
        elif rule.target_type in ("integer", "float"):
            converted, invalid_mask = _parse_numeric_series(series, rule.target_type)
        elif rule.target_type == "datetime":
            converted, invalid_mask = _parse_datetime_series(series)
        else:
            converted = series.astype("string")
            invalid_mask = pd.Series(False, index=series.index)

        invalid_count = int(invalid_mask.sum())

        if invalid_count > 0 and rule.invalid_strategy == "fail_on_invalid":
            raise IngestionValidationError(
                f"Column '{rule.column}' has {invalid_count} value(s) that cannot be converted to '{rule.target_type}'."
            )

        df[rule.column] = converted

        if invalid_count > 0 and rule.invalid_strategy == "drop_invalid_rows":
            df = df.loc[~invalid_mask].copy()
            operations.append(
                f"Cast '{rule.column}' to {rule.target_type} and dropped {invalid_count} invalid row(s)"
            )
        elif invalid_count > 0:
            operations.append(
                f"Cast '{rule.column}' to {rule.target_type} ({invalid_count} invalid value(s) coerced to null)"
            )
        else:
            operations.append(f"Cast '{rule.column}' to {rule.target_type}")

    return df


def _apply_missing_value_strategy(
    df: pd.DataFrame, config: EtlTransformConfig, operations: list[str]
) -> pd.DataFrame:
    mv = config.missing_values
    if mv.strategy == "none":
        return df

    target_cols = _validate_selected_columns(df, mv.columns, "missing_values.columns")

    if mv.strategy == "drop_rows":
        before = len(df)
        df = df.dropna(subset=target_cols).copy()
        dropped = before - len(df)
        operations.append(f"Dropped {dropped} row(s) with missing values")
        return df

    if mv.strategy == "fill_constant":
        filled_cols: list[str] = []
        for col in target_cols:
            if df[col].isna().any():
                try:
                    df[col] = df[col].fillna(mv.fill_value)
                except (TypeError, ValueError):
                    df[col] = df[col].astype("string").fillna(str(mv.fill_value))
                filled_cols.append(col)
        operations.append(
            f"Filled missing values with '{mv.fill_value}' in {len(filled_cols)} column(s)"
        )
        return df

    if mv.strategy in ("fill_mean", "fill_median"):
        stat_label = "mean" if mv.strategy == "fill_mean" else "median"
        updated = 0
        for col in target_cols:
            if pd.api.types.is_numeric_dtype(df[col].dtype) and df[col].isna().any():
                fill_val = (
                    df[col].mean() if mv.strategy == "fill_mean" else df[col].median()
                )
                if pd.notna(fill_val):
                    if pd.api.types.is_integer_dtype(df[col].dtype):
                        fill_val = int(round(float(fill_val)))
                    df[col] = df[col].fillna(fill_val)
                    updated += 1
        operations.append(
            f"Filled missing numeric values using {stat_label} in {updated} column(s)"
        )
        return df

    if mv.strategy == "fill_mode":
        updated = 0
        for col in target_cols:
            if df[col].isna().any():
                modes = df[col].mode(dropna=True)
                if not modes.empty:
                    df[col] = df[col].fillna(modes.iloc[0])
                    updated += 1
        operations.append(
            f"Filled missing values using mode in {updated} column(s)"
        )
        return df

    return df


def apply_transformations(
    source_df: pd.DataFrame,
    config: EtlTransformConfig,
) -> TransformOutcome:
    """Apply configured cleaning, validation, and transformations on a copy of source_df."""
    quality_before = profile_dataframe(source_df)
    df = source_df.copy()
    operations: list[str] = []

    # 1. Trim whitespace and normalize blank strings to NA
    if config.trim_whitespace:
        trimmed_cols = 0
        for col in df.columns:
            if _is_string_series(df[col]):
                df[col] = df[col].astype("string").str.strip()
                df[col] = df[col].replace({"": pd.NA})
                trimmed_cols += 1
        if trimmed_cols > 0:
            operations.append(
                f"Trimmed whitespace and normalized empty strings across {trimmed_cols} text column(s)"
            )

    # 2. Type conversions & invalid data handling
    if config.type_conversions:
        df = _apply_type_conversions(df, config.type_conversions, operations)

    # 3. Missing values
    df = _apply_missing_value_strategy(df, config, operations)

    # 4. Duplicate removal
    if config.duplicates.remove_duplicates:
        subset = (
            _validate_selected_columns(
                df, config.duplicates.subset_columns, "duplicates.subset_columns"
            )
            if config.duplicates.subset_columns
            else None
        )
        before = len(df)
        df = df.drop_duplicates(subset=subset, keep=config.duplicates.keep).copy()
        removed = before - len(df)
        operations.append(
            f"Removed {removed} duplicate row(s) (keep='{config.duplicates.keep}')"
        )

    # 5. Column renames & standardization
    if config.column_renames:
        unknown = [c for c in config.column_renames if c not in df.columns]
        if unknown:
            raise IngestionValidationError(
                f"Unknown column(s) in column_renames: {', '.join(unknown)}."
            )
        df = df.rename(columns=config.column_renames)
        operations.append(f"Renamed {len(config.column_renames)} column(s)")

    if config.standardize_column_names:
        old_cols = [str(c) for c in df.columns]
        new_cols = deduplicate_columns(old_cols)
        if new_cols != old_cols:
            df.columns = new_cols
            operations.append("Standardized column names to lowercase snake_case")

    if df.empty:
        raise IngestionValidationError(
            "Transformation resulted in 0 rows. Relax filtering or drop rules before saving."
        )

    if not operations:
        operations.append("No transformations selected; validated dataset as-is")

    quality_after = profile_dataframe(df)
    return TransformOutcome(
        transformed_df=df,
        quality_before=quality_before,
        quality_after=quality_after,
        operations_applied=operations,
    )
