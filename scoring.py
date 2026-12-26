PENALTY = {"high": 12, "medium": 5, "low": 1}
LOW_CAP = 10                              # many small notes can never outweigh one real problem
NO_PENALTY = {"structural_missing", "expected_negatives"}       # blanks that follow a rule are by design, not errors
SAFE_MIN = 85
CAUTION_MIN = 60
BLOCKED_MAX = SAFE_MIN - 1                # with a serious issue, the score cannot reach "safe"


def explain(findings):
    """Every number behind the score, so the app can show exactly how it was reached."""
    counted = [f for f in findings if f.check not in NO_PENALTY]
    counts = {s: sum(f.severity == s for f in counted) for s in PENALTY}
    lost = {s: counts[s] * PENALTY[s] for s in PENALTY}
    lost["low"] = min(lost["low"], LOW_CAP)
    raw = max(100 - sum(lost.values()), 0)
    blocked = any(f.severity == "high" for f in findings)
    score = min(raw, BLOCKED_MAX) if blocked else raw
    return {"counts": counts, "lost": lost, "raw": raw, "score": score,
            "capped": blocked and raw > BLOCKED_MAX, "ignored": len(findings) - len(counted)}


def trust_score(findings):
    return explain(findings)["score"]


def verdict(score, findings=None):
    """The verdict is read from the score alone, so the two can never disagree."""
    if score >= SAFE_MIN:
        return "SAFE TO ANALYZE"
    if score >= CAUTION_MIN:
        return "USE WITH CAUTION"
    return "DO NOT USE UNTIL FIXED"
