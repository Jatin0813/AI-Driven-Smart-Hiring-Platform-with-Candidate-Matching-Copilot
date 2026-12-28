"""Measure resume extraction against a human-labelled JSONL dataset.

The script prints aggregate metrics only; it never prints candidate values.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

from app.services.resume_parser import extract_resume_text, parse_candidate_profile

EXACT_FIELDS = ("name", "email", "phone")
TEXT_FIELDS = ("education", "experience")


def normalized(value: object) -> str:
    return " ".join(str(value or "").casefold().split())


def tokens(value: object) -> set[str]:
    return set(re.findall(r"[a-z0-9+#.]+", normalized(value)))


def f1_counts(expected: set[str], actual: set[str]) -> tuple[int, int, int]:
    return len(expected & actual), len(actual - expected), len(expected - actual)


def score_dataset(labels_path: Path, resumes_dir: Path | None) -> dict:
    rows = []
    for line_number, line in enumerate(labels_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            row = json.loads(line)
            relative_path = Path(row["resume"])
            expected = row["expected"]
            if not isinstance(expected, dict):
                raise ValueError("expected must be an object")
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid label at line {line_number}: {exc}") from exc
        source_path = (resumes_dir / relative_path) if resumes_dir else (labels_path.parent / relative_path)
        try:
            text = extract_resume_text(source_path.read_bytes(), source_path.name)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Could not read resume for label row {line_number}: {exc}") from exc
        extracted = parse_candidate_profile(text).model_dump()
        rows.append((expected, extracted))
    if not rows:
        raise ValueError("The labels file contains no data rows.")

    exact = {field: {"correct": 0, "total": 0} for field in EXACT_FIELDS}
    field_presence = {field: {"found": 0, "total": 0} for field in (*EXACT_FIELDS, *TEXT_FIELDS, "skills")}
    text_counts = {field: [0, 0, 0] for field in TEXT_FIELDS}
    skill_counts = [0, 0, 0]
    year_errors = []
    year_rows = 0
    for expected, extracted in rows:
        for field in EXACT_FIELDS:
            if field in expected:
                wanted = normalized(expected[field])
                got = normalized(extracted.get(field))
                exact[field]["correct"] += int(wanted == got)
                exact[field]["total"] += 1
                field_presence[field]["total"] += 1
                field_presence[field]["found"] += int(bool(got))
        for field in TEXT_FIELDS:
            if field in expected:
                wanted, got = tokens(expected[field]), tokens(extracted.get(field))
                counts = f1_counts(wanted, got)
                text_counts[field] = [a + b for a, b in zip(text_counts[field], counts)]
                field_presence[field]["total"] += 1
                field_presence[field]["found"] += int(bool(got))
        if "skills" in expected:
            wanted = {normalized(item) for item in (expected["skills"] if isinstance(expected["skills"], list) else str(expected["skills"]).split(",")) if normalized(item)}
            actual = {normalized(item) for item in (extracted.get("skills") or []) if normalized(item)}
            skill_counts = [a + b for a, b in zip(skill_counts, f1_counts(wanted, actual))]
            field_presence["skills"]["total"] += 1
            field_presence["skills"]["found"] += int(bool(actual))
        if "experience_years" in expected and expected["experience_years"] is not None:
            year_rows += 1
            got_years = extracted.get("experience_years")
            if got_years is not None:
                year_errors.append(abs(float(expected["experience_years"]) - float(got_years)))

    def precision_recall_f1(counts: list[int]) -> dict:
        true_positive, false_positive, false_negative = counts
        precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
        recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
        return {"precision": round(precision, 4), "recall": round(recall, 4),
                "f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0}

    return {
        "labelled_resumes": len(rows),
        "contact_exact_match": {field: {"correct": result["correct"], "total": result["total"],
                                         "accuracy": round(result["correct"] / result["total"], 4) if result["total"] else None}
                                for field, result in exact.items()},
        "text_token_overlap": {field: precision_recall_f1(counts) for field, counts in text_counts.items()},
        "skills": precision_recall_f1(skill_counts),
        "field_presence": {field: {"found": item["found"], "labelled": item["total"],
                                   "rate": round(item["found"] / item["total"], 4) if item["total"] else None}
                           for field, item in field_presence.items()},
        "experience_years": {"labelled": year_rows, "compared": len(year_errors),
                             "mean_absolute_error": round(statistics.mean(year_errors), 3) if year_errors else None},
        "note": "Metrics apply only to this labelled dataset. Field presence is not extraction accuracy.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", required=True, type=Path, help="UTF-8 JSON Lines file with human-corrected values")
    parser.add_argument("--resumes-dir", type=Path, help="Directory containing resume paths in the label file; default is next to labels")
    args = parser.parse_args()
    try:
        result = score_dataset(args.labels, args.resumes_dir)
    except (OSError, ValueError) as exc:
        print(f"Evaluation failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
