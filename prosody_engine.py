from difflib import SequenceMatcher
import json
from pathlib import Path
import re

BASE_DIR = Path(__file__).resolve().parent
METERS_PATH = BASE_DIR / "meters.json"
GANJOOR_INDEX_PATH = BASE_DIR / "ganjoor_meters_index.json"

DIACRITICS = re.compile(r"[\u064B-\u065F\u0670]")
VOWELS_LONG = set("اآووی")
CONSONANTS = set("ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی")

with METERS_PATH.open("r", encoding="utf-8") as f:
    METERS: dict[str, dict] = json.load(f)

if GANJOOR_INDEX_PATH.exists():
    with GANJOOR_INDEX_PATH.open("r", encoding="utf-8") as f:
        GANJOOR_INDEX: dict[str, list[dict]] = json.load(f)
else:
    GANJOOR_INDEX = {}


def normalize_fa(line: str) -> str:
    line = line.replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    line = DIACRITICS.sub("", line)
    line = re.sub(r"[^\w\s\u0600-\u06FF]", "", line)
    return re.sub(r"\s+", " ", line).strip()


def syllabify_line(line: str) -> list[str]:
    """تقطیع هجایی پایه به صورت لیست U (کوتاه) و - (بلند)."""
    clean = normalize_fa(line)
    tokens = clean.split()
    syls: list[str] = []

    for tok in tokens:
        if len(tok) <= 2:
            syls.append("-")
        else:
            i = 0
            while i < len(tok):
                ch = tok[i]
                if ch in VOWELS_LONG:
                    syls.append("-")
                    i += 1
                elif ch in CONSONANTS:
                    if i + 1 < len(tok) and tok[i + 1] in VOWELS_LONG:
                        syls.append("-")
                        i += 2
                    elif i + 1 < len(tok) and tok[i + 1] in CONSONANTS:
                        syls.append("-")
                        i += 2
                    else:
                        syls.append("U")
                        i += 1
                else:
                    i += 1
    return syls or ["U"]


def find_ganjoor_poets(query_label: str, top_k: int = 3) -> list[dict]:
    if not GANJOOR_INDEX:
        return []
    scored = []
    for meter_name, poets in GANJOOR_INDEX.items():
        score = SequenceMatcher(None, query_label, meter_name).ratio()
        if score >= 0.25:
            scored.append({
                "ganjoor_meter": meter_name,
                "similarity": round(score, 2),
                "poets": poets[:8],
                "note": "برچسب‌های وزن در گنجور ممکن است ناقص یا تقریبی باشند."
            })
    scored.sort(key=lambda x: (x["similarity"], len(x["poets"])), reverse=True)
    return scored[:top_k]


def analyze_poem(text: str) -> dict:
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not raw_lines:
        return {
            "meter": "",
            "bahr": "",
            "confidence": 0.0,
            "matched_in_core": False,
            "lines": [],
            "ganjoor_fallback": []
        }

    line_syls = [(ln, syllabify_line(ln)) for ln in raw_lines]

    best_name = ""
    best_bahr = ""
    best_target: list[str] = []
    best_score = -1.0

    for name, info in METERS.items():
        target = " ".join(info["pattern"]).split()
        scores = []
        for _, syls in line_syls:
            matches = sum(1 for a, t in zip(syls, target) if a == t)
            scores.append(matches / max(len(syls), len(target)))
        avg = sum(scores) / len(scores)
        if avg > best_score:
            best_score = avg
            best_name = name
            best_bahr = info.get("bahr", "")
            best_target = target

    matched_in_core = best_score >= 0.72
    lines_out = []

    for idx, (orig, syls) in enumerate(line_syls, start=1):
        issues = []
        max_len = max(len(syls), len(best_target))
        for i in range(max_len):
            actual = syls[i] if i < len(syls) else "∅"
            expected = best_target[i] if i < len(best_target) else "∅"
            if actual != expected:
                issues.append({
                    "position": i + 1,
                    "expected": expected,
                    "actual": actual,
                    "message": f"هجای {i + 1}: انتظار «{expected}» بود، «{actual}» دیده شد."
                })
        lines_out.append({
            "line_number": idx,
            "text": orig,
            "syllables": syls,
            "issues": issues,
            "status": "ok" if not issues else "mismatch"
        })

    fallback = [] if matched_in_core else find_ganjoor_poets(best_name or raw_lines[0])

    return {
        "meter": best_name,
        "bahr": best_bahr,
        "confidence": round(max(best_score, 0.0), 2),
        "matched_in_core": matched_in_core,
        "lines": lines_out,
        "ganjoor_fallback": fallback
    }
