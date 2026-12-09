"""Reproduce the candidate audit using earlier hand-verified PDF locations."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from urllib.request import urlretrieve


def location_overlaps(a, b):
    if a["page"] != b["page"]:
        return False
    x0, top, x1, bottom = a["bbox"]
    left, y0, right, y1 = b["bbox"]
    return min(x1, right) > max(x0, left) and min(bottom, y1) > max(top, y0)


def same_locations(candidate, reference):
    for sides in (("left", "right"), ("right", "left")):
        if all(candidate[s]["role"] == reference[t]["role"]
               and location_overlaps(candidate[s]["value"], reference[t]["value"])
               for s, t in zip(("left", "right"), sides, strict=True)):
            return True
    return False


def lookup(work, name, audited):
    source = work / "reference" / f"{name}.pdf"
    result = json.loads(subprocess.check_output(["paperproof", "discover-links", str(source),
                                                  "--json", "--limit", "500", "-o", str(work / name)]))
    by_id = {item["id"]: item for item in result["candidates"]}
    expected = set().union(*audited.values())
    assert set(by_id) == expected, (name, sorted(set(by_id) ^ expected))
    assert not result["candidates_omitted"], name
    for candidate_id in audited["wrong_scope"] + audited["qualified"]:
        assert by_id[candidate_id]["status"] == "needs_review", (name, candidate_id)
    reference = work / "reference" / name / "findings.json"
    matches, total = 0, 0
    if reference.is_file():
        points = [item for item in json.loads(reference.read_text(encoding="utf-8"))["checks"]
                  if item["status"] == "match"]
        total = len(points)
        for item in points:
            if any(same_locations(by_id[identifier], item) for identifier in audited["same_claim"]):
                matches += 1
            else:
                print(f"  missed: {name} / {item['id']}")
    selected = audited["same_claim"] + audited["qualified"]
    if selected:
        args = ["paperproof", "check-candidates", str(source), "--json"]
        for candidate_id in selected:
            args.extend(["--id", candidate_id])
        checks = json.loads(subprocess.check_output(args))["checks"]
        for item in checks:
            if any(item["id"].endswith(identifier) for identifier in audited["qualified"]):
                assert item["status"] == "needs_review", item
            else:
                assert item["status"] == "match", item
    print(f"{name}: {len(by_id)} candidates, {len(audited['same_claim'])} same claim, "
          f"{len(audited['wrong_scope'])} wrong scope, {len(audited['qualified'])} qualified, "
          f"{matches}/{total} reference pairs")
    return matches, total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workdir", type=Path)
    work = parser.parse_args().workdir.resolve()
    root = Path(__file__).resolve().parent
    subprocess.run([sys.executable, str(root.parent / "consistency" / "run.py"), str(work / "reference")], check=True)
    livebench = work / "reference" / "livebench-v1.pdf"
    if not livebench.is_file():
        urlretrieve("https://arxiv.org/pdf/2406.19314v1", livebench)
    if sha256(livebench.read_bytes()).hexdigest() != "01a8592099e0fff9e63ddecf8659375b9aa0488fbbb07684f6f8390213e3230a":
        raise SystemExit("LiveBench PDF hash differs")
    audit = json.loads((root / "audit.json").read_text(encoding="utf-8"))
    totals = [lookup(work, name, classification) for name, classification in audit.items()]
    print(f"Recovered {sum(matches for matches, _ in totals)}/{sum(total for _, total in totals)} manually linked pairs.")


if __name__ == "__main__":
    main()
