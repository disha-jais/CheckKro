# CheckKro

**Know if your data is safe to analyze.**

CheckKro checks any CSV file the way an analyst would on first opening it, and answers one question: can I trust this data? It gives a trust score out of 100, a verdict in plain words, and what each problem does to your numbers.

**Live demo:** https://checkkro.streamlit.app/ *(it sleeps when idle. If you see a "wake up" button, click it and wait about 30 seconds.)*

**Code:** https://github.com/disha-jais/CheckKro

## Screenshots

<p>
  <img src="shot-light.png" alt="CheckKro in light mode" width="49%">
  <img src="shot-dark.png" alt="CheckKro in dark mode" width="49%">
</p>

<img src="shot-charts.png" alt="The Charts tab" width="80%">

## What it does

1. **Checks the file** for the problems analysts look for first. There are 22 kinds of finding, including missing and hidden-missing values, repeated IDs, duplicate rows, formatting mistakes, impossible values, unusual values, date errors, suspicious rates and negative amounts.
2. **Gives a verdict in plain words.** A trust score with a colored bar (green, amber or red) and a verdict card such as "1 issue needs your attention: Vehicle Images has placeholder values in 100% of rows".
3. **Explains the impact on your numbers.** Not just "150 duplicate rows", but "total amount is overstated by 3.9%".
4. **Lets you review before cleaning.** The Clean tab lists every fix with an example, you tick the ones you want, and nothing changes until you click Apply. Duplicate rows can be reviewed one by one before they are deleted. You get the result, a change log and downloads. Your original file is never modified.
5. **Draws quick charts.** Eleven types: bar, stacked bar, line, area, pie, donut, scatter, histogram, box plot, correlation heatmap and a missing-values chart, on the original or the cleaned data.
6. **Explains upload problems.** An empty file, a file with no rows, or an Excel file saved as .csv gets a clear message and a way to fix it. Semicolon-separated, tab-separated and differently encoded files are read automatically, with a note.

It reads .csv, .tsv and .txt files, and works on desktop and phone, in light or dark mode (a button in the top right corner switches them).

## What makes it different

- **It judges by context, not by a fixed list.** A blank rating on a cancelled ride is by design, not an error. A negative amount next to a "Refund" label is expected. "unknown" in a gender column may be a real answer, but "-" in a column of numbers cannot be. A long tail in order values is natural, not a mistake.
- **Possible issues are labelled as possible.** Unusual values and unexplained negatives are reported as things to look at, never as confirmed errors.
- **Impact, not just detection.** Each finding says what it does to your results.
- **No silent changes.** The cleaner never guesses. It shows its plan first and logs every change.
- **Rule-based, not AI.** The checks are plain Python, so every result is repeatable and can be explained.

## How the trust score works

The score is a simple, transparent rule, not a statistical probability.

1. It starts at 100.
2. Every finding takes points off by severity: **12** for high, **5** for medium and **1** for low.
3. Small notes can cost at most **10 points** in total, so many minor remarks cannot sink a file on their own.
4. Notes about things that look expected, such as blanks that follow a rule or negative amounts that match refunds, **cost nothing**.
5. If there is a serious (high) finding, the score is **capped at 84**, so a file with a serious problem can never show a "safe-looking" number.
6. The verdict is read from the score alone: **85 or more is safe to analyze, 60 to 84 is use with caution, and below 60 is do not use until fixed.**

Because of rules 5 and 6, the number and the verdict can never disagree.

**Worked example (the built-in sample file):** 3 high findings cost 36 points and 4 medium findings cost 20 points, so 100 - 56 = **44**, which is "do not use until fixed". **The Ola bookings file:** 1 high finding costs 12 and 2 small notes cost 2, which gives 86, capped to **84**, "use with caution". Its 9 notes about blanks on cancelled rides cost nothing.

The "Score explained" tab in the app shows these numbers for the file you upload.

## How well does it work?

**Planted-error test.** I planted 17 kinds of known error, one at a time, in 3 datasets of different sizes (51 tests). CheckKro caught 51 of 51, with no serious false alarms on the clean datasets. I wrote these errors myself on synthetic data, so this shows each check does what it was built to do, not how it performs on every real file.

**Real-file test.** I then ran it on a real dataset of 103,024 ride bookings. The first version scored it 0 out of 100 with 9 high-severity alarms, and most of them were wrong: ratings and payment methods are blank for cancelled rides by design, customers legitimately book more than once, and a natural long tail was flagged as outliers. I fixed each of these, and the file now scores 84 with one high-severity finding, a column full of Excel `#NAME?` errors, which is a real problem.

**Automated tests.** `test_checkkro.py` runs more than 90 checks: the planted errors, clean and messy files, the context rules, cleaning and downloads, every chart type, odd files, upload problems, a real file and the app itself. Run it with `python test_checkkro.py`.

## Known limits

- The score is a heuristic with fixed penalties. It does not measure how severe a problem is beyond its category and size.
- Some checks use column names to decide what a column means (for example "amount", "age" or "refund"), so they work best with English column names.
- A column of IDs where many rows share an ID may be correct (several items on one order). CheckKro reports it as a medium finding and asks, because it cannot know.
- Thresholds, such as a refund rate above 25% or values more than five times the middle spread, are sensible defaults, not universal truths.
- Pandas turns text like `N/A`, `NA`, `null` and `None` into real blanks while reading a file, so those appear as plain missing values. Placeholders such as `-`, `?` and `#NAME?` stay as text and are judged by context.
- It reads text files only (.csv, .tsv, .txt). Excel files must be saved as CSV first.
- On the public demo, your file is processed in memory for your session and is not saved by the app. Still, do not upload confidential data to it. You can run CheckKro on your own computer instead.

## Installation

    git clone https://github.com/disha-jais/CheckKro.git
    cd CheckKro
    python -m venv venv
    source venv/bin/activate        # on Windows: venv\Scripts\activate
    pip install -r requirements.txt
    streamlit run app.py

The app opens in your browser. Click "Try with a sample messy file" to see it work without uploading anything. Streamlit is pinned to version 1.45.1 so the look matches what was tested.

To run the tests:

    python test_checkkro.py

## Project files

- `app.py` is the Streamlit app: the dashboard, tabs, light and dark mode.
- `loader.py` reads an uploaded file and explains clearly when it cannot be used.
- `checks.py` holds all the checks and the `run_checkup` function.
- `scoring.py` turns findings into a trust score and a verdict.
- `cleaner.py` plans the safe fixes, applies the chosen ones and reviews duplicate rows.
- `impact.py` writes the plain-language impact of each finding.
- `charts.py` builds the eleven chart types.
- `datagen.py` builds the clean and messy test data.
- `evaluate.py` plants errors and measures how many are caught.
- `test_checkkro.py` is the automated test suite.
- `BuildIt.ipynb` is the notebook the project was built in, step by step.

## Built with

Python, pandas, NumPy, Streamlit and Altair.

## Author

Disha Jaiswal, data analyst.
