"""Reads an uploaded file and, when it cannot be used, explains why in plain words."""
import io
import re

import pandas as pd


class FileProblem(Exception):
    """A problem the user can fix. `title` says what is wrong and `help` says what to do about it."""

    def __init__(self, title, help):
        super().__init__(title)
        self.title = title
        self.help = help


NOT_A_CSV = [
    (b"PK\x03\x04", "an Excel (.xlsx) or zip file"),
    (b"\xd0\xcf\x11\xe0", "an older Excel (.xls) file"),
    (b"%PDF", "a PDF"),
    (b"\x89PNG", "an image"),
    (b"\xff\xd8\xff", "an image"),
    (b"GIF8", "an image"),
]
SEPARATORS = {",": "commas", ";": "semicolons", "\t": "tabs", "|": "vertical bars"}
UTF16_MARKS = (b"\xff\xfe", b"\xfe\xff")


def _read_table(raw, enc):
    """Read with commas. If that gives one column that is really separated by something else, read it again."""
    skipped = False
    try:
        df = pd.read_csv(io.BytesIO(raw), encoding=enc)
    except pd.errors.ParserError:
        df = pd.read_csv(io.BytesIO(raw), encoding=enc, engine="python", on_bad_lines="skip")
        skipped = True
    sep = ","
    if df.shape[1] == 1:
        header = str(df.columns[0])
        counts = {s: header.count(s) for s in (";", "\t", "|")}
        best = max(counts, key=counts.get)
        if counts[best] >= 1:
            df = pd.read_csv(io.BytesIO(raw), encoding=enc, sep=best, engine="python", on_bad_lines="skip")
            sep = best
    return df, sep, skipped


def read_upload(raw, name="your file"):
    """Returns (DataFrame, notes). Raises FileProblem, with a clear message, if the file cannot be used."""
    notes = []

    if not raw or not raw.strip():
        raise FileProblem("This file is empty",
                          "There is nothing in it to check. Upload a CSV that has a header row and at least one row of data.")
    for signature, kind in NOT_A_CSV:
        if raw.startswith(signature):
            how = ("Open it in Excel, choose File, then Save As, and pick CSV (Comma delimited). Then upload that file."
                   if "Excel" in kind or "zip" in kind else "CheckKro reads plain CSV files only.")
            raise FileProblem(f"This looks like {kind}, not a CSV", how)
    if b"\x00" in raw[:4096] and not raw.startswith(UTF16_MARKS):
        raise FileProblem("This file does not look like a text file",
                          "It contains binary data. Export your data as a plain CSV file and upload that.")

    encodings = ["utf-16"] if raw.startswith(UTF16_MARKS) else ["utf-8-sig", "cp1252", "latin-1"]
    df = sep = skipped = used = None
    for enc in encodings:
        try:
            df, sep, skipped = _read_table(raw, enc)
            used = enc
            break
        except UnicodeDecodeError:
            continue
        except pd.errors.EmptyDataError:
            raise FileProblem("This file has no columns",
                              "It has no header row to read. The first row should hold the column names.")
        except pd.errors.ParserError:
            raise FileProblem("This file could not be read as a table",
                              "Its rows do not line up with its header. Check for stray quotes or commas, "
                              "or export it again as a plain CSV.")
    if df is None:
        raise FileProblem("This file could not be read",
                          "Its text could not be decoded. Export it again as a UTF-8 CSV and upload that.")

    if df.shape[1] == 0:
        raise FileProblem("This file has no columns", "It has no header row to read. The first row should hold the column names.")
    if len(df) == 0:
        shown = ", ".join(str(c) for c in df.columns[:8]) + (", ..." if df.shape[1] > 8 else "")
        raise FileProblem("This file has column names but no rows",
                          f"Columns found: {shown}. Add at least one row of data and upload it again.")

    if used != "utf-8-sig":
        label = {"utf-16": "Unicode text (UTF-16)", "cp1252": "Windows-1252", "latin-1": "Latin-1"}.get(used, used)
        notes.append(f"This file is not UTF-8, so it was read as {label}. Special characters may look different.")
    if sep != ",":
        notes.append(f"This file uses {SEPARATORS[sep]} to separate its columns, so it was read that way.")
    if skipped:
        lines = [line for line in raw.splitlines() if line.strip()]
        lost = max(len(lines) - 1 - len(df), 0)
        notes.append(f"About {lost:,} line(s) did not match the header (for example extra commas) and were skipped, "
                     f"so the results are based on {len(df):,} rows.")

    unnamed = [c for c in df.columns if str(c).startswith("Unnamed:")]
    if unnamed:
        notes.append(f"{len(unnamed)} column(s) have no name in the header row, so they show as 'Unnamed'. "
                     "Check the first row of your file.")
    names = set(map(str, df.columns))
    repeated = [c for c in df.columns if re.match(r"^(.*)\.\d+$", str(c)) and re.match(r"^(.*)\.\d+$", str(c)).group(1) in names]
    if repeated:
        notes.append("Some column names appear more than once in the file, so they were renamed "
                     f"(for example '{repeated[0]}').")
    if df.shape[1] == 1:
        notes.append("This file has only one column, so checks that compare columns (such as dates in the wrong order) cannot run.")
    if len(df) < 30:
        notes.append(f"This file has only {len(df)} row{'s' if len(df) != 1 else ''}. "
                     "Several checks need at least 30 rows, so the results are limited.")
    return df, notes
