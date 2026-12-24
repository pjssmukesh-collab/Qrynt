import re

_PG_MAX_IDENT_LEN = 63
_NON_IDENT_RE = re.compile(r"[^a-z0-9_]+")
_MULTI_UNDERSCORE_RE = re.compile(r"_+")


def sanitize_identifier(raw: str, fallback: str = "col", max_length: int = _PG_MAX_IDENT_LEN) -> str:
    """Convert an arbitrary label into a safe lowercase SQL identifier."""
    cleaned = str(raw).strip().lower()
    cleaned = _NON_IDENT_RE.sub("_", cleaned)
    cleaned = _MULTI_UNDERSCORE_RE.sub("_", cleaned).strip("_")

    if not cleaned:
        cleaned = fallback

    if cleaned[0].isdigit():
        cleaned = f"c_{cleaned}"

    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip("_") or fallback

    return cleaned


def deduplicate_columns(columns: list[str]) -> list[str]:
    """Sanitize column names and ensure uniqueness within PostgreSQL's 63-char limit."""
    seen: dict[str, int] = {}
    result: list[str] = []

    for idx, raw_name in enumerate(columns, start=1):
        name_str = "" if raw_name is None else str(raw_name).strip()
        if not name_str or name_str.lower().startswith("unnamed:"):
            base = f"column_{idx}"
        else:
            base = sanitize_identifier(name_str, fallback=f"column_{idx}")

        count = seen.get(base, 0)
        if count == 0:
            candidate = base
            seen[base] = 1
        else:
            while True:
                count += 1
                suffix = f"_{count}"
                trimmed = base[: _PG_MAX_IDENT_LEN - len(suffix)].rstrip("_") or "col"
                candidate = f"{trimmed}{suffix}"
                if candidate not in seen:
                    seen[base] = count
                    seen[candidate] = 1
                    break

        seen[candidate] = seen.get(candidate, 1)
        result.append(candidate)

    return result


def make_target_table_name(dataset_name: str, unique_suffix: str) -> str:
    """Generate a unique, PostgreSQL-safe table name for an imported dataset."""
    suffix = re.sub(r"[^a-z0-9]+", "", unique_suffix.lower())[:8] or "data"
    prefix = "ds_"
    max_base_len = _PG_MAX_IDENT_LEN - len(prefix) - len(suffix) - 1
    base = sanitize_identifier(dataset_name, fallback="dataset", max_length=max_base_len)
    return f"{prefix}{base}_{suffix}"
