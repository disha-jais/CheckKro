"""Finds the rows behind each finding, so the app can say exactly how many rows have a problem.

The checks report how many rows each problem touches. This file recomputes WHICH rows, using the same
rules, and checks itself: if the rows it finds do not add up to the count a check reported, the total
is marked as incomplete and the app shows it as "at least"."""
import re
from types import SimpleNamespace

import numpy as np
import pandas as pd

import checks

# findings that point at specific rows (a rate, a column-level note or a note about expected values does not)
ROW_LEVEL = {"missing_values", "disguised_missing", "possible_placeholders", "exact_duplicates", "duplicate_ids",
             "extra_whitespace", "inconsistent_case", "mixed_types", "impossible_values", "extreme_outliers",
             "future_dates", "date_order", "possible_negative_values"}


def _blank(df):
    return pd.Series(False, index=df.index)


def finding_rows(df, f):
    """A True/False Series (True = the row is part of this finding), or None if the finding is not about rows."""
    c, col = f.check, f.column
    if c not in ROW_LEVEL:
        return None
    s = df[col] if col in df.columns else None

    if c == "missing_values":
        return s.isna()

    if c in ("disguised_missing", "possible_placeholders"):
        info = checks.placeholder_counts(s)
        if c == "disguised_missing":
            tokens = checks.SURE_PLACEHOLDERS | (checks.MAYBE_PLACEHOLDERS if info["certain"] else set())
        else:
            tokens = checks.MAYBE_PLACEHOLDERS
        return s.map(lambda v: isinstance(v, str) and v.strip().lower() in tokens)

    if c == "exact_duplicates":
        return df.duplicated()

    if c == "duplicate_ids":
        keep = ~df.duplicated().to_numpy()                    # the check looks at rows that are not exact copies
        ids = s.to_numpy()[keep]
        repeated = pd.Series(ids).dropna().duplicated().to_numpy()            # blank IDs are not repeats
        positions = np.flatnonzero(keep)[pd.Series(ids).notna().to_numpy()][repeated]
        mask = np.zeros(len(df), dtype=bool)
        mask[positions] = True
        return pd.Series(mask, index=df.index)

    if c == "extra_whitespace":
        text = s.astype(str)
        return s.notna() & (text != text.str.strip())

    if c == "inconsistent_case":
        stripped = s.dropna().astype(str).str.strip()
        counts = stripped.value_counts()
        table = pd.DataFrame({"raw": counts.index, "n": counts.values})
        table["key"] = table["raw"].str.lower()
        minority = []
        for _, group in table.groupby("key"):
            if len(group) > 1:
                minority += list(group["raw"].iloc[1:])             # every spelling except the most common one
        return s.notna() & s.astype(str).str.strip().isin(minority)

    if c == "mixed_types":
        stripped = s.dropna().astype(str).str.strip()
        present = stripped[~stripped.str.lower().isin(checks.ALL_PLACEHOLDER_TOKENS)]
        num = pd.to_numeric(present.str.replace(",", "", regex=False), errors="coerce")
        mask = _blank(df)
        mask.loc[present.index[num.isna()]] = True
        return mask

    if c == "impossible_values":
        return (s > 120) if "above 120" in f.detail else (s < 0)

    if c == "possible_negative_values":
        return s < 0

    if c == "extreme_outliers":
        found = checks.unusual_values(s)
        return found["mask"] if found else None

    if c == "future_dates":
        return checks.date_columns(df)[col] > pd.Timestamp.now()

    if c == "date_order":
        earlier = re.search(r"earlier than '(.+)'\.$", f.detail)
        dates = checks.date_columns(df)
        if not earlier or earlier.group(1) not in dates or col not in dates:
            return None
        first, second = dates[earlier.group(1)], dates[col]
        return first.notna() & second.notna() & (first > second)

    return None


def affected_rows(df, findings):
    """(number of rows with at least one problem, whether the number is exact).
    Exact means every row-level finding was traced and added up to the count its check reported."""
    df = df.reset_index(drop=True)
    union = np.zeros(len(df), dtype=bool)
    exact = True
    for f in findings:
        if f.check not in ROW_LEVEL:
            continue
        try:
            mask = finding_rows(df, f)
            if mask is None or int(mask.sum()) != f.count:
                exact = False
            if mask is not None:
                union |= mask.fillna(False).to_numpy(dtype=bool)
        except Exception:
            exact = False
    return int(union.sum()), exact
