"""Reproduce the statistical claim checks with pinned public inputs."""

import argparse
import csv
from decimal import Decimal, ROUND_HALF_UP, localcontext
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.request import urlretrieve
import xml.etree.ElementTree as ET
from zipfile import ZipFile


INPUTS = {
    "aacl-227.pdf": (
        "https://aclanthology.org/2026.aacl-long.227.pdf",
        "cdaaa2a7d22370cbfcf507d5ea4bee7bda46704acec63c2a9be39fad1e4aa424",
    ),
    "fec.pdf": (
        "https://www.fec.gov/resources/cms-content/documents/2024presgeresults.pdf",
        "c99a431e08cb779002ebecb373cee54745c3b691df2f0b322f36688364f6d823",
    ),
    "fec.xlsx": (
        "https://www.fec.gov/resources/cms-content/documents/2024presgeresults.xlsx",
        "68acdee2924d771b92a05cd950dec850b462c633c05563207ac7e206116e7366",
    ),
    "braid-journal.pdf": (
        "https://chentaolue.github.io/pub-papers/tse21_api.pdf",
        "dbe413c6427ceb050312ef22340795b8cd3a4f09759d370bed64aaa89f6a4304",
    ),
    "livebench-v1.pdf": (
        "https://arxiv.org/pdf/2406.19314v1",
        "01a8592099e0fff9e63ddecf8659375b9aa0488fbbb07684f6f8390213e3230a",
    ),
    "livebench-june.csv": (
        "https://raw.githubusercontent.com/LiveBench/LiveBench.github.io/19e766a5de4de07d672ed5bf9f0a69ceed1d39bf/public/table_2024_06_24.csv",
        "df181166a5a670a5b7678ee02f96c6896d8a88a503aec20243234b698d25a8c0",
    ),
    "livebench-categories.json": (
        "https://raw.githubusercontent.com/LiveBench/LiveBench.github.io/19e766a5de4de07d672ed5bf9f0a69ceed1d39bf/public/categories_2024_06_24.json",
        "08fa233f92ca970a786f4ab8ea09639bce4c9dcbc88565254989e0bd34d08bfa",
    ),
}


def check(target, current, decimals, operation="percentage", **options):
    return {"target": target, "operation": operation, "current": current, "decimals": decimals, **options}


def region(page, left, top, right, height, label):
    return {"page": page, "bbox": [left, top, right, top + height], "label": label}


def operand(row, numerator="numerator", denominator="denominator"):
    return {"key": [row], "numerator": numerator, "denominator": denominator}


def accuracy_case():
    # Counts and printed accuracy, transcribed from Table D2, physical page 17.
    datasets = ("GSM8K", "MATH-500", "MMLU-Pro", "MBPP-test", "MBPP-train", "HumanEval", "TriviaQA")
    totals = (1000, 500, 1000, 257, 120, 164, 1000)
    models = {
        "Qwen3-8B": ((927, 386, 665, 199, 93, 135, 619), "0.927 0.772 0.665 0.774 0.775 0.823 0.619"),
        "Llama-3.1-8B": ((823, 219, 428, 171, 85, 103, 618), "0.823 0.438 0.428 0.665 0.708 0.628 0.618"),
        "Gemma-2-9B": ((869, 230, 490, 173, 89, 93, 754), "0.869 0.460 0.490 0.673 0.742 0.567 0.754"),
    }
    records, claims, printed = [], [], []
    for model, (counts, values) in models.items():
        for dataset, hits, total, value in zip(datasets, counts, totals, values.split(), strict=True):
            row = f"{model} {dataset}"
            records.append((row, hits, total))
            claims.append(check({"table": "D2", "row": row, "column": "Accuracy"}, operand(row), 3, display="fraction"))
            printed.append((17, value))
    return records, claims, printed


def fec_case(work):
    # The published XLSX stores votes in row 53. Use its integers, never its percentage row.
    with ZipFile(work / "fec.xlsx") as archive:
        sheet = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        strings = ["".join(item.itertext()) for item in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
    row = {c.get("r")[:-2]: c.findtext("{*}v") for c in sheet.findall(".//{*}row[@r='53']/{*}c")}
    names = {c.get("r")[:-1]: strings[int(c.findtext("{*}v"))]
             for c in sheet.findall(".//{*}row[@r='1']/{*}c") if c.get("t") == "s"}
    groups = (
        ("E F G H I", (151, 261, 349, 439, 527), "0.02 0.00 0.11 0.01 0.00"),
        ("J K L M N O", (129, 207, 280, 356, 442, 525), "0.00 0.00 0.00 48.32 0.00 0.49"),
        ("P Q R S T U", (121, 201, 284, 367, 449, 532), "0.00 0.42 0.00 0.01 0.03 0.56"),
        ("V W X Y Z", (134, 231, 328, 422, 522), "0.00 0.00 0.03 49.80 0.00"),
        ("AA AB AC AD", (120, 192, 284, 401), "0.05 0.00 0.01 0.14"),
    )
    records, claims, printed = [], [], []
    for page, (columns, lefts, values) in enumerate(groups, start=2):
        top = 860 if page in (2, 6) else 846
        for column, left, value in zip(columns.split(), lefts, values.split(), strict=True):
            row_id = names[column]
            records.append((row_id, row[column], row["AE"]))
            claims.append(check(region(page, left - 1, top, left + 40, 13, row_id), operand(row_id), 2))
            printed.append((page, value))
    assert sum(int(row[1]) for row in records) == int(row["AE"])
    return records, claims, printed


def braid_case():
    # Table 4 operands are published four-decimal scores, already rounded.
    groups = {
        "BIKER (Method)": ("0.4231 0.6607 0.7747 0.5534 0.5685", "0.4401 0.6718 0.7800 0.5652 0.5808",
                           "1.70 1.11 0.52 1.18 1.23", "4.02 1.68 0.68 2.14 2.16"),
        "BIKER (Class)": ("0.5472 0.8136 0.9031 0.6753 0.6522", "0.5616 0.8173 0.9046 0.6890 0.7031",
                          "1.44 0.38 0.14 1.37 5.09", "2.62 0.46 0.16 2.03 7.81"),
        "RACK": ("0.3267 0.5133 0.6267 0.4203 0.4506", "0.3853 0.5493 0.6453 0.4630 0.4935",
                 "5.87 3.60 1.87 4.28 4.29", "17.96 7.01 2.98 10.17 9.52"),
        "NLP2API": ("0.3516 0.5323 0.6000 0.4111 0.4604", "0.3716 0.5477 0.6071 0.4336 0.4740",
                    "2.00 1.55 0.71 2.25 1.36", "5.69 2.91 1.18 5.48 2.95"),
    }
    records, claims, printed = [], [], []
    metrics = ("Hit@1", "Hit@3", "Hit@5", "MAP", "MRR")
    for group_index, (group, rows) in enumerate(groups.items()):
        for index, (metric, orig, new, points, relative) in enumerate(zip(metrics, *(r.split() for r in rows), strict=True)):
            label = f"{group} / {metric}"
            old_id, new_id = f"{label} before", f"{label} after"
            records.extend(((old_id, orig, 1), (new_id, new, 1)))
            left = (414, 442, 468, 494, 522)[index]
            for operation, observed, offset in (("percentage_points", points, 0), ("relative_change", relative, 9)):
                top = (123.2, 159.6, 196, 232.4)[group_index] + offset
                target = region(9, left, top, left + 27, 8.5, f"{label} / {operation}")
                claims.append(check(target, operand(new_id), 2, operation, baseline=operand(old_id), display="percent"))
                printed.append((9, observed))
    return records, claims, printed


def livebench_case(work):
    # All 15 Table 1 rows for the two selected categories. Keep missing models in scope.
    printed_rows = (
        ("claude-3-5-sonnet-20240620", "63.2", "56.7"), ("gpt-4o-2024-05-13", "46.4", "52.4"),
        ("gpt-4-turbo-2024-04-09", "47.1", "51.3"), ("gpt-4-1106-preview", "44.4", "51.3"),
        ("claude-3-opus-20240229", "40.1", "54.3"), ("gpt-4-0125-preview", "44.1", "54.1"),
        ("deepseek-coder-v2", "41.1", "38.3"), ("gemini-1.5-pro-api-0514", "32.8", "52.8"),
        ("gemini-1.5-flash-api-0514", "39.1", "44.0"), ("qwen2-72b-instruct", "31.8", "26.2"),
        ("mistral-large-2402", "26.8", "42.6"), ("deepseek-chat-v2", "33.5", "38.0"),
        ("claude-3-sonnet-20240229", "25.2", "44.6"), ("meta-llama-3-70b-instruct", "20.9", "42.4"),
        ("claude-3-haiku-20240307", "24.5", "41.5"),
    )
    groups = json.loads((work / "livebench-categories.json").read_text(encoding="utf-8"))
    with (work / "livebench-june.csv").open(encoding="utf-8", newline="") as stream:
        published = {r["model"]: (line, r) for line, r in enumerate(csv.DictReader(stream), start=2)}
    records, claims, printed, provenance = [], [], [], {}
    for model, *values in printed_rows:
        for category, observed in zip(("Coding", "Data Analysis"), values, strict=True):
            row_id = f"{model} / {category}"
            if model in published:
                line, cells = published[model]
                scores = [Decimal(cells[subtask]) for subtask in groups[category]]
                records.append((row_id, sum(scores), 100 * len(scores)))
                provenance[row_id] = {"source_line": line, "columns": groups[category]}
            claims.append(check({"table": "1", "row": model, "column": category}, operand(row_id), 1))
            printed.append((7, observed))
    (work / "livebench-provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    return records, claims, printed


def oracle(rule, records):
    with localcontext() as context:
        context.prec = 70
        n, d = records[rule["current"]["key"][0]]
        current = Decimal(n) / Decimal(d)
        if "baseline" in rule:
            n, d = records[rule["baseline"]["key"][0]]
            baseline = Decimal(n) / Decimal(d)
            value = current - baseline
            if rule["operation"] == "relative_change":
                value /= baseline
        else:
            value = current
        if rule.get("display") != "fraction":
            value *= 100
        return value.quantize(Decimal(1).scaleb(-rule["decimals"]), rounding=ROUND_HALF_UP)


def run_case(cli, work, name, pdf_name, case):
    records, claims, printed = case
    csv_path, rules_path = (work / f"{name}.{suffix}" for suffix in ("csv", "json"))
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("id", "numerator", "denominator"))
        writer.writerows(records)
    rules_path.write_text(json.dumps({"key_columns": ["id"], "checks": claims}, indent=2) + "\n", encoding="utf-8")
    report = work / name
    result = json.loads(subprocess.check_output([*cli, "check-stats", str(work / pdf_name), str(csv_path),
                                                 str(rules_path), "-o", str(report), "--json"]))
    lookup = {row: (n, d) for row, n, d in records}
    expected_lines = {row[0]: i for i, row in enumerate(records, start=2)}
    for rule, observed, finding in zip(claims, printed, result["checks"], strict=True):
        page, value = observed
        assert finding["pdf"] and finding["pdf"]["page"] == page, (rule, finding)
        assert Decimal(finding["pdf"]["value"]) == Decimal(value), (rule, finding)
        if rule["current"]["key"][0] not in lookup:
            assert finding["status"] == "needs_review" and finding["issues"] == ["source_key_not_found"]
            assert finding["sources"][0]["lines"] == []
            continue
        expected = oracle(rule, lookup)
        assert Decimal(finding["calculation"]["rounded"]) == expected, (rule, finding)
        assert finding["status"] == ("match" if expected == Decimal(value) else "mismatch"), (rule, finding)
        assert all(source["lines"] == [expected_lines[source["key"]["id"]]] for source in finding["sources"])
    print(name, result["metrics"])
    return result


def rounding_intervals(result):
    """Check whether BRAID departures can arise from the published input precision."""
    margin, last_digit = Decimal("0.00005"), Decimal("0.005")
    compatible = 0
    with localcontext() as context:
        context.prec = 70
        for check in result["checks"]:
            if check["status"] != "mismatch":
                continue
            current, baseline = (Decimal(s["numerator"]["value"]) for s in check["sources"])
            endpoints = ((current - margin, baseline + margin), (current + margin, baseline - margin))
            if check["operation"] == "percentage_points":
                low, high = ((after - before) * 100 for after, before in endpoints)
            else:
                low, high = ((after / before - 1) * 100 for after, before in endpoints)
            printed = Decimal(check["pdf"]["value"])
            compatible += low <= printed + last_digit and high >= printed - last_digit
    assert compatible == result["metrics"]["mismatched"]
    print("BRAID deviations compatible with four-place operands", compatible)


def controls(cli, work):
    records, claims, printed = accuracy_case()
    wrong_records = [(name, value, 256 if name == "Qwen3-8B MBPP-test" else total)
                     for name, value, total in records]
    result = run_case(cli, work, "wrong-denominator", "aacl-227.pdf", (wrong_records, claims[3:4], printed[3:4]))
    assert result["checks"][0]["calculation"]["rounded"] == "0.777" and result["metrics"]["mismatched"] == 1
    records, claims, printed = braid_case()
    crossed = [{**claims[0], "operation": "relative_change"}, {**claims[1], "operation": "percentage_points"}]
    result = run_case(cli, work, "swapped-formulas", "braid-journal.pdf", (records, crossed, printed[:2]))
    assert result["metrics"]["mismatched"] == 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="download directory for original inputs and reports")
    parser.add_argument("--cli-python", help="Python with the editable/source package installed")
    args = parser.parse_args()
    cli = [args.cli_python, "-m", "paperproof"] if args.cli_python else ["paperproof"]
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in INPUTS.items():
        path = work / name
        if not path.is_file():
            urlretrieve(url, path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"Input hash differs: {path}")
    run_case(cli, work, "accuracy", "aacl-227.pdf", accuracy_case())
    run_case(cli, work, "vote-share", "fec.pdf", fec_case(work))
    braid = run_case(cli, work, "braid", "braid-journal.pdf", braid_case())
    rounding_intervals(braid)
    run_case(cli, work, "livebench", "livebench-v1.pdf", livebench_case(work))
    controls(cli, work)


if __name__ == "__main__":
    main()
