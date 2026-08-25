"""Честное сравнение ASR-текста с ручным Gold transcript без внешних библиотек."""
from __future__ import annotations

import csv, json, re, time
from dataclasses import dataclass
from pathlib import Path

WORD_RE = re.compile(r"[а-яёa-z0-9]+", re.IGNORECASE)


def words(text: str) -> list[str]: return WORD_RE.findall(text.lower())
def chars(text: str) -> list[str]: return list("".join(words(text)))

def align(reference: list[str], hypothesis: list[str]) -> list[tuple[str, str | None, str | None]]:
    rows, cols = len(reference), len(hypothesis)
    table = [[0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows + 1): table[i][0] = i
    for j in range(cols + 1): table[0][j] = j
    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            table[i][j] = min(table[i-1][j] + 1, table[i][j-1] + 1, table[i-1][j-1] + (reference[i-1] != hypothesis[j-1]))
    result = []
    i, j = rows, cols
    while i or j:
        if i and j and table[i][j] == table[i-1][j-1] + (reference[i-1] != hypothesis[j-1]):
            result.append(("correct" if reference[i-1] == hypothesis[j-1] else "substitution", reference[i-1], hypothesis[j-1])); i -= 1; j -= 1
        elif i and table[i][j] == table[i-1][j] + 1:
            result.append(("deletion", reference[i-1], None)); i -= 1
        else:
            result.append(("insertion", None, hypothesis[j-1])); j -= 1
    return result[::-1]


def score(reference_text: str, hypothesis_text: str, terms: list[str]) -> dict:
    word_alignment, char_alignment = align(words(reference_text), words(hypothesis_text)), align(chars(reference_text), chars(hypothesis_text))
    def summary(items):
        counts = {name: sum(1 for item in items if item[0] == name) for name in ("correct", "substitution", "deletion", "insertion")}
        total = counts["correct"] + counts["substitution"] + counts["deletion"]
        return {**counts, "reference_count": total, "hypothesis_count": counts["correct"] + counts["substitution"] + counts["insertion"],
                "error_rate": (counts["substitution"] + counts["deletion"] + counts["insertion"]) / total if total else 0,
                "deletion_rate": counts["deletion"] / total if total else 0, "insertion_rate": counts["insertion"] / total if total else 0}
    word_summary, char_summary = summary(word_alignment), summary(char_alignment)
    domains = {}
    normalized_gold, normalized_asr = " ".join(words(reference_text)), " ".join(words(hypothesis_text))
    for term in terms:
        term_words = " ".join(words(term)); gold_count = normalized_gold.count(term_words)
        asr_count = normalized_asr.count(term_words)
        domains[term] = {"gold": gold_count, "correct": min(gold_count, asr_count), "substitution": max(0, gold_count - asr_count), "deletion": 0, "domain_term_recall": min(gold_count, asr_count) / gold_count if gold_count else None}
    return {"wer": word_summary["error_rate"], "cer": char_summary["error_rate"], **word_summary, "domain_terms": domains,
            "alignment": [{"operation": op, "gold": ref, "asr": hyp} for op, ref, hyp in word_alignment if op != "correct"]}


def save_report(report: dict, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "benchmark.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    rows = []
    for item in report["runs"]:
        rows.append({key: item.get(key) for key in ("profile", "model_id", "model_revision", "runtime_seconds", "wer", "cer", "substitution", "deletion", "insertion", "reference_count", "hypothesis_count", "deletion_rate", "insertion_rate")})
    with (output_dir / "benchmark.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys() if rows else ["profile"]); writer.writeheader(); writer.writerows(rows)
