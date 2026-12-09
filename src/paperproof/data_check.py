"""Check explicitly mapped PDF table cells against a CSV evidence file."""

import argparse
import csv
from dataclasses import asdict
from decimal import Decimal, DecimalException, localcontext
from html import escape
import json
from pathlib import Path
import sys

import pdfplumber
from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException

from . import __version__
from .cli import KIND_NAMES, PaperProofError, figure, input_pdf, pdf_problem, publish_report
from .tables import Cell, key, normalize_unit, read_tables, scalar


FIELDS = ("table", "row", "column", "value", "unit", "tolerance")
SCHEMA_FILE = Path(__file__).with_name("data-result.schema.json")


def read_evidence(source):
    if source.suffix.lower() != ".csv":
        raise PaperProofError("invalid_input", "Supply a UTF-8 CSV file as evidence.")
    entries, identities = [], set()
    try:
        with source.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            names = [name.strip() for name in next(reader, [])]
            if (len(set(names)) != len(names) or not set(FIELDS[:4]) <= set(names)
                    or not set(names) <= set(FIELDS)):
                raise PaperProofError("invalid_csv", "Expected columns table,row,column,value and optional unit,tolerance.")
            while True:
                line = reader.line_num + 1
                values = next(reader, None)
                if values is None:
                    break
                if not any(value.strip() for value in values):
                    continue
                if len(values) != len(names):
                    raise PaperProofError("invalid_csv", f"CSV line {line} has the wrong number of fields.")
                entry = {name: value.strip() for name, value in zip(names, values, strict=True)}
                for name in FIELDS[4:]:
                    entry.setdefault(name, "")
                position = (entry["table"].upper(), key(entry["row"]), key(entry["column"]))
                if not all(position):
                    raise PaperProofError("invalid_csv", f"CSV line {line} needs a table ID, row name, and column name.")
                if position in identities:
                    raise PaperProofError("invalid_csv", f"CSV line {line} refers to a cell already checked by another line.")
                identities.add(position)
                entries.append((line, position, entry))
    except (UnicodeError, csv.Error) as error:
        raise PaperProofError("invalid_csv", str(error)) from error
    except FileNotFoundError as error:
        raise PaperProofError("input_not_found", f"CSV file not found: {source.name}") from error
    if not entries:
        raise PaperProofError("invalid_csv", "The evidence CSV contains no rows.")
    return entries


def differences(actual, expected, tolerance):
    magnitude, negative, unit = actual
    expected_magnitude, expected_negative, expected_unit = expected
    if unit != expected_unit:
        return ["unit"]  # Compare magnitudes only in the same displayed unit.
    kinds = []
    if magnitude != expected_magnitude:
        if tolerance.is_zero():
            kinds.append("number")
        else:
            lower = min(magnitude.as_tuple().exponent, expected_magnitude.as_tuple().exponent)
            upper = max(magnitude.adjusted(), expected_magnitude.adjusted())
            precision = max(1, upper - lower + 3)
            if precision > 4096:
                raise DecimalException("difference requires excessive precision")
            with localcontext() as context:
                context.prec = precision
                if (magnitude - expected_magnitude).copy_abs() > tolerance:
                    kinds.append("number")
    if negative != expected_negative:
        kinds.append("sign")
    return kinds


def evidence_value(entry):
    parsed = scalar(entry["value"])
    if parsed is None:
        return None
    magnitude, negative, inline_unit = parsed
    unit = normalize_unit(entry["unit"])
    if inline_unit and unit and inline_unit != unit:
        return None
    return magnitude, negative, unit or inline_unit


def locate_table_cell(tables, position):
    table_id, row_id, column_id = position
    table = tables.get(table_id)
    if table is None:
        return None, "table_not_found"
    row = table.rows.get(row_id)
    column = table.columns.get(column_id)
    if row is None or column is None:
        return None, "row_or_column_not_found"
    name, unit, _ = column
    return (row[0], name, {**asdict(row[1][column_id]), "unit": unit}), ""


def check_summary(checks):
    metrics = {"requested": len(checks), "matched": sum(i["status"] == "match" for i in checks),
               "mismatched": sum(i["status"] == "mismatch" for i in checks),
               "unchecked": sum(i["status"] == "needs_review" for i in checks)}
    if metrics["mismatched"]:
        return metrics, "mismatches_found"
    if metrics["unchecked"]:
        return metrics, "partial_coverage" if metrics["matched"] else "no_coverage"
    return metrics, "matches_in_scope"


def check_cells(tables, entries):
    checks = []
    for line, (table_id, row_id, column_id), entry in entries:
        item = {"table": table_id, "row": entry["row"], "column": entry["column"],
                "csv": {"line": line, **{field: entry[field] for field in FIELDS[3:]}}, "pdf": None,
                "status": "needs_review", "reason": "", "kinds": []}
        checks.append(item)
        located, reason = locate_table_cell(tables, (table_id, row_id, column_id))
        if located is None:
            item["reason"] = reason
            continue
        row, column, printed = located
        item.update(row=row, column=column, pdf=printed)
        expected = evidence_value(entry)
        actual = scalar(printed["text"])
        if expected is None or actual is None:
            item["reason"] = "source_value_unreadable" if expected is None else "pdf_value_unreadable"
            continue
        magnitude, negative, inline_unit = actual
        heading_unit = printed["unit"]
        if inline_unit and heading_unit and inline_unit != heading_unit:
            item["reason"] = "conflicting_pdf_units"
            continue
        unit = inline_unit or heading_unit
        item["pdf"]["unit"] = unit
        tolerance_result = scalar(entry["tolerance"] or "0")
        if tolerance_result is None or tolerance_result[1] or tolerance_result[2]:
            item["reason"] = "invalid_tolerance"
            continue
        try:
            kinds = differences((magnitude, negative, unit), expected, tolerance_result[0])
        except DecimalException:
            item["reason"] = "numeric_precision_limit"
            continue
        item.update(status="mismatch" if kinds else "match", kinds=kinds)
    return checks


REASONS = {
    "table_not_found": "未找到可读取的表格", "row_or_column_not_found": "未能对齐行名或列名",
    "source_value_unreadable": "CSV 数值未填写、无法解析或单位冲突", "pdf_value_unreadable": "PDF 数值无法解析",
    "conflicting_pdf_units": "PDF 表头与格内单位冲突", "invalid_tolerance": "容差应为非负数值",
    "numeric_precision_limit": "数值精度超出范围",
}


def write_data_report(pdf, source, output, stage, result):
    css = Path(__file__).with_name("report.css").read_text(encoding="utf-8")
    rendered, cards = set(), []
    for item in result["checks"]:
        if item["status"] == "match":
            continue
        csv_info = item["csv"]
        label = escape(f"表 {item['table']} · {item['row']} / {item['column']}")
        detail = "、".join(KIND_NAMES[kind] for kind in item["kinds"]) or REASONS[item["reason"]]
        printed = item["pdf"]
        page_html = ""
        if printed:
            cell = Cell(printed["text"], printed["page"], printed["bbox"])
            page_html = figure(cell, pdf, source, "old", output, stage, rendered, label="论文 PDF")
        expected = escape(csv_info["value"] or "（空）")
        observed = escape(printed["text"] if printed and printed["text"] else "（未读取）")
        pdf_unit = escape(printed["unit"] if printed and printed["unit"] else "—")
        unit = escape(csv_info["unit"] or "—")
        tolerance = escape(csv_info["tolerance"] or "0")
        cards.append(f"""<details class="finding"{' open' if not cards else ''}><summary><span class="place">{label}</span>
<span class="values"><span title="PDF 印刷值">{observed}</span> / <span title="CSV 期望值">{expected}</span></span>
<span class="kind">{escape(detail)}</span></summary>
<div class="pages">{page_html}<div><strong>CSV · 第 {csv_info['line']} 行</strong><p>期望值 <code>{expected}</code></p>
<p>CSV 单位列 <code>{unit}</code> · 容差 <code>{tolerance}</code></p>
<p>PDF 识别单位 <code>{pdf_unit}</code></p></div></div></details>""")
    notes = ""
    if result["warnings"]:
        items = "".join(f"<li>{escape(warning)}</li>" for warning in result["warnings"])
        notes = f'<details class="notice"><summary>查看 PDF 提取提示</summary><ul>{items}</ul></details>'
    metrics = result["metrics"]
    summary = f"{metrics['matched']} 项一致 · {metrics['mismatched']} 项不一致 · {metrics['unchecked']} 项待人工核对"
    body = "".join(cards) or '<p class="empty">CSV 指定的项目均已核对一致。</p>'
    (stage / "index.html").write_text(f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>论文与数据核对</title><style>{css}</style></head><body><main>
<header><h1>论文与数据核对</h1><a href="findings.json">导出 JSON</a></header>
<div class="documents"><span>PDF · {escape(result['pdf_file'])}</span><span>CSV · {escape(result['csv_file'])}</span></div>
<div class="coverage"><strong>{summary}</strong></div>{notes}
<section aria-label="数据核对结果">{body}</section></main></body></html>""", encoding="utf-8")


def compare_pdf_data(pdf_source, csv_source, output=None):
    try:
        source = input_pdf(pdf_source)
        evidence = Path(csv_source).expanduser().resolve()
        entries = read_evidence(evidence)
        with pdfplumber.open(source) as pdf:
            tables, warnings = read_tables(pdf)
            checks = check_cells(tables, entries)
            metrics, status = check_summary(checks)
            result = {"schema_version": 1, "mode": "pdf_vs_csv", "tool_version": __version__, "status": status,
                      "pdf_file": source.name, "csv_file": evidence.name, "metrics": metrics, "checks": checks,
                      "warnings": warnings, "review_required": bool(metrics["unchecked"] or warnings)}
            if output is not None:
                destination = Path(output).expanduser().resolve()
                publish_report(destination, result, lambda stage: write_data_report(pdf, source, destination, stage, result))
            return result
    except (PSException, PdfminerException, MalformedPDFException, ValueError) as error:
        raise pdf_problem(error) from error
    except OSError as error:
        raise PaperProofError("io_error", str(error)) from error


def data_cli(command, argv):
    parser = argparse.ArgumentParser(prog=f"paperproof {command}")
    parser.add_argument("pdf", type=Path, nargs="?", help="paper PDF with numbered tables")
    template = command == "data-template"
    if template:
        parser.add_argument("--table", help="export cells for one table ID, for example 2 or S1")
    else:
        parser.add_argument("csv", type=Path, nargs="?", help="CSV containing expected values")
        parser.add_argument("-o", "--output", type=Path, help="write a visual report to this directory")
        options = parser.add_mutually_exclusive_group()
        options.add_argument("--json", action="store_true", help="print structured results to stdout")
        options.add_argument("--schema", action="store_true", help="print the data result schema")
    args = parser.parse_args(argv)
    if not template and args.schema:
        if args.pdf or args.csv or args.output:
            parser.error("--schema takes no input or output paths")
        print(SCHEMA_FILE.read_text(encoding="utf-8"), end="")
        return 0
    if not args.pdf or (not template and not args.csv):
        parser.error("provide PDF" if template else "provide PDF and CSV")
    try:
        if template:
            return export_template(args.pdf, args.table)
        result = compare_pdf_data(args.pdf, args.csv, args.output)
    except PaperProofError as error:
        if not template and args.json:
            print(json.dumps({**error.result(), "mode": "pdf_vs_csv"}))
        else:
            print(f"PaperProof: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result))
    else:
        metrics = result["metrics"]
        print(f"{metrics['matched']} matched, {metrics['mismatched']} mismatched, {metrics['unchecked']} unchecked")
        for check in result["checks"]:
            if check["status"] != "match":
                page = f"PDF p. {check['pdf']['page']}" if check["pdf"] else "PDF cell not located"
                print(f"{check['status']} · Table {check['table']} / {check['row']} / {check['column']} · "
                      f"{page} · CSV line {check['csv']['line']}")
        if args.output:
            print(args.output.expanduser().resolve() / "index.html")
    return 0


def export_template(path, table_id):
    try:
        with pdfplumber.open(input_pdf(path)) as pdf:
            tables, warnings = read_tables(pdf)
    except (PSException, PdfminerException, MalformedPDFException, ValueError) as error:
        raise pdf_problem(error) from error
    except OSError as error:
        raise PaperProofError("io_error", str(error)) from error
    rows = [(table.number, label, table.columns[col][0], "", "", "")
            for table in tables.values() if not table_id or table.number == table_id.upper()
            for label, cells in table.rows.values() for col, cell in cells.items() if scalar(cell.text) is not None]
    if not rows:
        raise PaperProofError("no_coverage", "No comparable numeric cells found in the requested PDF tables.")
    writer = csv.writer(sys.stdout, lineterminator="\r\n")
    writer.writerow(FIELDS)
    writer.writerows(rows)
    for warning in warnings:
        print(warning, file=sys.stderr)
    return 0
