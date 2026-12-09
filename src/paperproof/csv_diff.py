"""Compare explicit metrics after aligning local CSV files by primary key."""

import argparse
from collections import Counter
import csv
from decimal import Decimal, DecimalException, Inexact, MAX_EMAX, MIN_EMIN, localcontext
from html import escape
from itertools import chain
import json
from pathlib import Path
import re
import sys

from . import __version__
from .cli import PaperProofError, publish_report


SCHEMA_FILE = Path(__file__).with_name("csv-result.schema.json")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")
ROW_KINDS = ("row_added", "row_removed", "duplicate_key", "missing_key")
METRIC_KINDS = ("numeric_changed", "value_added", "value_removed", "unreadable_metric")
CHANGE_KINDS = ("row_added", "row_removed", "numeric_changed", "value_added", "value_removed")
REVIEW_KINDS = ("duplicate_key", "missing_key", "unreadable_metric")


def number(text):
    if not NUMBER.fullmatch(text):
        return None
    try:
        return Decimal(text)
    except DecimalException:
        return None


def configure(keys, metrics, tolerances, limit):
    if not keys or not metrics or not all((*keys, *metrics)):
        raise PaperProofError("invalid_config", "Specify at least one key and one metric.")
    if len(set((*keys, *metrics))) != len(keys) + len(metrics):
        raise PaperProofError("invalid_config", "Keys and metrics must be distinct column names.")
    if limit is not None and limit < 0:
        raise PaperProofError("invalid_config", "The findings limit must be non-negative.")
    if tolerances.keys() - set(metrics):
        raise PaperProofError("invalid_config", "Set tolerances only for selected metrics.")
    effective = {}
    for name in metrics:
        tolerance = number(tolerances.get(name, "0").strip())
        if tolerance is None or tolerance < 0:
            raise PaperProofError("invalid_config", f"Metric {name!r} needs a non-negative decimal tolerance.")
        effective[name] = tolerance
    return effective


def load_csv(source, keys, metrics):
    if source.suffix.lower() != ".csv":
        raise PaperProofError("invalid_input", f"Expected a CSV file: {source.name}")
    rows, missing_keys = {}, []
    count = 0
    try:
        with source.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            header = [name.strip() for name in next(reader, [])]
            if not header or not all(header) or len(set(header)) != len(header):
                raise PaperProofError("invalid_csv", f"{source.name} needs unique, non-blank column names.")
            missing_columns = [name for name in (*keys, *metrics) if name not in header]
            if missing_columns:
                raise PaperProofError("missing_columns", f"{source.name} is missing: {', '.join(missing_columns)}")
            key_indices = [header.index(name) for name in keys]
            metric_indices = [header.index(name) for name in metrics]
            while True:
                line = reader.line_num + 1
                fields = next(reader, None)
                if fields is None:
                    break
                if not fields:
                    continue
                if len(fields) != len(header):
                    raise PaperProofError("invalid_csv", f"{source.name} line {line} has the wrong number of fields.")
                count += 1
                key = tuple(fields[i] for i in key_indices)
                if not all(part.strip() for part in key):
                    missing_keys.append((key, line))
                    continue
                rows.setdefault(key, []).append((line, tuple(fields[i].strip() for i in metric_indices)))
    except FileNotFoundError as error:
        raise PaperProofError("input_not_found", f"CSV file not found: {source.name}") from error
    except (UnicodeError, csv.Error) as error:
        raise PaperProofError("invalid_csv", f"{source.name}: {error}") from error
    return rows, missing_keys, count


def exact_delta(old, new):
    if new == old:
        return Decimal(0)
    if old.is_zero():
        return new
    if new.is_zero():
        return old.copy_negate()
    lowest_exponent = min(old.as_tuple().exponent, new.as_tuple().exponent)
    precision = max(old.adjusted(), new.adjusted()) - lowest_exponent + 3
    if precision > 4096:
        raise DecimalException("change requires more than 4096 digits of precision")
    with localcontext() as context:
        context.prec = precision
        context.Emax = MAX_EMAX
        context.Emin = MIN_EMIN
        context.traps[Inexact] = True
        return new - old


def metric_difference(old, new, tolerance):
    if not old and not new:
        return "both_missing", None
    before, after = number(old), number(new)
    if (old and before is None) or (new and after is None):
        return "unreadable_metric", None
    if before is None:
        return "value_added", None
    if after is None:
        return "value_removed", None
    try:
        delta = exact_delta(before, after)
    except DecimalException:
        return "unreadable_metric", None
    if delta.is_zero():
        return "equal", None
    if delta.copy_abs() <= tolerance:
        return "within_tolerance", None
    return "numeric_changed", str(delta)


def compare_csv(old_source, new_source, keys, metrics, tolerances=None, limit=None, output=None):
    effective = configure(keys, metrics, tolerances or {}, limit)
    old_path, new_path = (Path(source).expanduser().resolve() for source in (old_source, new_source))
    try:
        old, old_missing, old_count = load_csv(old_path, keys, metrics)
        new, new_missing, new_count = load_csv(new_path, keys, metrics)
        result = compare_rows(old, new, old_missing, new_missing, keys, effective, limit)
        result.update(old=old_path.name, new=new_path.name,
                      tolerances={name: str(value) for name, value in effective.items()})
        result["metrics"].update(old_rows=old_count, new_rows=new_count)
        if output is not None:
            destination = Path(output).expanduser().resolve()
            publish_report(destination, result, lambda stage: write_report(stage, result))
        return result
    except OSError as error:
        raise PaperProofError("io_error", str(error)) from error


def compare_rows(old, new, old_missing, new_missing, keys, effective, limit):
    counts = Counter()
    findings = []

    def record(kind, key, old_lines, new_lines, **detail):
        counts[kind] += 1
        if limit is None or len(findings) < limit:
            findings.append({"kind": kind, "key": dict(zip(keys, key, strict=True)),
                             "old_lines": old_lines, "new_lines": new_lines, **detail})

    for key, line in old_missing:
        record("missing_key", key, [line], [])
    for key, line in new_missing:
        record("missing_key", key, [], [line])
    for key in chain(old, (key for key in new if key not in old)):
        before, after = old.get(key, ()), new.get(key, ())
        old_lines = [line for line, _ in before]
        new_lines = [line for line, _ in after]
        if len(before) > 1 or len(after) > 1:
            record("duplicate_key", key, old_lines, new_lines)
        elif not before:
            record("row_added", key, old_lines, new_lines)
        elif not after:
            record("row_removed", key, old_lines, new_lines)
        else:
            counts["matched_keys"] += 1
            for (metric, tolerance), left, right in zip(effective.items(), before[0][1], after[0][1], strict=True):
                kind, delta = metric_difference(left, right, tolerance)
                if kind in METRIC_KINDS:
                    record(kind, key, old_lines, new_lines, metric=metric, old_value=left, new_value=right, delta=delta)
                else:
                    counts[kind] += 1
    total_findings = sum(counts[kind] for kind in (*ROW_KINDS, *METRIC_KINDS))
    numeric_compared = sum(counts[kind] for kind in ("numeric_changed", "within_tolerance", "equal"))
    if any(counts[kind] for kind in CHANGE_KINDS):
        status = "changes_found"
    else:
        status = "no_changes_in_scope" if numeric_compared else "no_coverage"
    return {
        "schema_version": 1,
        "mode": "csv_vs_csv",
        "tool_version": __version__,
        "status": status,
        "key_columns": list(keys),
        "metric_columns": list(effective),
        "review_required": not numeric_compared or any(counts[kind] for kind in REVIEW_KINDS),
        "metrics": {**{kind: counts[kind] for kind in (*ROW_KINDS, *METRIC_KINDS, "matched_keys",
                                                      "both_missing", "within_tolerance", "equal")},
                    "numeric_compared": numeric_compared},
        "findings_total": total_findings,
        "findings_omitted": total_findings - len(findings),
        "findings": findings,
    }


LABELS = {
    "row_added": "新增行", "row_removed": "删除行", "duplicate_key": "重复主键", "missing_key": "主键缺失",
    "numeric_changed": "数值变化", "value_added": "数值填入", "value_removed": "数值清空",
    "unreadable_metric": "数值待核对",
}


def write_report(stage, result):
    css = Path(__file__).with_name("report.css").read_text(encoding="utf-8")
    cards = []
    for finding in result["findings"]:
        key = escape(" / ".join(f"{name}={value or '（空）'}" for name, value in finding["key"].items()))
        name = escape(finding.get("metric", ""))
        values = ""
        if name:
            before = escape(finding["old_value"] or "（空）")
            after = escape(finding["new_value"] or "（空）")
            values = f'<p class="caption"><code>{name}</code> · <code>{before}</code> → <code>{after}</code></p>'
            if finding["delta"] is not None:
                tolerance = escape(result["tolerances"][finding["metric"]])
                delta = escape(finding["delta"])
                values += f'<p class="caption">差值 <code>{delta}</code> · 容差 <code>{tolerance}</code></p>'
        old_lines = ", ".join(map(str, finding["old_lines"])) or "—"
        new_lines = ", ".join(map(str, finding["new_lines"])) or "—"
        cards.append(f'<article class="finding"><p class="caption"><strong>{LABELS[finding["kind"]]}</strong> · {key}</p>'
                     f'{values}<p class="caption">旧文件行号 {old_lines} · 新文件行号 {new_lines}</p></article>')
    counts = " · ".join(f"{label} {result['metrics'][kind]}" for kind, label in LABELS.items())
    notes = []
    if result["review_required"]:
        notes.append("有无法核对的记录或缺少可比数值。")
    if result["findings_omitted"]:
        notes.append(f"按输出上限省略 {result['findings_omitted']} 项详情，汇总仍涵盖全部记录。")
    notice = "".join(f'<p class="notice">{note}</p>' for note in notes)
    (stage / "index.html").write_text(f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CSV 数据对比</title><style>{css}
.finding {{ padding-block: 8px 2px; overflow-wrap: anywhere; }}
</style></head><body><main>
<header><h1>CSV 数据对比</h1><a href="findings.json">导出 JSON</a></header>
<div class="documents"><span>旧文件 · {escape(result["old"])}</span><span>新文件 · {escape(result["new"])}</span></div>
<div class="coverage"><strong>{counts}</strong><span>已对齐 {result["metrics"]["matched_keys"]} 个主键</span></div>
{notice}<section aria-label="CSV 对比结果">{''.join(cards)}</section></main></body></html>""", encoding="utf-8")


def csv_cli(argv):
    parser = argparse.ArgumentParser(prog="paperproof compare-csv", description=__doc__)
    parser.add_argument("old_csv", type=Path, nargs="?")
    parser.add_argument("new_csv", type=Path, nargs="?")
    parser.add_argument("--key", action="append", help="primary-key column, repeat for composite keys")
    parser.add_argument("--metric", action="append", help="numeric column, repeat to compare several")
    parser.add_argument("--tolerance", action="append", default=[], metavar="METRIC=DECIMAL",
                        help="inclusive absolute tolerance for a metric, repeat as needed")
    parser.add_argument("--limit", type=int, help="maximum detail items, with full counts")
    parser.add_argument("-o", "--output", type=Path, help="write index.html and findings.json")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--json", action="store_true", help="emit JSON to stdout")
    modes.add_argument("--schema", action="store_true", help="print the JSON result schema")
    args = parser.parse_args(argv)
    if args.schema:
        if any((args.old_csv, args.new_csv, args.key, args.metric, args.tolerance, args.output)) or args.limit is not None:
            parser.error("--schema takes no inputs or comparison options")
        print(SCHEMA_FILE.read_text(encoding="utf-8"), end="")
        return 0
    if not args.old_csv or not args.new_csv:
        parser.error("provide OLD_CSV and NEW_CSV")
    try:
        tolerances = {}
        for pair in args.tolerance:
            name, separator, value = pair.rpartition("=")
            if not separator or name in tolerances:
                raise PaperProofError("invalid_config", "Each --tolerance needs one unique METRIC=DECIMAL pair.")
            tolerances[name] = value
        result = compare_csv(args.old_csv, args.new_csv, args.key, args.metric, tolerances, args.limit, args.output)
    except PaperProofError as error:
        if args.json:
            print(json.dumps({**error.result(), "mode": "csv_vs_csv"}))
        else:
            print(f"PaperProof: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result))
    else:
        print(result["status"])
        print(" · ".join(f"{kind}={result['metrics'][kind]}" for kind in (*ROW_KINDS, *METRIC_KINDS)))
        if result["review_required"]:
            print("Review required.")
        if args.output:
            print(args.output.expanduser().resolve() / "index.html")
        elif result["findings_total"]:
            print("Use --json or -o for evidence and source lines.")
    return 0
