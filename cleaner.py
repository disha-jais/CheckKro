import numpy as np
import pandas as pd
from checks import MAYBE_PLACEHOLDERS, SURE_PLACEHOLDERS, is_text, placeholder_counts


def _mask(series, tokens):
    return series.map(lambda v: isinstance(v, str) and v.strip().lower() in tokens)


def _sure_mask(series):
    """Placeholders we are certain about: the always-safe words, plus the doubtful ones in a number or date column."""
    info = placeholder_counts(series)
    return _mask(series, SURE_PLACEHOLDERS | (MAYBE_PLACEHOLDERS if info["certain"] else set()))


def _trimmed(s):
    return s.map(lambda v: v.strip() if isinstance(v, str) else v)


def plan(df):
    """What each safe fix WOULD change. Nothing is modified here.
    A step with "default": False is only a suggestion and starts unticked."""
    steps = []
    text_cols = [c for c in df.columns if is_text(df[c])]

    for col in text_cols:                                   # 1. extra spaces
        s = df[col]
        strs = s[s.map(lambda v: isinstance(v, str))]
        padded = strs[strs != strs.str.strip()]
        if len(padded):
            ex = padded.iloc[0]
            steps.append({"id": f"trim::{col}", "action": "Trim extra spaces", "column": col,
                          "rows": int(len(padded)), "example": f"{ex!r} becomes {ex.strip()!r}"})

    for col in text_cols:                                   # 2. placeholders -> blanks
        s = df[col]
        info = placeholder_counts(s)
        sure = _sure_mask(s)
        if sure.sum():
            steps.append({"id": f"blank::{col}", "action": "Turn placeholders into blanks", "column": col,
                          "rows": int(sure.sum()), "example": f"{s[sure].iloc[0]!r} becomes a blank"})
        if info["maybe"] and not info["certain"]:
            steps.append({"id": f"maybe::{col}", "default": False, "column": col, "rows": info["maybe"],
                          "action": "Turn doubtful placeholders into blanks (unticked: they may be real answers)",
                          "example": f"{info['examples']}. Only tick this if they mean 'no data' in this column."})

    chosen = [s["id"] for s in steps if s.get("default", True)]
    tmp, _ = apply(df, chosen)                              # 3. duplicates, counted after the fixes above
    dups = int(tmp.duplicated().sum())
    if dups:
        steps.append({"id": "duplicates", "action": "Remove exact duplicate rows", "column": "(all columns)",
                      "rows": dups, "example": f"{dups:,} rows are exact copies of an earlier row. The first copy is kept."})
    return steps


def apply(df, chosen=None):
    """Apply only the chosen fixes (the recommended ones when chosen is None). Returns (cleaned_df, change_log)."""
    if chosen is None:
        chosen = [s["id"] for s in plan(df) if s.get("default", True)]
    ids = set(chosen)
    out = df.copy()
    log = []

    for col in out.columns:
        if is_text(out[col]) and f"trim::{col}" in ids:
            s = out[col]
            trimmed = _trimmed(s)
            changed = int(((s != trimmed) & s.notna()).sum())
            if changed:
                out[col] = trimmed
                log.append({"action": "trimmed spaces", "column": col, "rows_affected": changed})

    for col in out.columns:
        if is_text(out[col]) and f"blank::{col}" in ids:
            mask = _sure_mask(out[col])
            if mask.sum():
                out.loc[mask, col] = np.nan
                log.append({"action": "placeholder -> missing", "column": col, "rows_affected": int(mask.sum())})

    for col in out.columns:
        if is_text(out[col]) and f"maybe::{col}" in ids:
            mask = _mask(out[col], MAYBE_PLACEHOLDERS)
            if mask.sum():
                out.loc[mask, col] = np.nan
                log.append({"action": "possible placeholder -> missing", "column": col, "rows_affected": int(mask.sum())})

    if "duplicates" in ids:
        before = len(out)
        out = out.drop_duplicates().reset_index(drop=True)
        removed = before - len(out)
        if removed:
            log.append({"action": "removed duplicate rows", "column": "(all columns)", "rows_affected": removed})

    return out, pd.DataFrame(log, columns=["action", "column", "rows_affected"])


def clean(df):
    """The recommended fixes at once (used for the 'cleaned' version in the charts)."""
    return apply(df)


def duplicate_review(df, other_fixes=None):
    """The rows that 'remove exact duplicates' would delete, each next to the row it copies.
    Row numbers match the file when opened in Excel (row 1 is the header)."""
    tmp, _ = apply(df, [i for i in (other_fixes or []) if i != "duplicates"])
    dup_mask = tmp.duplicated()
    if not dup_mask.any():
        return pd.DataFrame()
    group = tmp.groupby(list(tmp.columns), dropna=False, sort=False).ngroup()
    position = pd.Series(np.arange(len(tmp)), index=tmp.index)
    first = position.groupby(group).transform("min")
    out = tmp[dup_mask].copy()
    out.insert(0, "copy_of_row", first[dup_mask].to_numpy() + 2)
    out.insert(0, "row_to_remove", position[dup_mask].to_numpy() + 2)
    return out.reset_index(drop=True)
