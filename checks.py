from dataclasses import dataclass
import pandas as pd

# Text that means "no value" in ANY column. (Pandas already turns most of these into real blanks when it reads a file.)
SURE_PLACEHOLDERS = {"", "na", "n/a", "nan", "null", "#n/a", "<na>",
                     "#name?", "#ref!", "#div/0!", "#value!", "#num!", "#null!"}
# Text that MAY mean "no value", but can also be a real answer (for example "unknown" in a gender column).
MAYBE_PLACEHOLDERS = {"none", "-", "--", "?", "unknown", "missing", "not available", "undefined", "tbd", "n.a."}
MISSING_TOKENS = SURE_PLACEHOLDERS                      # kept for older code
ALL_PLACEHOLDER_TOKENS = SURE_PLACEHOLDERS | MAYBE_PLACEHOLDERS


@dataclass
class Finding:
    check: str        # which check found it
    column: str       # which column
    severity: str     # low / medium / high
    count: int        # how many rows affected
    pct: float        # percent of all rows
    detail: str       # what exactly was found
    why: str          # why it matters
    suggestion: str   # what to do


def is_text(s):
    return pd.api.types.is_object_dtype(s) or pd.api.types.is_string_dtype(s)


def severity_from_pct(pct, high=20, medium=5):
    if pct >= high:
        return "high"
    if pct >= medium:
        return "medium"
    return "low"


def explained_by(df, col):
    """If the blanks in `col` follow a clean pattern in a small category column,
    return (that column, the values where `col` is blank). Otherwise None."""
    miss = df[col].isna()
    for other in df.columns:
        s = df[other]
        if other == col or not is_text(s) or not (2 <= s.nunique() <= 10):
            continue
        rate = miss.groupby(s).mean()
        if ((rate >= 0.95) | (rate <= 0.05)).all() and (rate >= 0.95).any() and (rate <= 0.05).any():
            return other, [str(v) for v in rate.index[rate >= 0.95]]
    return None


def placeholder_counts(s):
    """How many values of a text column look like placeholders, and whether the doubtful ones are certain.
    In a column of numbers or dates, text such as '-' or '?' cannot be a real value, so it counts as missing.
    In a text column, 'unknown' or '-' may be a real answer, so it is only a possibility."""
    vals = s.dropna().astype(str).str.strip().str.lower()
    sure = int(vals.isin(SURE_PLACEHOLDERS).sum())
    maybe_mask = vals.isin(MAYBE_PLACEHOLDERS)
    maybe = int(maybe_mask.sum())
    certain = False
    if maybe:
        others = vals[~vals.isin(ALL_PLACEHOLDER_TOKENS)]
        if len(others):
            numbers = pd.to_numeric(others.str.replace(",", "", regex=False), errors="coerce").notna().mean()
            dates = others.head(200).str.match(r"^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}").mean()
            certain = bool(numbers >= 0.8 or dates >= 0.8)
    top = vals[maybe_mask].value_counts().head(3)
    return {"sure": sure, "maybe": maybe, "certain": certain,
            "examples": ", ".join(f"'{t}' ({c:,})" for t, c in top.items())}


def check_missing(df):
    findings = []
    n = len(df)
    for col in df.columns:
        s = df[col]

        # 1. Real missing values (NaN)
        count = int(s.isna().sum())
        if count > 0:
            pct = round(count / n * 100, 2)
            why = explained_by(df, col) if pct >= 5 else None
            if why:
                other, vals = why
                findings.append(Finding(
                    check="structural_missing",
                    column=col,
                    severity="low",
                    count=count,
                    pct=pct,
                    detail=f"{pct}% of '{col}' is blank, but the pattern is explained by '{other}' (blank when it is: {', '.join(vals[:3])}). Probably by design, not an error.",
                    why="Blanks that follow a clear rule are usually expected, but they still limit what you can analyze.",
                    suggestion=f"Confirm the rule with the data owner, and analyze '{col}' only where it applies.",
                ))
            else:
                findings.append(Finding(
                    check="missing_values",
                    column=col,
                    severity=severity_from_pct(pct),
                    count=count,
                    pct=pct,
                    detail=f"{count} empty values ({pct}%) in '{col}'.",
                    why="Averages, counts and models can be skewed if missing rows are ignored.",
                    suggestion="Decide per column: fill (median/mode), drop rows, or leave and report it.",
                ))

        # 2. Text that stands in for a missing value
        if is_text(s):
            info = placeholder_counts(s)
            definite = info["sure"] + (info["maybe"] if info["certain"] else 0)
            if definite > 0:
                pct = round(definite / n * 100, 2)
                findings.append(Finding(
                    check="disguised_missing",
                    column=col,
                    severity=severity_from_pct(pct),
                    count=definite,
                    pct=pct,
                    detail=f"{definite} values ({pct}%) in '{col}' look like placeholders for missing data (e.g. 'N/A' or '#NAME?').",
                    why="Normal missing-value checks miss these, so they get counted as real categories.",
                    suggestion="Convert these to real missing values before analysis.",
                ))
            if info["maybe"] > 0 and not info["certain"]:
                pct = round(info["maybe"] / n * 100, 2)
                findings.append(Finding(
                    check="possible_placeholders",
                    column=col,
                    severity="low",
                    count=info["maybe"],
                    pct=pct,
                    detail=f"{info['maybe']} values ({pct}%) in '{col}' are {info['examples']}. These may mean 'no data', or they may be real answers.",
                    why="If they mean 'no data', they are hidden gaps that normal missing-value counts skip. "
                        "If they are real answers, treating them as missing would throw real information away.",
                    suggestion="Check what they mean for this column. CheckKro leaves them as they are unless you choose to turn them into blanks.",
                ))
    return findings


import re

# ID columns named after these things are expected to repeat (one customer, many orders)
FOREIGN_KEY_WORDS = {"customer", "user", "driver", "client", "account", "member", "product",
                     "store", "vendor", "supplier", "session", "device", "employee", "patient", "student"}


# Words that name the thing an ID points to. A column like customer_id is expected to repeat.
FOREIGN_WORDS = set(FOREIGN_KEY_WORDS) | {"item", "sku", "category", "city", "region", "location", "campaign",
                                          "merchant", "seller", "branch", "department", "team", "manager",
                                          "course", "school"}
ENTITY_WORDS = FOREIGN_WORDS | {"order", "booking", "ride", "trip", "transaction", "txn", "invoice", "ticket",
                                "record", "row", "payment", "shipment"}


def id_words(col):
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(col))      # orderId -> order Id
    return {w for w in re.split(r"[^a-z0-9]+", spaced.lower()) if w}


def is_id_column(col):
    words = id_words(col)
    if words & {"id", "uuid", "guid", "identifier"}:
        return True
    return any(w.endswith("id") and w[:-2] in ENTITY_WORDS for w in words)


def is_foreign_key(col):
    return any(w in FOREIGN_WORDS or (w.endswith("id") and w[:-2] in FOREIGN_WORDS) for w in id_words(col))


def check_duplicates(df):
    findings = []
    n = len(df)

    # 1. Exact duplicate rows (every column identical)
    count = int(df.duplicated().sum())
    if count > 0:
        pct = round(count / n * 100, 2)
        findings.append(Finding(
            check="exact_duplicates",
            column="(all columns)",
            severity=severity_from_pct(pct, high=5, medium=1),
            count=count,
            pct=pct,
            detail=f"{count} rows ({pct}%) are exact copies of another row.",
            why="Duplicates inflate counts, revenue and averages.",
            suggestion="Remove exact duplicate rows, keeping the first copy.",
        ))

    # 2. Repeated IDs (same ID, but the rest of the row is different)
    unique_rows = df[~df.duplicated()]
    for col in df.columns:
        if not is_id_column(col) or is_foreign_key(col):
            continue
        ids = unique_rows[col].dropna()          # blank IDs are a missing-value problem, not a repeat
        if ids.empty:
            continue
        counts = ids.value_counts()
        shared = counts[counts > 1]
        if shared.empty:
            continue
        extra = int((counts - 1).sum())          # rows beyond the first one for each ID
        involved = int(shared.sum())             # every row that shares an ID with another row
        pct = round(extra / n * 100, 2)
        worst, worst_n = shared.index[0], int(shared.iloc[0])
        many = len(shared)
        spread = (f"{many:,} ID{'s' if many != 1 else ''} appear{'s' if many == 1 else ''} more than once, "
                  f"covering {involved:,} rows. The most repeated is '{worst}' ({worst_n:,} rows).")
        if ids.nunique() / len(ids) >= 0.9:      # meant to be unique: any repeat is a real conflict
            findings.append(Finding(
                check="duplicate_ids",
                column=col,
                severity=severity_from_pct(pct, high=5, medium=1),
                count=extra,
                pct=pct,
                detail=f"{extra:,} rows ({pct}%) reuse an ID in '{col}' that already exists, with different data. {spread}",
                why="An ID should identify one record. Repeats mean conflicting or mis-keyed data.",
                suggestion="Investigate which version is correct before removing anything.",
            ))
        else:                                    # many records share IDs: could be by design, so ask
            findings.append(Finding(
                check="duplicate_ids",
                column=col,
                severity="medium",
                count=extra,
                pct=pct,
                detail=f"'{col}' is shared by many rows. {spread}",
                why="If each row is a separate record, a shared ID means rows are mixed up or copied. "
                    "If several rows belong to one ID (for example the items of one order), this is expected, "
                    "but counting rows would then overstate the number of records.",
                suggestion="Check whether one ID is meant to cover several rows. If not, find the records "
                           "that share it and decide which to keep. If so, count distinct IDs, not rows.",
            ))
    return findings


def check_formatting(df):
    findings = []
    n = len(df)
    for col in df.columns:
        s = df[col]
        if not is_text(s):
            continue
        values = s.dropna().astype(str)
        if len(values) == 0:
            continue

        # 1. Extra spaces at the start or end
        stripped = values.str.strip()
        spaces = int((values != stripped).sum())
        if spaces > 0:
            pct = round(spaces / n * 100, 2)
            findings.append(Finding(
                check="extra_whitespace",
                column=col,
                severity=severity_from_pct(pct, high=20, medium=5),
                count=spaces,
                pct=pct,
                detail=f"{spaces} values ({pct}%) in '{col}' have spaces at the start or end.",
                why="'Delhi' and 'Delhi ' look the same but group as different categories.",
                suggestion="Trim the spaces.",
            ))

        # 2. Inconsistent casing (same word, different capitalisation)
        if stripped.nunique() / len(stripped) < 0.5:
            counts = stripped.value_counts()
            table = pd.DataFrame({"raw": counts.index, "n": counts.values})
            table["key"] = table["raw"].str.lower()
            mixed = table.groupby("key").filter(lambda g: len(g) > 1)
            if len(mixed) > 0:
                minority = int(mixed.groupby("key")["n"].apply(lambda x: x.sum() - x.max()).sum())
                pct = round(minority / n * 100, 2)
                examples = ", ".join(f"'{v}'" for v in list(mixed["raw"])[:4])
                findings.append(Finding(
                    check="inconsistent_case",
                    column=col,
                    severity=severity_from_pct(pct, high=20, medium=5),
                    count=minority,
                    pct=pct,
                    detail=f"'{col}' has the same value written in different cases ({examples}). About {minority} rows ({pct}%) use the less common spelling.",
                    why="Group-bys and filters treat each spelling as a separate category, splitting your totals.",
                    suggestion="Standardise to one spelling (e.g. the most common one).",
                ))

        # 3. Numbers stored as text
        present = stripped[~stripped.str.lower().isin(ALL_PLACEHOLDER_TOKENS)]
        if len(present) > 0:
            num = pd.to_numeric(present.str.replace(",", "", regex=False), errors="coerce")
            ratio = num.notna().mean()
            if ratio == 1:
                findings.append(Finding(
                    check="numeric_as_text",
                    column=col,
                    severity="low",
                    count=len(present),
                    pct=round(len(present) / n * 100, 2),
                    detail=f"'{col}' holds only numbers but is stored as text.",
                    why="Sorting and maths on text columns give wrong results.",
                    suggestion="Convert the column to a numeric type.",
                ))
            elif ratio >= 0.8:
                bad = int(num.isna().sum())
                pct = round(bad / n * 100, 2)
                findings.append(Finding(
                    check="mixed_types",
                    column=col,
                    severity=severity_from_pct(pct, high=5, medium=1),
                    count=bad,
                    pct=pct,
                    detail=f"'{col}' is mostly numbers, but {bad} values ({pct}%) are text.",
                    why="A few text values stop the whole column from being used as a number.",
                    suggestion="Find the text values and correct or remove them.",
                ))
    return findings


# Column-name words for values that can NEVER be negative
NEVER_NEGATIVE_WORDS = {"age", "count", "distance", "duration", "salary", "height", "weight"}
# Column-name words for amounts that CAN be negative for good reasons (refunds, returns, credits)
MAYBE_NEGATIVE_WORDS = {"amount", "price", "total", "fee", "cost", "quantity", "qty", "revenue", "sales",
                        "value", "charge", "payment"}
# Column-name words that already say negatives are normal, so they are never flagged
NEGATIVE_OK_WORDS = {"refund", "return", "credit", "profit", "loss", "balance", "change", "difference", "diff",
                     "delta", "net", "adjustment", "discount", "growth", "margin", "variance", "temperature",
                     "latitude", "longitude"}
# Words in another column that explain a negative amount
REFUND_WORDS = ("refund", "return", "credit", "chargeback", "reversal", "cancel", "void", "adjust")
NON_NEGATIVE_WORDS = NEVER_NEGATIVE_WORDS | MAYBE_NEGATIVE_WORDS      # kept for older code


def refund_context(df, col, neg_mask):
    """Is there another column that says these negative rows are refunds or returns? Returns its name, or None."""
    pattern = "|".join(REFUND_WORDS)
    for other in df.columns:
        if other == col:
            continue
        s = df[other]
        if is_text(s):
            words = s[neg_mask].dropna().astype(str).str.lower()
            if len(words) and words.str.contains(pattern).mean() >= 0.8:
                return other
        elif any(w in str(other).lower() for w in REFUND_WORDS):
            flagged = s[neg_mask]
            if len(flagged) and (flagged.fillna(0) != 0).mean() >= 0.8:
                return other
    return None


import numpy as np


def unusual_values(s):
    """Values far outside the usual range of a number column, or None if there are none.
    On a column with a long right tail (all positive and strongly skewed, like order values),
    the range is judged on a log scale, so a natural tail is not called unusual."""
    vals = s.dropna()
    vals = vals[np.isfinite(vals)]
    if len(vals) < 30:
        return None
    use_log = bool((vals > 0).all() and vals.skew() > 1.0)
    work = np.log1p(vals) if use_log else vals
    q1, q3 = work.quantile(0.25), work.quantile(0.75)
    iqr = q3 - q1
    if iqr <= 0:
        return None
    low, high = q1 - 5 * iqr, q3 + 5 * iqr
    mask = (work < low) | (work > high)
    count = int(mask.sum())
    if count == 0:
        return None
    back = np.expm1 if use_log else (lambda x: x)
    odd = vals[mask]
    extreme = odd.iloc[(odd - vals.median()).abs().argmax()]
    full = pd.Series(False, index=s.index)
    full.loc[odd.index] = True
    return {"count": count, "mask": full, "log": use_log, "extreme": float(extreme),
            "low": max(float(back(low)), 0.0) if use_log else float(low), "high": float(back(high)),
            "q1": float(back(q1)), "q3": float(back(q3))}


def tokens_of(col):
    return set(re.split(r"[^a-z0-9]+", str(col).lower()))


def check_values(df):
    findings = []
    n = len(df)
    for col in df.columns:
        s = df[col]
        if not pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
            continue
        toks = tokens_of(col)
        if "id" in toks:
            continue

        # 1. Negative values (judged by what the column is, and by what the rest of the table says)
        if toks & NEGATIVE_OK_WORDS:
            pass                              # the name already says negatives are normal (profit, balance, refund...)
        elif toks & NEVER_NEGATIVE_WORDS:
            neg = int((s < 0).sum())
            if neg > 0:
                pct = round(neg / n * 100, 2)
                findings.append(Finding(
                    check="impossible_values",
                    column=col,
                    severity="high",
                    count=neg,
                    pct=pct,
                    detail=f"{neg} rows ({pct}%) in '{col}' are negative, which should not be possible.",
                    why="This kind of value cannot be below zero, so these are almost certainly entry errors.",
                    suggestion="Check the source. Correct, separate or remove these rows.",
                ))
        elif toks & MAYBE_NEGATIVE_WORDS:
            neg_mask = s < 0
            neg = int(neg_mask.sum())
            if neg > 0:
                pct = round(neg / n * 100, 2)
                context = refund_context(df, col, neg_mask)
                if context:
                    findings.append(Finding(
                        check="expected_negatives",
                        column=col,
                        severity="low",
                        count=neg,
                        pct=pct,
                        detail=f"{neg} rows ({pct}%) in '{col}' are negative, and they line up with '{context}' (refunds or returns). That looks expected.",
                        why="Refunds and returns are normal, but they pull totals down. A sum of this column is net of them.",
                        suggestion="Decide whether your analysis should include refunds (net) or leave them out (gross).",
                    ))
                else:
                    findings.append(Finding(
                        check="possible_negative_values",
                        column=col,
                        severity="low" if pct < 1 else "medium",
                        count=neg,
                        pct=pct,
                        detail=f"{neg} rows ({pct}%) in '{col}' are negative. They may be refunds, returns or credits, or they may be entry errors.",
                        why="Nothing else in the file explains these rows. If they are refunds, totals are net of them. If they are errors, totals are understated.",
                        suggestion="Check a few of these rows against the source. If they are refunds, add a column that says so.",
                    ))

        # 2. Ages above 120
        if "age" in toks:
            too_old = int((s > 120).sum())
            if too_old > 0:
                pct = round(too_old / n * 100, 2)
                findings.append(Finding(
                    check="impossible_values",
                    column=col,
                    severity="high",
                    count=too_old,
                    pct=pct,
                    detail=f"{too_old} rows ({pct}%) in '{col}' are above 120, which is not a realistic age.",
                    why="Impossible ages distort averages and age-group analysis.",
                    suggestion="Treat as errors. Correct from source or set to missing.",
                ))

        # 3. Unusual values: far from the rest of the column. A POSSIBLE issue, never a confirmed error.
        if s.nunique() > 20:
            info = unusual_values(s)
            already = [f.count for f in findings if f.column == col and f.check == "impossible_values"]
            if info and not (already and info["count"] <= max(already)):      # skip rows already called impossible
                out = info["count"]
                pct = round(out / n * 100, 2)
                tail = " (after allowing for a long tail)" if info["log"] else ""
                findings.append(Finding(
                    check="extreme_outliers",
                    column=col,
                    severity="medium" if 2 <= pct < 5 else "low",      # many unusual rows usually means a skewed column
                    count=out,
                    pct=pct,
                    detail=(f"{out} rows ({pct}%) in '{col}' are unusually far from the rest{tail}: outside "
                            f"{info['low']:,.1f} to {info['high']:,.1f}. The most extreme value is {info['extreme']:,.1f}, "
                            f"while the middle half of the values sit between {info['q1']:,.1f} and {info['q3']:,.1f}."),
                    why="Unusual values can be real (a very large order) or mistakes (an extra zero). "
                        "Either way they can pull averages and totals away from the typical row."
                        + (" With this many unusual values, the column may simply be skewed rather than full of mistakes."
                           if pct >= 5 else ""),
                    suggestion="Look at the largest few. If they are real, keep them and prefer medians. "
                               "If they are mistakes, correct or remove them with a note.",
                ))
    return findings


import warnings

# Pairs of (earlier event, later event) that must happen in this order
DATE_PAIRS = [("order", "deliver"), ("order", "ship"), ("start", "end"), ("created", "updated")]
# Date columns that are normally in the future, so we skip them
FUTURE_OK = ("expir", "due", "end", "renew", "next", "valid")
# Columns that are yes/no flags where a very high rate is suspicious
RATE_WORDS = {"refund", "cancel", "return", "fraud", "chargeback"}


def date_columns(df):
    out = {}
    for col in df.columns:
        s = df[col]
        if pd.api.types.is_datetime64_any_dtype(s):
            out[col] = s
        elif is_text(s):
            sample = s.dropna().astype(str).head(200)
            if len(sample) > 0 and sample.str.match(r"^\s*\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}").mean() >= 0.9:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    parsed = pd.to_datetime(s, errors="coerce")
                if parsed.notna().sum() >= 0.8 * s.notna().sum():
                    out[col] = parsed
    return out


def check_dates_and_patterns(df):
    findings = []
    n = len(df)
    dates = date_columns(df)

    # 1. Dates in the future
    now = pd.Timestamp.now()
    for col, d in dates.items():
        if any(w in col.lower() for w in FUTURE_OK):
            continue
        future = int((d > now).sum())
        if future > 0:
            pct = round(future / n * 100, 2)
            findings.append(Finding(
                check="future_dates", column=col, severity="high",
                count=future, pct=pct,
                detail=f"{future} rows ({pct}%) in '{col}' are dated in the future.",
                why="Events that have not happened yet cannot be in historical data.",
                suggestion="Check for typos in the year or a wrong date format.",
            ))

    # 2. Events happening in the wrong order
    for first, second in DATE_PAIRS:
        for a in [c for c in dates if first in c.lower()]:
            for b in [c for c in dates if second in c.lower() and c != a]:
                both = dates[a].notna() & dates[b].notna()
                bad = int((dates[a][both] > dates[b][both]).sum())
                if bad > 0:
                    pct = round(bad / n * 100, 2)
                    findings.append(Finding(
                        check="date_order", column=b, severity="high",
                        count=bad, pct=pct,
                        detail=f"{bad} rows ({pct}%) have '{b}' earlier than '{a}'.",
                        why="Time-based metrics (like delivery time) become negative or meaningless.",
                        suggestion="Check whether the two columns were swapped or mis-entered.",
                    ))

    # 3. Suspiciously high rates in yes/no flag columns
    for col in df.columns:
        if not (tokens_of(col) & RATE_WORDS):
            continue
        s = df[col].dropna()
        if len(s) == 0:
            continue
        if pd.api.types.is_numeric_dtype(s) and s.isin([0, 1]).all():
            rate = s.mean()
        elif is_text(s) and s.astype(str).str.strip().str.lower().isin(["yes", "no", "y", "n", "true", "false"]).all():
            rate = s.astype(str).str.strip().str.lower().isin(["yes", "y", "true"]).mean()
        else:
            continue
        if rate > 0.25:
            findings.append(Finding(
                check="suspicious_rate", column=col,
                severity="high" if rate >= 0.4 else "medium",
                count=int(round(rate * len(s))), pct=round(rate * 100, 2),
                detail=f"'{col}' is positive in {rate*100:.1f}% of rows, far higher than is normal for this kind of event (usually in the low single digits to low teens).",
                why="Rates this high often signal synthetic data, a logging bug, or a mislabeled column.",
                suggestion="Verify against the source system before drawing conclusions.",
            ))
    return findings


def overview(df):
    """The table an analyst prints first: type, missing %, unique count per column."""
    rows = []
    for col in df.columns:
        s = df[col]
        hidden = 0
        if is_text(s):
            # only placeholders we are sure about count as missing here
            info = placeholder_counts(s)
            hidden = info["sure"] + (info["maybe"] if info["certain"] else 0)
        rows.append({
            "column": col,
            "type": str(s.dtype),
            "missing_%": round((s.isna().sum() + hidden) / len(df) * 100, 2),
            "unique": int(s.nunique()),
            "example": s.dropna().iloc[0] if s.notna().any() else None,
        })
    return pd.DataFrame(rows)


def check_column_profile(df):
    findings = []
    n = len(df)
    for col in df.columns:
        s = df[col]
        present = s.dropna()

        # 1. Column with only one value
        if n > 1 and present.nunique() == 1:
            findings.append(Finding(
                check="constant_column", column=col, severity="low",
                count=n, pct=100.0,
                detail=f"'{col}' has the same value in every row.",
                why="A column that never changes carries no information for analysis.",
                suggestion="Drop it, or confirm it should really be constant.",
            ))

        # 2. Text column where every value is unique (looks like an ID or free text)
        if (is_text(s) and n > 20 and len(present) > 0
                and present.nunique() == len(present) and "id" not in tokens_of(col)):
            findings.append(Finding(
                check="all_unique_column", column=col, severity="low",
                count=len(present), pct=round(len(present) / n * 100, 2),
                detail=f"Every value in '{col}' is unique, so it is probably an identifier or free text.",
                why="It cannot be used to group or compare rows.",
                suggestion="Exclude it from group-by analysis, or confirm it is meant to be an ID.",
            ))

        # 3. Messy column name
        name = str(col)
        if name != name.strip() or re.search(r"[^A-Za-z0-9_]", name.strip()):
            findings.append(Finding(
                check="messy_column_name", column=col, severity="low",
                count=0, pct=0.0,
                detail=f"Column name '{col}' has spaces or special characters.",
                why="Awkward names cause errors in code, SQL and BI tools.",
                suggestion="Rename to lowercase_with_underscores.",
            ))
    return findings


def date_coverage(df):
    """Earliest date, latest date and number of distinct days for each date column."""
    rows = []
    for col, d in date_columns(df).items():
        days = d.dropna().dt.normalize()
        if len(days) == 0:
            continue
        rows.append({
            "column": col,
            "earliest": days.min().date(),
            "latest": days.max().date(),
            "span_days": (days.max() - days.min()).days + 1,
            "distinct_days": int(days.nunique()),
        })
    return pd.DataFrame(rows)


def check_date_gaps(df):
    findings = []
    for col, d in date_columns(df).items():
        days = d.dropna().dt.normalize().drop_duplicates().sort_values()
        if len(days) < 30:
            continue
        diffs = days.diff().dt.days.dropna()
        if diffs.median() > 1:          # not daily data, so gaps are normal
            continue
        big = diffs[diffs > 3]
        if len(big) == 0:
            continue
        span = (days.max() - days.min()).days + 1
        missing = int((big - 1).sum())
        pct = round(missing / span * 100, 2)
        worst = diffs.idxmax()
        start = days.shift(1).loc[worst].date()
        end = days.loc[worst].date()
        findings.append(Finding(
            check="date_gaps", column=col,
            severity=severity_from_pct(pct, high=10, medium=2),
            count=missing, pct=pct,
            detail=f"'{col}' has {missing} missing days ({pct}% of its range). Longest gap: {start} to {end}.",
            why="Gaps in a daily series quietly break trends, averages and week-on-week comparisons.",
            suggestion="Check whether the data was not collected or was lost in an extract.",
        ))
    return findings


def check_rare_categories(df):
    findings = []
    n = len(df)
    if n < 100:
        return findings
    for col in df.columns:
        s = df[col]
        if not is_text(s):
            continue
        values = s.dropna().astype(str).str.strip()
        if values.nunique() > 50 or values.nunique() / max(len(values), 1) >= 0.5:
            continue
        counts = values.value_counts()
        rare = [v for v, c in counts.items() if c <= 2 and v.lower() not in ALL_PLACEHOLDER_TOKENS]
        if rare:
            examples = ", ".join(f"'{v}'" for v in rare[:5])
            findings.append(Finding(
                check="rare_categories", column=col, severity="low",
                count=len(rare), pct=round(len(rare) / n * 100, 2),
                detail=f"'{col}' has {len(rare)} values that appear only once or twice ({examples}).",
                why="Very rare category values are often typos or entry mistakes.",
                suggestion="Check whether they are real categories or misspellings of a common one.",
            ))
    return findings


ALL_CHECKS = [
    check_missing,
    check_duplicates,
    check_formatting,
    check_values,
    check_dates_and_patterns,
    check_column_profile,
    check_date_gaps,
    check_rare_categories,
]

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def run_checkup(df):
    """Run every check and return all findings, most serious first."""
    findings = []
    for check in ALL_CHECKS:
        findings.extend(check(df))
    findings.sort(key=lambda f: (SEVERITY_ORDER[f.severity], -f.pct))
    return findings
