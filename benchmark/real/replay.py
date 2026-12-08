"""Replay the four arXiv pairs and the separately labelled no-rules control."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
import pdfplumber
from run_benchmark import baseline_score, execute, overlap, prototype_score, read_json
from paperproof.tables import key, read_tables


HERE = Path(__file__).resolve().parent
PREPRINTS = ("2407.07895", "2406.19314", "2605.07323", "2404.05961")


def verify_controls(sources, truth):
    if not truth:
        return None
    verified = [0, 0]
    misses = []
    for side, source in enumerate(sources):
        pages = sorted({row["pages"][side] for row in truth["rows"]})
        with pdfplumber.open(HERE / source, pages=pages) as pdf:
            tables, _ = read_tables(pdf)
        table = tables.get(truth["table"])
        for row in truth["rows"]:
            cells = table.rows.get(key(row["name"]), (None, {}))[1] if table else {}
            for column, text in zip(truth["columns"], row["values"], strict=True):
                observed = cells.get(key(column))
                if observed and observed.page == row["pages"][side] and observed.text == text:
                    verified[side] += 1
                else:
                    misses.append(dict(version=side + 1, row=row["name"], column=column,
                                       observed=observed.text if observed else None))
    return dict(expected=len(truth["rows"]) * len(truth["columns"]), verified_per_side=verified, misses=misses)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before-script", type=Path)
    parser.add_argument("--baseline-python", type=Path, default=Path(sys.executable))
    parser.add_argument("--score-only", action="store_true")
    args = parser.parse_args()
    truth = read_json(HERE / "cells.json")
    controls = read_json(HERE / "controls.json")
    audit = []
    for ident in (*PREPRINTS, "unruled-control"):
        derived = ident == "unruled-control"
        name = "2406.19314" if derived else ident
        suffix = "-unruled-control" if derived else ""
        old, new = (Path("pdfs") / f"{name}v{i}{suffix}.pdf" for i in (1, 2))
        root = HERE / "results" / ident
        baseline_output = root / "pdf-diff"
        baseline_json = baseline_output / f"{old.stem}_vs_{new.stem}.diff.json"
        if not args.score_only:
            after_script = HERE.parents[1] / "paperproof.py"
            stages = {"after": after_script}
            if args.before_script:
                stages["before"] = args.before_script.absolute()
            for stage, script in stages.items():
                execute([sys.executable, str(script), str(old), str(new), "-o", str(root / stage)], {0}, cwd=HERE)
            execute([str(args.baseline_python.absolute()), "-m", "pdfdiff", str(old), str(new),
                     "-f", "json", "-j", "1", "-o", str(baseline_output)], {0, 1}, cwd=HERE)

        audited = truth.get(name, [])
        positive = [cell for cell in audited if cell["kinds"]]
        unchanged = [cell for cell in audited if not cell["kinds"]]
        automated = {}
        for stage in ("before", "after"):
            path = root / stage / "findings.json"
            if not path.exists():
                continue
            report = read_json(path)
            actual = report["findings"]
            score = prototype_score(positive, actual)
            marks = [dict(table=x["table"], row=x["row"], column=x["column"], old=x["old"]["text"], new=x["new"]["text"])
                     for x in actual if any(all(overlap(x[side], control[side]) for side in ("old", "new"))
                                                for control in unchanged)]
            automated[stage] = dict(findings=len(actual), covered=score, unchanged_marked=marks,
                                    review_notes=len(report["warnings"]), metrics=report["metrics"])

        baseline = read_json(baseline_json)
        result = baseline_score(positive, baseline)
        result["unchanged_with_both_rectangles"] = baseline_score(unchanged, baseline)["both_sides"]
        result["pages_marked_added_or_deleted"] = baseline["page_changes"]
        # Retain positions and identifiers, without duplicating the baseline's page text excerpts.
        for page in result["pages_marked_added_or_deleted"]:
            page.pop("preview", None)
        urls = [f"https://arxiv.org/pdf/{name}v{i}" for i in (1, 2)]
        audit.append(dict(case=ident, derived=derived, sources=urls,
                          hashes={src.name: hashlib.sha256((HERE / src).read_bytes()).hexdigest() for src in (old, new)},
                          audited_changes=len(positive), audited_unchanged=len(unchanged),
                          additional_controls=verify_controls((old, new), controls.get(name)),
                          paperproof=automated, pdf_diff=result))
        print(f"{ident}: manual changed {len(positive)}, PaperProof localized "
              f"{automated['after']['covered']['localized']}, PDF_Diff both sides {result['both_sides']}", flush=True)

    (HERE / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
