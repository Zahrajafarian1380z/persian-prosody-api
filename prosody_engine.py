from difflib import SequenceMatcher
import json
from pathlib import Path
import re

BASE_DIR = Path(__file__).resolve().parent
METERS_PATH = BASE_DIR / "meters.json"
GANJOOR_INDEX_PATH = BASE_DIR / "ganjoor_meters_index.json"

DIACRITICS = re.compile(r"[\u064B-\u065F\u0670]")
LONG_VOWELS = set("اآووی")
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
    line = re.sub(r"[….\-_=*!؟?،,:;«»\"'()\[\]]+", " ", line)
    return re.sub(r"\s+", " ", line).strip()


def syllabify_line(line: str) -> list[str]:
    clean = normalize_fa(line)
    tokens = clean.split()
    syls: list[str] = []

    for tok in tokens:
        if len(tok) <= 2:
            syls.append("-")
            continue
        i = 0
        while i < len(tok):
            ch = tok[i]
            if ch in LONG_VOWELS:
                syls.append("-")
                i += 1
            elif ch in CONSONANTS:
                if i + 1 < len(tok) and tok[i + 1] in LONG_VOWELS:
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


def _align_score(syls: list[str], target: list[str]) -> float:
    if not syls or not target:
        return 0.0
    compare_len = min(len(syls), len(target))
    matches = 0
    for i in range(compare_len):
        if syls[i] == target[i]:
            matches += 1
        elif i == compare_len - 1:
            # اختیار شاعری در هجای پایانی
            matches += 0.7
    length_penalty = abs(len(syls) - len(target)) * 0.04
    raw = (matches / max(len(syls), len(target))) - length_penalty
    return max(0.0, min(1.0, raw))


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
                "note": "برچسب‌های وزن در گنجور ممکن است ناقص یا تقریبی باشند.",
            })
    scored.sort(key=lambda x: (x["similarity"], len(x["poets"])), reverse=True)
    return scored[:top_k]


def analyze_poem(text: str) -> dict:
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not raw_lines:
        return {
            "meter": "",
            "bahr": "",
            "feet": [],
            "expected_pattern": [],
            "confidence": 0.0,
            "matched_in_core": False,
            "lines": [],
            "ganjoor_fallback": [],
        }

    line_syls = [(ln, syllabify_line(ln)) for ln in raw_lines]

    best_name = ""
    best_bahr = ""
    best_feet: list[str] = []
    best_target: list[str] = []
    best_score = -1.0

    for name, info in METERS.items():
        target = " ".join(info["pattern"]).split()
        avg = sum(_align_score(syls, target) for _, syls in line_syls) / len(line_syls)
        if avg > best_score:
            best_score = avg
            best_name = name
            best_bahr = info.get("bahr", "")
            best_feet = info.get("feet", [])
            best_target = target

    matched_in_core = best_score >= 0.70
    lines_out = []

    for idx, (orig, syls) in enumerate(line_syls, start=1):
        issues = []
        warnings = []
        target_len = len(best_target)
        syl_len = len(syls)
        diff = syl_len - target_len

        # اختلاف طول شدید را فقط در صورت زیاد بودن به عنوان نیاز به بازبینی ثبت کن
        if abs(diff) >= 4:
            issues.append({
                "kind": "length_diff",
                "position": min(syl_len, target_len) + 1,
                "expected": "∅" if diff > 0 else "هجا",
                "actual": "اضافه" if diff > 0 else "کمبود",
                "message": "طول این مصرع نسبت به الگوی مرجع فاصلهٔ قابل‌توجهی دارد.",
            })
        elif 1 <= abs(diff) <= 3:
            warnings.append({
                "kind": "poetic_length",
                "message": "کمی کشیدگی یا مکث بیانی نسبت به الگوی مرجع دارد (می‌تواند اختیار شاعری باشد).",
            })

        limit = min(syl_len, target_len)
        for i in range(limit):
            if syls[i] != best_target[i]:
                if i >= limit - 2:
                    warnings.append({
                        "kind": "poetic_ending",
                        "position": i + 1,
                        "message": "در بخش پایانی مصرع، کشش یا تکیه با الگوی کتابی کمی متفاوت است (اختیار شاعری محتمل).",
                    })
                else:
                    issues.append({
                        "kind": "mid_mismatch",
                        "position": i + 1,
                        "expected": best_target[i],
                        "actual": syls[i],
                        "message": f"در میانهٔ مصرع (حدود هجای {i + 1}) ضرب‌آهنگ با الگوی مرجع ناهماهنگ است.",
                    })

        if issues:
            status = "needs_review"
        elif warnings:
            status = "poetic_license"
        else:
            status = "ok"

        lines_out.append({
            "line_number": idx,
            "text": orig,
            "syllables": syls,
            "status": status,
            "issues": issues,
            "warnings": warnings,
        })

    fallback = [] if matched_in_core else find_ganjoor_poets(best_name or raw_lines[0])

    return {
        "meter": best_name,
        "bahr": best_bahr,
        "feet": best_feet,
        "expected_pattern": best_target,
        "confidence": round(max(best_score, 0.0), 2),
        "matched_in_core": matched_in_core,
        "lines": lines_out,
        "ganjoor_fallback": fallback,
    }
