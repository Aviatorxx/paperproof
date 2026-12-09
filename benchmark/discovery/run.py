"""Reproduce the candidate audit using earlier hand-verified PDF locations."""

import argparse
from decimal import Decimal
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


def fetch(url, digest, source):
    if not source.is_file():
        urlretrieve(url, source)
    if sha256(source.read_bytes()).hexdigest() != digest:
        raise SystemExit(f"Input hash differs: {source}")


def discover(command, source, output=None):
    args = [command, "discover-links", str(source), "--json", "--limit", "500"]
    if output is not None:
        args.extend(["-o", str(output)])
    result = json.loads(subprocess.check_output(args))
    assert not result["candidates_omitted"] and not result.get("scope_options_omitted", 0), source
    return result


def lookup(work, name, audited):
    source = work / "reference" / f"{name}.pdf"
    result = discover("paperproof", source, work / name)
    by_id = {item["id"]: item for item in result["candidates"]}
    expected = set(audited["same_claim"] + audited["wrong_scope"] + audited["unresolved"])
    assert set(by_id) == expected, (name, sorted(set(by_id) ^ expected))
    assert {identifier for identifier, c in by_id.items() if c["status"] == "needs_review"} == set(audited["flagged"])
    scopes = audited["scope_groups"]
    assert {g["id"] for g in result["scope_groups"]} == set(scopes), name
    scope_matches = []
    for group in result["scope_groups"]:
        options = {option["id"]: option for option in group["options"]}
        labels = scopes[group["id"]]
        assert set(options) == set(labels["same_claim"] + labels["other_scope"]), group
        scope_matches.extend(options[identifier] for identifier in labels["same_claim"])
    reference = work / "reference" / name / "findings.json"
    direct, grouped, total = 0, 0, 0
    if reference.is_file():
        points = [item for item in json.loads(reference.read_text(encoding="utf-8"))["checks"]
                  if item["status"] == "match"]
        total = len(points)
        for item in points:
            if any(same_locations(by_id[identifier], item) for identifier in audited["same_claim"]):
                direct += 1
            elif any(same_locations(option, item) for option in scope_matches):
                grouped += 1
            else:
                print(f"  missed: {name} / {item['id']}")
    selected = audited["same_claim"] + [option["id"] for option in scope_matches] + audited["unresolved"]
    if selected:
        args = ["paperproof", "check-candidates", str(source), "--json"]
        for candidate_id in selected:
            args.extend(["--id", candidate_id])
        checks = json.loads(subprocess.check_output(args))["checks"]
        for item in checks:
            if any(item["id"].endswith(identifier) for identifier in audited["unresolved"]):
                assert item["status"] == "needs_review", item
            else:
                assert item["status"] == "match", item
    print(f"{name}: {len(by_id)} flat candidates, {len(audited['wrong_scope'])} wrong scope, "
          f"{len(audited['flagged'])} flagged, {len(scopes)} scope groups, "
          f"{direct} direct + {grouped} grouped of {total} references")
    return direct + grouped, total


def near(candidate, point, value):
    page, x, y = point
    x0, top, x1, bottom = candidate["bbox"]
    return (candidate["page"] == page and x0 - 2 <= x <= x1 + 2 and top - 2 <= y <= bottom + 2
            and Decimal(candidate["value"]) == Decimal(value))


def holdout(root, work, baseline):
    work.mkdir(parents=True, exist_ok=True)
    gold = json.loads((root / "holdout-gold.json").read_text(encoding="utf-8"))["papers"]
    for name, paper in gold.items():
        source = work / f"{name}.pdf"
        fetch(paper["url"], paper["sha256"], source)
        for command in filter(None, ("paperproof", baseline)):
            result = discover(command, source)
            options = [option for group in result.get("scope_groups", []) for option in group["options"]]
            candidates = result["candidates"] + options
            # The recorded manual false-alarm audit was empty in both releases.
            assert not candidates, (name, result["tool_version"], candidates)
            for pair in paper["pairs"]:
                found = any(
                    near(c[a]["value"], pair["left"], pair["value"])
                    and near(c[b]["value"], pair["right"], pair["value"])
                    for c in candidates for a, b in (("left", "right"), ("right", "left"))
                )
                if not found:
                    print(f"  missed: {pair['claim']}")
            print(f"{name} {result['tool_version']}: 0/{len(paper['pairs'])} references, "
                  "0 candidates, 0 false alarms, 0 pending review")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workdir", type=Path)
    parser.add_argument("--baseline", help="optional path to the separately installed v0.6.0 executable")
    args = parser.parse_args()
    work = args.workdir.resolve()
    root = Path(__file__).resolve().parent
    subprocess.run([sys.executable, str(root.parent / "consistency" / "run.py"), str(work / "reference")], check=True)
    livebench = work / "reference" / "livebench-v1.pdf"
    fetch("https://arxiv.org/pdf/2406.19314v1",
          "01a8592099e0fff9e63ddecf8659375b9aa0488fbbb07684f6f8390213e3230a", livebench)
    audit = json.loads((root / "audit-v0.7.0.json").read_text(encoding="utf-8"))
    totals = [lookup(work, name, classification) for name, classification in audit.items()]
    print(f"Recovered {sum(matches for matches, _ in totals)}/{sum(total for _, total in totals)} manually linked pairs.")
    holdout(root, work / "holdout", args.baseline)


if __name__ == "__main__":
    main()
