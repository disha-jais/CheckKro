"""CheckKro self-test. Run it from the project folder:

    python test_checkkro.py                      (add a path to a real CSV to test it too)

It checks the engine (checks, scoring, cleaner, charts) on clean files, messy files and odd files,
and, when Streamlit's test tool is available, runs the real app headlessly as well."""
import io
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd

warnings.simplefilter("ignore")

import checks
import cleaner
import datagen
import evaluate
import scoring

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((bool(ok), name))
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok or not detail else f"    <- {detail}"))


def section(title):
    print("\n" + title)
    print("-" * len(title))


def verdict_of(findings):
    score = scoring.trust_score(findings)
    return score, scoring.verdict(score, findings)


def consistent(findings):
    """The verdict must match the score band, and a serious issue must never give 'safe'."""
    score, verdict = verdict_of(findings)
    band = ("SAFE TO ANALYZE" if score >= scoring.SAFE_MIN else
            "USE WITH CAUTION" if score >= scoring.CAUTION_MIN else "DO NOT USE UNTIL FIXED")
    serious = any(f.severity == "high" for f in findings)
    return verdict == band and not (serious and verdict == "SAFE TO ANALYZE") and 0 <= score <= 100


def has(findings, check_name, column=None):
    return any(f.check == check_name and (column is None or f.column == column) for f in findings)


rng = np.random.default_rng(5)

# ------------------------------------------------------------------ 1
section("1. Planted-error test (17 kinds of error, 3 file sizes)")
res, false_alarms = evaluate.run_evaluation()
caught, total = int(res["caught"].sum()), len(res)
check(f"every planted error is caught ({caught} of {total})", caught == total,
      ", ".join(sorted(set(res.loc[~res["caught"], "error"]))))
check("no serious false alarms on clean data", all(n == 0 for n in false_alarms), str(false_alarms))

# ------------------------------------------------------------------ 2
section("2. A clean file")
clean_df = datagen.make_clean()
fs_clean = checks.run_checkup(clean_df)
score, verdict = verdict_of(fs_clean)
check("no medium or high findings", not any(f.severity in ("medium", "high") for f in fs_clean),
      str([(f.check, f.column) for f in fs_clean if f.severity != "low"]))
check("verdict is SAFE TO ANALYZE", verdict == "SAFE TO ANALYZE", f"{score} / {verdict}")
check("cleaner finds nothing to change", cleaner.plan(clean_df) == [])

# ------------------------------------------------------------------ 3
section("3. The messy sample file")
messy = datagen.make_messy()
snapshot = messy.copy()
fs = checks.run_checkup(messy)
for name, col in [("suspicious_rate", "refund_flag"), ("date_order", "delivery_date"),
                  ("impossible_values", "customer_age"), ("missing_values", "rating"),
                  ("inconsistent_case", "platform"), ("disguised_missing", "city"), ("exact_duplicates", None)]:
    check(f"finds {name}" + (f" in {col}" if col else ""), has(fs, name, col))
check("the bad ages are reported once, not twice", sum(f.column == "customer_age" for f in fs) == 1)
score, verdict = verdict_of(fs)
check("score and verdict agree", consistent(fs), f"{score} / {verdict}")
check("verdict is DO NOT USE UNTIL FIXED", verdict == "DO NOT USE UNTIL FIXED", f"{score} / {verdict}")
check("checking does not change the data", messy.equals(snapshot))

# ------------------------------------------------------------------ 4
section("4. Cleaning, the duplicate review and the downloads")
steps = cleaner.plan(messy)
by_id = {s["id"]: s for s in steps}
check("plan lists the city placeholder fix and the duplicate fix", "blank::city" in by_id and "duplicates" in by_id)
check("planning changes nothing", messy.equals(snapshot))
recommended = [s["id"] for s in steps if s.get("default", True)]
cleaned, log = cleaner.apply(messy, recommended)
check("applying removes exactly the planned duplicates", len(messy) - len(cleaned) == by_id["duplicates"]["rows"])
check("no N/A left in city", not (cleaned["city"].astype(str).str.strip().str.lower() == "n/a").any())
check("the original is untouched after cleaning", messy.equals(snapshot))
review = cleaner.duplicate_review(messy, ["blank::city"])
check("duplicate review lists exactly the rows that cleaning removes", len(review) == by_id["duplicates"]["rows"])
check("each reviewed row points to an earlier row", (review["copy_of_row"] < review["row_to_remove"]).all())
kept, _ = cleaner.apply(messy, ["blank::city"])
check("unticking the duplicates fix keeps every row", len(kept) == len(messy))
check("cleaner.clean() equals the recommended fixes", cleaner.clean(messy)[0].equals(cleaned))
after = checks.run_checkup(cleaned)
check("cleaned file has no duplicates or placeholders left", not any(f.check in ("exact_duplicates", "disguised_missing") for f in after))
check("the score does not get worse after cleaning", scoring.trust_score(after) >= scoring.trust_score(fs))
back = pd.read_csv(io.BytesIO(cleaned.to_csv(index=False).encode("utf-8")))
check("cleaned CSV reads back with the same shape", back.shape == cleaned.shape, f"{back.shape} vs {cleaned.shape}")
log_back = pd.read_csv(io.StringIO(log.to_csv(index=False)))
check("change log CSV has action, column and rows_affected", list(log_back.columns) == ["action", "column", "rows_affected"])
check("change log rows add up to the changes made",
      int(log["rows_affected"].sum()) == by_id["blank::city"]["rows"] + by_id["duplicates"]["rows"])

# ------------------------------------------------------------------ 5
section("5. Context rules (refunds, placeholders, IDs, outliers, the score cap)")
n = 1000
t = pd.DataFrame({"amount": rng.integers(100, 900, n).astype(float), "transaction_type": "Sale",
                  "customer_age": rng.integers(20, 65, n).astype(float)})
idx = rng.choice(n, 40, replace=False)
t.loc[idx, "amount"] *= -1
t.loc[idx, "transaction_type"] = "Refund"
f_t = checks.run_checkup(t)
check("negative amounts labelled as refunds are expected, not errors",
      has(f_t, "expected_negatives", "amount") and not has(f_t, "impossible_values", "amount"))
check("expected negatives cost no points", scoring.explain(f_t)["ignored"] >= 1)
t_age = t.copy()
t_age.loc[:4, "customer_age"] = -3
check("a negative age is still a high-severity error",
      any(f.check == "impossible_values" and f.column == "customer_age" and f.severity == "high" for f in checks.run_checkup(t_age)))
f_unexplained = checks.run_checkup(t.drop(columns="transaction_type"))
check("unexplained negatives are a possible issue, never high",
      any(f.check == "possible_negative_values" and f.severity != "high" for f in f_unexplained))

p = pd.DataFrame({"gender": rng.choice(["male", "female"], n).astype(object),
                  "rating": rng.choice(list("12345"), n).astype(object)})
p.loc[:59, "gender"] = "unknown"
p.loc[:29, "rating"] = "-"
p["row_number"] = np.arange(n)          # every row is unique, so no rows are removed as duplicates
f_p = checks.run_checkup(p)
check("'unknown' in a text column is only a possible placeholder",
      has(f_p, "possible_placeholders", "gender") and not has(f_p, "disguised_missing", "gender"))
check("'-' in a number column is a real placeholder", has(f_p, "disguised_missing", "rating"))
p_steps = {s["id"]: s for s in cleaner.plan(p)}
check("the doubtful fix starts unticked and the certain fix starts ticked",
      p_steps["maybe::gender"].get("default", True) is False and p_steps["blank::rating"].get("default", True) is True)
p_clean, _ = cleaner.apply(p)
check("default cleaning keeps 'unknown' in gender", int((p_clean["gender"] == "unknown").sum()) == 60)

shared = pd.DataFrame({"order_id": [f"O{i // 3}" for i in range(300)], "item": range(300)})
check("IDs shared by many rows are reported", has(checks.run_checkup(shared), "duplicate_ids", "order_id"))
cust = pd.DataFrame({"customer_id": rng.integers(0, 80, n), "amount": rng.random(n)})
check("a repeating customer_id is not reported", not has(checks.run_checkup(cust), "duplicate_ids"))
planted = pd.DataFrame({"order_id": [f"O{i:05d}" for i in range(n)], "x": range(n)})
planted.loc[:19, "order_id"] = planted.loc[20:39, "order_id"].values
check("20 repeated IDs among unique ones are found",
      any(f.check == "duplicate_ids" and f.count >= 16 for f in checks.run_checkup(planted)))
blank_ids = pd.DataFrame({"order_id": [f"O{i:05d}" for i in range(n)], "x": range(n)})
blank_ids.loc[:99, "order_id"] = np.nan
check("blank IDs are not counted as repeats", not has(checks.run_checkup(blank_ids), "duplicate_ids"))

tail = pd.DataFrame({"v": rng.lognormal(6, 0.35, 5000)})
check("a natural long tail is not called unusual", not has(checks.run_checkup(tail), "extreme_outliers"))
tail.loc[:24, "v"] *= 1000
found = [f for f in checks.run_checkup(tail) if f.check == "extreme_outliers"]
check("values with extra zeros are found, and never rated high", bool(found) and found[0].severity != "high")

one_serious = [checks.Finding("x", "c", "high", 1, 1.0, "d", "w", "s")]
s1, v1 = verdict_of(one_serious)
check("one serious issue caps the score below 'safe'", s1 <= scoring.BLOCKED_MAX and v1 != "SAFE TO ANALYZE", f"{s1} / {v1}")
bad_sets = 0
names = ["missing_values", "structural_missing", "exact_duplicates", "impossible_values", "expected_negatives", "x"]
for _ in range(3000):
    fs_r = [checks.Finding(names[rng.integers(len(names))], "c", ["high", "medium", "low"][rng.integers(3)], 1, 1.0, "", "", "")
            for _ in range(int(rng.integers(0, 14)))]
    bad_sets += not consistent(fs_r)
check("score and verdict agree on 3,000 random sets of findings", bad_sets == 0, f"{bad_sets} disagreed")

# ------------------------------------------------------------------ 5b
section("5b. The rows behind each finding")
import rowflags


def rows_audit(frame):
    frame = frame.reset_index(drop=True)
    found_all = checks.run_checkup(frame)
    mismatches = []
    for finding in found_all:
        if finding.check in rowflags.ROW_LEVEL:
            rows_found = rowflags.finding_rows(frame, finding)
            if rows_found is None or int(rows_found.sum()) != finding.count:
                mismatches.append((finding.check, finding.column))
    return found_all, mismatches, rowflags.affected_rows(frame, found_all)


_, bad_sample, (sample_rows, sample_exact) = rows_audit(messy)
check("every finding on the sample file is traced to exactly the rows its check counted", not bad_sample, str(bad_sample))
check("the count of rows with a problem is exact on the sample file", sample_exact and 0 < sample_rows <= len(messy))
_, _, (clean_rows, clean_exact) = rows_audit(clean_df)
check("a clean file has no rows with a problem", clean_rows == 0 and clean_exact)
all_traced = True
for size, seed in evaluate.DATASETS:
    base_frame = datagen.make_clean(size, seed)
    for kind in evaluate.KINDS:
        planted_frame, *_ = evaluate.inject(base_frame, kind, seed)
        _, bad_rows, _ = rows_audit(planted_frame)
        all_traced = all_traced and not bad_rows
check("all 51 planted-error files are traced exactly", all_traced)
combined = messy.copy()
check("a row with two problems is counted once",
      rowflags.affected_rows(combined, checks.run_checkup(combined))[0] < sum(
          f.count for f in checks.run_checkup(combined) if f.check in rowflags.ROW_LEVEL))

# ------------------------------------------------------------------ 6
section("6. Charts (every type builds, and its data downloads)")
try:
    import altair  # noqa: F401
    import charts
except Exception as err:
    print(f"SKIPPED: charts or altair not available ({type(err).__name__}: {err})")
else:
    data, converted, numeric, dates, why_not = charts.prepare(messy)
    C = charts.COUNT
    cases = {"Bar": dict(x="city", y=C), "Stacked bar": dict(x="city", split="platform", y=C),
             "Line": dict(x="order_date", y=C, freq="Month"), "Area": dict(x="order_date", y=C, freq="Week"),
             "Pie": dict(x="platform", y=C), "Donut": dict(x="city", y="order_amount", agg="sum"),
             "Scatter": dict(x="customer_age", y="order_amount"), "Histogram": dict(x="order_amount"),
             "Box plot": dict(x="platform", y="order_amount"), "Correlation heatmap": dict(numeric=numeric),
             "Missing values": {}}
    for kind in charts.KINDS:
        try:
            chart, plotted, note = charts.build_chart(data, kind, dates=dates, **cases[kind])
            chart.to_dict()                                   # checks the chart specification itself
            ok = plotted is not None and len(plotted) > 0 and len(plotted.to_csv(index=False)) > 0
            check(f"chart '{kind}' builds and its data downloads", ok)
        except Exception as err:
            check(f"chart '{kind}' builds and its data downloads", False, f"{type(err).__name__}: {err}")

# ------------------------------------------------------------------ 7
section("7. Odd files")
odd = {
    "one row": pd.DataFrame({"a": [1], "b": ["x"]}),
    "one column": pd.DataFrame({"a": range(50)}),
    "an all-blank column": pd.DataFrame({"a": [np.nan] * 60, "b": range(60)}),
    "200 columns": pd.DataFrame(rng.random((30, 200))),
    "Hindi and emoji text": pd.DataFrame({"शहर": ["दिल्ली", "Mumbai 🚀"] * 30, "v": range(60)}),
    "infinite values": pd.DataFrame({"amount": [1.0, np.inf, 3.0] * 30}),
    "mixed types in a column": pd.DataFrame({"m": [1, "a", 2.5, None] * 30}),
    "every row identical": pd.DataFrame({"a": [1] * 100, "b": ["x"] * 100}),
}
for name, frame in odd.items():
    try:
        fs_o = checks.run_checkup(frame)
        cleaner.plan(frame)
        cleaner.apply(frame)
        checks.overview(frame)
        check(f"'{name}' is handled without an error", consistent(fs_o))
    except Exception as err:
        check(f"'{name}' is handled without an error", False, f"{type(err).__name__}: {err}")

# ------------------------------------------------------------------ 8
section("8. A real file")
candidates = [sys.argv[1]] if len(sys.argv) > 1 else ["bookings_ola.csv"]
path = next((p for p in candidates if os.path.exists(p)), None)
real = None
if not path:
    print("SKIPPED: no real file found. Copy a CSV into this folder as bookings_ola.csv, or pass its path as an argument.")
else:
    try:
        real = pd.read_csv(path)
    except OSError as err:
        print(f"SKIPPED: could not open {path} ({type(err).__name__}). On a Mac, copy the file into this project folder first.")
if real is not None:
    started = time.time()
    fs_real = checks.run_checkup(real)
    seconds = time.time() - started
    s_real, v_real = verdict_of(fs_real)
    print(f"      {os.path.basename(path)}: {len(real):,} rows x {real.shape[1]} columns, score {s_real}, {v_real}")
    check("checked in under 60 seconds", seconds < 60, f"{seconds:.1f}s")
    check("score and verdict agree", consistent(fs_real))
    cleaner.apply(real)
    check("cleaning runs on it", True)
    if "Booking_ID" in real.columns and "Vehicle Images" in real.columns:
        check("the #NAME? column is the one serious finding", [f.column for f in fs_real if f.severity == "high"] == ["Vehicle Images"])
        check("customers who book twice are not reported as duplicate IDs", not has(fs_real, "duplicate_ids"))
        check("a natural long tail in Booking_Value is not flagged", not has(fs_real, "extreme_outliers", "Booking_Value"))
        check("blanks on cancelled rides are 'by design', not errors", has(fs_real, "structural_missing", "Driver_Ratings"))

# ------------------------------------------------------------------ 8b
section("8b. Upload problems (clear messages)")
import loader


def refused(raw, *words):
    try:
        loader.read_upload(raw, "test.csv")
        return False
    except loader.FileProblem as problem:
        text = (problem.title + " " + problem.help).lower()
        return all(w.lower() in text for w in words)


def read(raw):
    return loader.read_upload(raw, "test.csv")


check("an empty file is refused clearly", refused(b"", "empty"))
check("a file with only blank lines is refused clearly", refused(b"\n\n  \n", "empty"))
check("column names without rows are refused, naming the columns", refused(b"a,b,c\n", "no rows", "a, b, c"))
check("an Excel file saved as .csv is recognised", refused(b"PK\x03\x04" + b"\x00" * 50, "excel", "save as"))
check("a PDF is recognised", refused(b"%PDF-1.4 hello", "pdf"))
check("an image is recognised", refused(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20, "image"))
check("binary data is refused", refused(bytes(range(256)) * 20, "text"))
df_u, notes_u = read(b"a;b;c\n1;2;3\n4;5;6\n")
check("a semicolon file is read with 3 columns and a note", df_u.shape == (2, 3) and any("semicolon" in n for n in notes_u))
df_u, notes_u = read(b"a\tb\n1\t2\n")
check("a tab-separated file is read", df_u.shape == (1, 2))
df_u, notes_u = read("city\nPun\u00e9\n".encode("cp1252"))
check("a Windows-1252 file is read, with a note", list(df_u["city"]) == ["Pun\u00e9"] and any("not UTF-8" in n for n in notes_u))
df_u, notes_u = read("a\tb\n1\t2\n".encode("utf-16"))
check("an Excel 'Unicode text' (UTF-16) file is read", df_u.shape == (1, 2))
df_u, notes_u = read(b"a,b\n1,2\n3,4,5,6\n7,8\n")
check("lines with extra commas are skipped, with a note", len(df_u) == 2 and any("skipped" in n for n in notes_u))
df_u, notes_u = read(b",a,b\n1,2,3\n")
check("a column with no name gets a note", any("no name" in n for n in notes_u))
df_u, notes_u = read(b"amount,amount\n1,2\n")
check("repeated column names get a note", any("more than once" in n for n in notes_u))
df_u, notes_u = read(b"a\n" + b"1\n" * 5)
check("a tiny one-column file gets both notes", any("only one column" in n for n in notes_u) and any("only 5 rows" in n for n in notes_u))
df_u, notes_u = read(b"\xef\xbb\xbfa,b\n1,2\n")
check("a UTF-8 file with a BOM has clean column names", list(df_u.columns) == ["a", "b"])
ordinary = pd.DataFrame({"x": range(50), "y": ["q,uoted"] * 50}).to_csv(index=False).encode()
df_u, notes_u = read(ordinary)
check("an ordinary file loads with no notes", df_u.shape == (50, 2) and notes_u == [])

# ------------------------------------------------------------------ 9
section("9. The real app, run headlessly")
try:
    from streamlit.testing.v1 import AppTest
except Exception as err:
    print(f"SKIPPED: Streamlit's test tool is not available ({type(err).__name__})")
else:
    try:
        at = AppTest.from_file("app.py", default_timeout=180)
        at.session_state["sample"] = True
        at.run()
        check("the app runs on the sample file without an error", not at.exception, str(at.exception)[:300])
        shown_text = " ".join(m.value for m in at.markdown)
        check("the app shows its dashboard numbers", "Issues detected" in shown_text and "TRUST SCORE" in shown_text,
              shown_text[:200])
        apply_btn = [b for b in at.button if getattr(b, "key", None) == "apply_fixes"]
        check("the Apply button is there", bool(apply_btn))
        if apply_btn:
            apply_btn[0].click()
            at.run()
            check("clicking Apply works without an error", not at.exception, str(at.exception)[:300])
        toggle = [b for b in at.button if getattr(b, "key", None) == "theme_toggle"]
        if toggle:
            toggle[0].click()
            at.run()
            check("the light/dark button switches the mode without an error",
                  not at.exception and at.session_state["theme"] == "light", str(at.exception)[:300])
    except Exception as err:
        print(f"APP TEST COULD NOT RUN: {type(err).__name__}: {err}")

# ------------------------------------------------------------------ summary
failed = [name for ok, name in RESULTS if not ok]
print("\n" + "=" * 60)
print(f"{len(RESULTS) - len(failed)} of {len(RESULTS)} checks passed")
for name in failed:
    print("  FAILED:", name)
sys.exit(1 if failed else 0)
