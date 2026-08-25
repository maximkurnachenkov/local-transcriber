"""Сравнивает GigaAM v3 RNNT с эталонной ручной расшифровкой."""
from __future__ import annotations

import argparse, json, shutil, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.benchmark import save_report, score
from src.logging_setup import configure_logging
from src.transcription import transcribe_file

# Зафиксированные результаты до нового алгоритма. Они остаются в каждом
# отчёте, чтобы новый запуск был виден рядом с фактическим baseline.
HISTORICAL_RUNS = [
    {
        "profile": "previous-rnnt-no-overlap",
        "model_id": "v3_rnnt",
        "chunk_size": 25,
        "overlap": 0,
        "wer": 0.0782,
        "substitution": 15,
        "deletion": 6,
        "insertion": 17,
        "note": "Historical baseline supplied before timestamp-aware stitching.",
    },
    {
        "profile": "current-rnnt-overlap-2s-simple-stitch",
        "model_id": "v3_rnnt",
        "chunk_size": 20,
        "overlap": 2,
        "wer": 0.0802,
        "substitution": 14,
        "deletion": 4,
        "insertion": 21,
        "note": "Historical baseline supplied before fuzzy timestamp-aware stitching.",
    },
]


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser()
    parser.add_argument("audio", type=Path)
    parser.add_argument("gold", type=Path)
    parser.add_argument("--output", type=Path, default=Path("benchmark-results"))
    parser.add_argument("--terms", type=Path, default=Path("benchmark/domain_terms.json"))
    args = parser.parse_args()
    gold = args.gold.read_text(encoding="utf-8-sig")
    terms = json.loads(args.terms.read_text(encoding="utf-8"))
    started = time.monotonic()
    result = transcribe_file(args.audio, lambda: False, lambda _text, _fraction: None, True)
    args.output.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(result, args.output / "gigaam-v3-rnnt.txt")
    metrics = score(gold, result.read_text(encoding="utf-8-sig"), terms)
    runs = [*HISTORICAL_RUNS, {"profile": "gigaam-v3-rnnt-improved-stitching", "model_id": "v3_rnnt", "model_revision": None,
             "chunk_size": 20, "overlap": 2, "stitching": "timestamp-aware fuzzy alignment",
             "runtime_seconds": round(time.monotonic() - started, 2), **metrics}]
    save_report({"gold": str(args.gold), "audio": str(args.audio), "runs": runs}, args.output)


if __name__ == "__main__": main()
