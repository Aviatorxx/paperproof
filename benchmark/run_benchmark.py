"""Run both actual CLI tools on the shareable fixtures and score their JSON."""

import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter


HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
SIDES = ("old", "new")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def edit_key(edit):
    return (edit["table"], edit["row"], edit["column"], tuple(sorted(edit["kinds"])),
            edit["old"]["text"], edit["new"]["text"])


def overlap(observed, target, allow_fragment=False):
    if observed["page"] != target["page"]:
        return False
    x0, y0, x1, y1 = observed["bbox"]
    a0, b0, a1, b1 = target["bbox"]
    scale_x = min(a1 - a0, x1 - x0) if allow_fragment else a1 - a0
    overlap_x = min(x1, a1) - max(x0, a0)
    overlap_y = min(y1, b1) - max(y0, b0)
    return scale_x > 0 and overlap_x >= scale_x * 0.65 and overlap_y >= (b1 - b0) * 0.5


def prototype_score(expected, actual):
    by_identity = {edit_key(edit): edit for edit in expected}
    matches, located, unmatched = [], [], []
    for edit in actual:
        identity = edit_key(edit)
        match = by_identity.pop(identity, None)
        if match is None:
            unmatched.append(identity)
            continue
        matches.append(identity)
        if all(overlap(edit[side], match[side]) for side in SIDES):
            located.append(identity)
    return dict(exact=len(matches), localized=len(located), unexpected=unmatched,
                misses=list(by_identity), unlocalized=[identity for identity in matches if identity not in located])


def baseline_score(expected, result):
    coverage = []
    changes = result["changes"]
    for edit in expected:
        ids = {}
        for side in SIDES:
            ids[side] = [item["id"] for item in changes
                         if any(overlap(rect, edit[side], allow_fragment=True)
                                for rect in item[side]["rects"])]
        paired = sorted(set(ids["old"]).intersection(ids["new"]))
        coverage.append(dict(row=edit["row"], column=edit["column"], kinds=edit["kinds"],
                             old_change_ids=ids["old"], new_change_ids=ids["new"], paired_change_ids=paired))
    return dict(text_changes=len(changes), page_changes=len(result["page_changes"]),
                both_sides=sum(bool(item["old_change_ids"] and item["new_change_ids"]) for item in coverage),
                paired=sum(bool(item["paired_change_ids"]) for item in coverage), cells=coverage)


def execute(command, accepted, cwd=None):
    start = perf_counter()
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    elapsed_ms = round((perf_counter() - start) * 1000)
    if result.returncode not in accepted:
        raise RuntimeError(f"Exit code {result.returncode}: {command}\n{result.stdout}{result.stderr}")
    return elapsed_ms


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "results")
    parser.add_argument("--baseline-python", default=sys.executable)
    parser.add_argument("--baseline-commit", default="unspecified")
    args = parser.parse_args()
    executable = shutil.which(args.baseline_python)
    if not executable:
        parser.error(f"Could not find baseline Python: {args.baseline_python}")
    baseline_python = str(Path(executable).absolute())

    cases = read_json(FIXTURES / "ground_truth.json")
    summary = []
    for case in cases:
        name = case["name"]
        directory = FIXTURES / name
        old, new = (directory / filename for filename in ("author.pdf", "proof.pdf"))
        output = args.output / name
        proto_out, baseline_out = output / "paperproof", output / "pdf-diff"
        prototype_time = execute([sys.executable, str(HERE.parent / "paperproof.py"), str(old), str(new),
                                  "-o", str(proto_out)], {0})
        baseline_time = execute([baseline_python, "-m", "pdfdiff", str(old.relative_to(HERE)),
                                 str(new.relative_to(HERE)), "-f", "json,html", "-j", "1",
                                 "-o", str(baseline_out.resolve())], {0, 1}, cwd=HERE)
        prototype_json = read_json(proto_out / "findings.json")
        baseline_json = read_json(baseline_out / "author_vs_proof.diff.json")

        truth = case["expected"]
        prototype = prototype_score(truth, prototype_json["findings"])
        baseline = baseline_score(truth, baseline_json)
        summary.append(dict(case=name, description=case["description"], outside_scope=case["outside_scope"],
                            expected=len(truth), prototype=prototype, pdf_diff=baseline,
                            warnings=prototype_json["warnings"],
                            sha256={side: hashlib.sha256(source.read_bytes()).hexdigest()
                                    for side, source in zip(SIDES, (old, new), strict=True)},
                            elapsed_ms=dict(prototype=prototype_time, pdf_diff=baseline_time)))
        print(f"{name}: expected={len(truth)}  prototype={prototype['exact']}/{prototype['localized']}"
              f"  PDF_Diff={baseline['both_sides']}/{baseline['paired']}  raw={baseline['text_changes']}"
              f"  warnings={len(prototype_json['warnings'])}")

    baseline_version = subprocess.check_output([baseline_python, "-m", "pdfdiff", "--version"], text=True).strip()
    binding_version = subprocess.check_output([baseline_python, "-c", "import pymupdf; print(pymupdf.VersionBind)"],
                                              text=True).strip()
    result = dict(pdf_diff_commit=args.baseline_commit, pdf_diff_version=baseline_version,
                  pymupdf=binding_version, python=sys.version.split()[0], pdfplumber=version("pdfplumber"), cases=summary)
    (args.output / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # The stress fixture is expected to stop with a warning. Every in-scope
    # fixture must fully match the key, including a zero-change control.
    for row in summary:
        score = row["prototype"]
        if row["outside_scope"]:
            if not row["warnings"] or score["unexpected"]:
                raise SystemExit(f"Stress-case review boundary failed: {row['case']}")
        elif score["localized"] != row["expected"] or score["unexpected"] or row["warnings"]:
            raise SystemExit(f"Prototype regression: {row['case']}")


if __name__ == "__main__":
    main()
