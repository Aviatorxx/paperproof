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
    process = subprocess.run(args, capture_output=True, check=False)
    result = json.loads(process.stdout)
    if process.returncode:
        assert result["status"] == "error", (source, process.stderr)
    else:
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


def audit_candidates(name, result, labels):
    flat = {c["id"]: c for c in result["candidates"]}
    assert set(flat) == set(labels["same_claim"] + labels["wrong_scope"] + labels["unresolved"]), name
    assert {i for i, c in flat.items() if c["status"] == "needs_review"} == set(labels["flagged"]), name
    scopes = {g["id"]: g["options"] for g in result["scope_groups"]}
    assert set(scopes) == set(labels["scope_groups"]), name
    selected_options = []
    for identifier, options in scopes.items():
        by_id = {c["id"]: c for c in options}
        review = labels["scope_groups"][identifier]
        assert set(by_id) == set(review["same_claim"] + review["other_scope"] + review.get("unresolved", [])), (name, identifier)
        selected_options.extend(by_id[i] for i in review["same_claim"])
    return [flat[i] for i in labels["same_claim"]], selected_options


def locate_reference(pair, matches):
    left = pair.get("left_value", pair.get("value"))
    right = pair.get("right_value", pair.get("value"))
    return any(near(c[a]["value"], pair["left"], left) and near(c[b]["value"], pair["right"], right)
               for c in matches for a, b in (("left", "right"), ("right", "left")))


def audit_suite(root, work, gold_file, audits, commands):
    work.mkdir(parents=True, exist_ok=True)
    gold = json.loads((root / gold_file).read_text(encoding="utf-8"))["papers"]
    for name, paper in gold.items():
        source = work / f"{name}.pdf"
        fetch(paper["url"], paper["sha256"], source)
        for command, alias in commands:
            result = discover(command, source)
            version = alias or result["tool_version"]
            labels = audits[version][name]
            if result["status"] == "error":
                assert result["error"]["code"] == labels.get("scan_error"), (name, version, result["error"])
                print(f"{name} {version}: scan failed ({labels['scan_error']}); 0/{len(paper['pairs'])} references")
                continue
            assert "scan_error" not in labels, (name, version)
            direct, selected_options = audit_candidates(name, result, labels)
            options = [option for group in result.get("scope_groups", []) for option in group["options"]]
            missed = [index for index, pair in enumerate(paper["pairs"], 1)
                      if not locate_reference(pair, direct + selected_options)]
            assert missed == labels["missed"], (name, version, missed)
            for index in missed:
                print(f"  missed: {paper['pairs'][index - 1]['claim']}")
            negative_hits = [index for index, pair in enumerate(paper.get("different_scope", ()), 1)
                             if locate_reference(pair, result["candidates"] + options)]
            assert negative_hits == labels.get("negative_controls_hit", []), (name, version, negative_hits)
            found = len(paper["pairs"]) - len(missed)
            other = sum(len(group["other_scope"]) for group in labels["scope_groups"].values())
            print(f"{name} {version}: {found}/{len(paper['pairs'])} references; "
                  f"{len(labels['wrong_scope'])} flat false alarms; "
                  f"{len(labels['flagged'])} flagged flat pairs; {len(labels['scope_groups'])} groups, "
                  f"{len(options)} options ({other} wrong scope); {len(negative_hits)} negative controls emitted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workdir", type=Path)
    parser.add_argument("--baseline", help="optional path to the separately installed v0.11.0 executable")
    parser.add_argument("--initial", help="optional path to the executable built at the first frozen commit ca33bda")
    args = parser.parse_args()
    work = args.workdir.resolve()
    root = Path(__file__).resolve().parent
    subprocess.run([sys.executable, str(root.parent / "consistency" / "run.py"), str(work / "reference")], check=True)
    livebench = work / "reference" / "livebench-v1.pdf"
    fetch("https://arxiv.org/pdf/2406.19314v1",
          "01a8592099e0fff9e63ddecf8659375b9aa0488fbbb07684f6f8390213e3230a", livebench)
    original = json.loads((root / "audit-v0.7.0.json").read_text(encoding="utf-8"))
    previous = json.loads((root / "audit-v0.9.0.json").read_text(encoding="utf-8"))["0.9.0"]
    latest = json.loads((root / "audit-v0.10.0.json").read_text(encoding="utf-8"))
    prior = json.loads((root / "audit-v0.11.0.json").read_text(encoding="utf-8"))
    audits = json.loads((root / "audit-v0.12.0.json").read_text(encoding="utf-8"))
    carry = {**previous, **latest["0.10.0"], **prior["0.11.0"]}
    audits["0.11.0"] = {**carry, **audits["0.11.0"]}
    audits["0.12.0"] = {**carry, **audits["0.12.0"]}
    audits["first_frozen_candidate"] = latest["first_frozen_candidate"]
    totals = [lookup(work, name, audits["0.12.0"][name]) for name in original]
    print(f"Recovered {sum(matches for matches, _ in totals)}/{sum(total for _, total in totals)} manually linked pairs.")
    commands = [("paperproof", None)]
    if args.baseline:
        commands.append((args.baseline, None))
    for folder, gold in (("prior-blind", "holdout-gold.json"), ("round-1", "blind-v0.8.0-gold.json"),
                         ("round-2", "confirmation-v0.8.0-gold.json"),
                         ("final-blind", "transfer-v0.8.0-gold.json"),
                         ("v09-blind", "blind-v0.9.0-gold.json"),
                         ("v10-blind", "blind-v0.10.0-gold.json"),
                         ("v10-transfer", "transfer-v0.10.0-gold.json"),
                         ("v11-blind", "blind-v0.11.0-gold.json"),
                         ("v11-transfer", "transfer-v0.11.0-gold.json"),
                         ("v12-blind", "blind-v0.12.0-gold.json"),
                         ("v12-transfer", "transfer-v0.12.0-gold.json")):
        initial = [(args.initial, "first_frozen_candidate")] if args.initial and folder == "v10-blind" else []
        audit_suite(root, work / folder, gold, audits, commands + initial)


if __name__ == "__main__":
    main()
