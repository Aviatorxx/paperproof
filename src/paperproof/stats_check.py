"""Recompute statistical claims from keyed CSV data and verify a PDF."""

import argparse
from dataclasses import asdict
from decimal import Decimal
from fractions import Fraction
from html import escape
import json
from pathlib import Path
import sys

import pdfplumber
from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException

from . import __version__
from .alignment import cell_from, page_lines
from .cli import PaperProofError, figure, input_pdf, pdf_problem, publish_report
from .csv_diff import load_csv, number
from .data_check import REASONS, check_summary, locate_table_cell
from .tables import Cell, key, read_tables, scalar


OPERATIONS = {
    "percentage": {"percent": "%", "fraction": ""},
    "percentage_points": {"pp": "pp", "percent": "%"},
    "relative_change": {"percent": "%"},
}
OP_NAMES = {"percentage": "百分比", "percentage_points": "百分点", "relative_change": "相对变化"}
TABLE_FIELDS = ("table", "row", "column")
RULES_SCHEMA = Path(__file__).with_name("stats-rules.schema.json")
RESULT_SCHEMA = Path(__file__).with_name("stats-result.schema.json")


def reject_duplicates(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("JSON object keys must be unique.")
    return result


def require_fields(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() or value.keys() - {*required, *optional}:
        raise ValueError(f"Expected fields {', '.join(required)} with optional {', '.join(optional) or 'none'}.")


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def target_identity(target):
    if isinstance(target, dict) and "page" in target:
        require_fields(target, ("page", "bbox"), ("label",))
        page, box = target["page"], target["bbox"]
        if (type(page) is not int or page < 1 or not isinstance(box, list) or len(box) != 4
                or not all(type(n) in (int, float) and abs(n) < 10**10 for n in box)
                or not (box[0] < box[2] and box[1] < box[3])):
            raise ValueError("A PDF region needs a positive page and an ordered, nonempty bbox.")
        if "label" in target and not nonblank(target["label"]):
            raise ValueError("A PDF region label must be non-blank.")
        return (page, *box)
    require_fields(target, TABLE_FIELDS)
    if not all(nonblank(target[field]) for field in TABLE_FIELDS):
        raise ValueError("A PDF table target needs a table, row, and column.")
    return (target["table"].strip().upper(), key(target["row"]), key(target["column"]))


def validate_rule(rule, keys):
    require_fields(rule, ("target", "operation", "current", "decimals"), ("baseline", "display"))
    operation = rule["operation"]
    if not isinstance(operation, str) or operation not in OPERATIONS:
        raise ValueError("Unknown operation. Use percentage, percentage_points, or relative_change.")
    display = rule.get("display", next(iter(OPERATIONS[operation])))
    if not isinstance(display, str) or display not in OPERATIONS[operation]:
        raise ValueError(f"Display must be one of {', '.join(OPERATIONS[operation])} for {operation}.")
    rule["display"] = display
    if type(rule["decimals"]) is not int or not 0 <= rule["decimals"] <= 12:
        raise ValueError("Decimals must be an integer from 0 to 12.")
    needs_baseline = operation != "percentage"
    if needs_baseline != ("baseline" in rule):
        raise ValueError(f"Baseline {'is required' if needs_baseline else 'is unexpected'} for {operation}.")
    for role in ("current", "baseline") if needs_baseline else ("current",):
        ref = rule[role]
        require_fields(ref, ("key", "numerator", "denominator"))
        if not isinstance(ref["key"], list) or len(ref["key"]) != len(keys) or not all(map(nonblank, ref["key"])):
            raise ValueError(f"{role} key must provide a non-blank text value for each key column in order.")
        if not all(nonblank(ref[field]) for field in ("numerator", "denominator")):
            raise ValueError(f"{role} needs numerator and denominator CSV column names.")
    return target_identity(rule["target"])


def load_rules(path):
    if path.suffix.lower() != ".json":
        raise PaperProofError("invalid_input", "Supply a JSON file for the statistical rules.")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=reject_duplicates)
        require_fields(data, ("key_columns", "checks"))
        keys, checks = data["key_columns"], data["checks"]
        if (not isinstance(keys, list) or not keys or not all(map(nonblank, keys))
                or len(set(keys)) != len(keys)):
            raise ValueError("Provide unique CSV key column names.")
        if not isinstance(checks, list) or not checks:
            raise ValueError("Provide at least one check.")
        targets = set()
        for index, rule in enumerate(checks, start=1):
            try:
                target = validate_rule(rule, keys)
                if target in targets:
                    raise ValueError("This PDF target already has a rule.")
                targets.add(target)
            except ValueError as error:
                raise ValueError(f"Check {index}: {error}") from error
    except FileNotFoundError as error:
        raise PaperProofError("input_not_found", f"Rules file not found: {path.name}") from error
    except ValueError as error:
        raise PaperProofError("invalid_rules", str(error)) from error
    return keys, checks


def source_rate(role, ref, keys, columns, rows):
    position = tuple(ref["key"])
    matches = rows.get(position, [])
    evidence = {"role": role, "key": dict(zip(keys, position, strict=True)),
                "lines": [line for line, _ in matches],
                "numerator": {"column": ref["numerator"], "value": None},
                "denominator": {"column": ref["denominator"], "value": None}, "rate": None, "issue": ""}
    if len(matches) != 1:
        evidence["issue"] = "duplicate_source_key" if matches else "source_key_not_found"
        return evidence, None
    _, values = matches[0]
    for field in ("numerator", "denominator"):
        evidence[field]["value"] = values[columns[ref[field]]]
    numerator = number(evidence["numerator"]["value"])
    denominator = number(evidence["denominator"]["value"])
    if numerator is None or denominator is None:
        evidence["issue"] = "source_value_unreadable"
    elif numerator < 0 or denominator <= 0:
        evidence["issue"] = "invalid_ratio"
    elif any(len(v.as_tuple().digits) > 256 or abs(v.as_tuple().exponent) > 256 for v in (numerator, denominator)):
        evidence["issue"] = "numeric_precision_limit"
    else:
        rate = Fraction(numerator) / Fraction(denominator)
        evidence["rate"] = str(rate)
        return evidence, rate
    return evidence, None


def half_up(rational, decimals):
    scale = 10**decimals
    scaled = abs(rational) * scale
    quotient, remainder = divmod(scaled.numerator, scaled.denominator)
    rounded = quotient + (2 * remainder >= scaled.denominator)
    sign = "-" if rational < 0 and rounded else ""
    integer, fraction = divmod(rounded, scale)
    return f"{sign}{integer}.{fraction:0{decimals}d}" if decimals else f"{sign}{integer}"


def recompute(rule, rates):
    current, *others = rates
    op, display = rule["operation"], rule["display"]
    expected = {"unit": "pp" if op == "percentage_points" else "%",
                "display": display, "rounding": "half_up", "decimals": rule["decimals"],
                "exact": None, "rounded": None}
    if None in rates:
        return expected, ""
    exact = current * 100
    if op == "percentage_points":
        exact = (current - others[0]) * 100
    if op == "relative_change":
        if others[0] == 0:
            return expected, "zero_baseline"
        exact = (current / others[0] - 1) * 100
    printable = exact / 100 if display == "fraction" else exact
    expected.update(exact=str(exact), rounded=half_up(printable, rule["decimals"]))
    return expected, ""


def region_cell(pdf, target, cached_lines):
    page_number, (x0, top, x1, bottom) = target["page"], target["bbox"]
    if page_number > len(pdf.pages):
        return None, "page_not_found"
    page = pdf.pages[page_number - 1]
    px0, ptop, px1, pbottom = page.bbox
    if not (px0 <= x0 < x1 <= px1 and ptop <= top < bottom <= pbottom):
        return None, "region_outside_page"
    if page_number not in cached_lines:
        cached_lines[page_number] = page_lines(page)
    groups = []
    for _, words in cached_lines[page_number]:
        overlap = [w for w in words if w["x0"] < x1 and w["x1"] > x0 and w["top"] < bottom and w["bottom"] > top]
        if any(not (x0 <= w["x0"] <= w["x1"] <= x1 and top <= w["top"] <= w["bottom"] <= bottom) for w in overlap):
            return None, "region_cuts_word"
        if overlap:
            groups.append(overlap)
    if len(groups) != 1:
        return None, "region_not_scalar"
    return {**asdict(cell_from(groups[0], Cell, page_number)), "unit": ""}, ""


def verify_claim(pdf, tables, lines, rule, records, columns, keys):
    sources, rates = [], []
    for role in ("current", "baseline"):
        if role in rule:
            evidence, rate = source_rate(role, rule[role], keys, columns, records)
            sources.append(evidence)
            rates.append(rate)
    expected, issue = recompute(rule, rates)
    target, op = rule["target"], rule["operation"]
    if "page" in target:
        printed, pdf_issue = region_cell(pdf, target, lines)
    else:
        located, pdf_issue = locate_table_cell(tables, target_identity(target))
        printed = located[2] if located else None
    notes = [source["issue"] for source in sources] + [issue, pdf_issue]
    check = {"target": target, "operation": op, "sources": sources, "calculation": expected,
             "pdf": printed, "status": "needs_review", "issues": list(dict.fromkeys(filter(None, notes))), "kinds": []}
    if printed:
        actual = scalar(printed["text"])
        if actual is None:
            check["issues"].append("pdf_value_unreadable")
        else:
            magnitude, negative, inline_unit = actual
            if inline_unit and printed["unit"] and inline_unit != printed["unit"]:
                check["issues"].append("conflicting_pdf_units")
            printed["unit"] = inline_unit or printed["unit"]
            value = magnitude.copy_negate() if negative else magnitude
            printed["value"] = str(value)
    if check["issues"]:
        return check
    wanted_unit = OPERATIONS[op][rule["display"]]
    if printed["unit"] and printed["unit"] != wanted_unit:
        check["kinds"].append("unit")
    elif Decimal(printed["value"]) != Decimal(expected["rounded"]):
        check["kinds"].append("number")
    check["status"] = "mismatch" if check["kinds"] else "match"
    return check


def compare_stats(pdf_input, data_input, rules_input, output=None):
    try:
        source = input_pdf(pdf_input)
        data, rules = (Path(file).expanduser().resolve() for file in (data_input, rules_input))
        keys, claims = load_rules(rules)
        columns = list(dict.fromkeys(rule[role][field] for rule in claims for role in ("current", "baseline")
                                     if role in rule for field in ("numerator", "denominator")))
        records, _, _ = load_csv(data, keys, columns)
        indices = {name: i for i, name in enumerate(columns)}
        with pdfplumber.open(source) as pdf:
            tables, warnings = read_tables(pdf) if any("table" in rule["target"] for rule in claims) else ({}, [])
            lines = {}
            checks = [verify_claim(pdf, tables, lines, rule, records, indices, keys) for rule in claims]
            metrics, status = check_summary(checks)
            result = {"schema_version": 1, "mode": "stats_vs_pdf", "tool_version": __version__, "status": status,
                      "pdf_file": source.name, "csv_file": data.name, "rules_file": rules.name, "checks": checks,
                      "metrics": metrics, "warnings": warnings, "review_required": bool(metrics["unchecked"] or warnings)}
            if output is not None:
                destination = Path(output).expanduser().resolve()
                publish_report(destination, result, lambda stage: write_report(pdf, source, destination, stage, result))
        return result
    except (PSException, PdfminerException, MalformedPDFException, ValueError) as error:
        raise pdf_problem(error) from error
    except OSError as error:
        raise PaperProofError("io_error", str(error)) from error


STAT_REASONS = {**REASONS, "invalid_ratio": "分子须非负，分母须大于零", "zero_baseline": "基线为零，无法计算相对变化",
                "duplicate_source_key": "数据主键重复", "source_key_not_found": "找不到数据主键",
                "source_value_unreadable": "无法读取源数据分子或分母", "page_not_found": "找不到指定 PDF 页",
                "region_outside_page": "选区在 PDF 页范围之外", "region_cuts_word": "选区只框住部分文字",
                "region_not_scalar": "选区未读到单行数值"}
STATUS_NAMES = {"match": "一致", "mismatch": "不一致", "needs_review": "待人工核对"}
FORMULAS = {"percentage": "100 × 当前比例", "percentage_points": "100 × (当前比例 − 基线比例)",
            "relative_change": "100 × (当前比例 ÷ 基线比例 − 1)"}


def target_label(target):
    if "table" in target:
        return f"表 {target['table']} · {target['row']} / {target['column']}"
    return target.get("label", f"PDF · 第 {target['page']} 页选区")


def source_html(source, filename):
    role = "当前值" if source["role"] == "current" else "基线"
    lines = "、".join(map(str, source["lines"])) or "未定位"
    values = []
    for field, label in (("numerator", "分子"), ("denominator", "分母")):
        operand = source[field]
        values.append(f"{label} {escape(operand['column'])} = <code>{escape(operand['value'] or '—')}</code>")
    return f"<p><strong>{role} · {escape(filename)} · 行 {lines}</strong><br>{' / '.join(values)}</p>"


def write_report(pdf, source, output, stage, result):
    css = Path(__file__).with_name("report.css").read_text(encoding="utf-8")
    rendered, cards = set(), []
    for check in result["checks"]:
        calc, printed = check["calculation"], check["pdf"]
        op = OP_NAMES[check["operation"]]
        formula = FORMULAS[check["operation"]]
        suffix = OPERATIONS[check["operation"]][calc["display"]]
        rounded = (calc["rounded"] + suffix) if calc["rounded"] is not None else "—"
        observed = printed["text"] if printed else "—"
        page_html = ""
        if printed:
            cell = Cell(printed["text"], printed["page"], printed["bbox"])
            page_html = figure(cell, pdf, source, "old", output, stage, rendered, label="论文 PDF")
        evidence = "".join(source_html(s, result["csv_file"]) for s in check["sources"])
        notes = [STAT_REASONS[issue] for issue in check["issues"]]
        if check["kinds"]:
            notes.append("单位不一致" if "unit" in check["kinds"] else "数值不一致")
        details = f"<p>{escape('、'.join(notes))}</p>" if notes else ""
        if calc["exact"] is not None:
            details += f"<p>舍入前 <code>{escape(calc['exact'] + ' ' + calc['unit'])}</code></p>"
        cards.append(f"""<details class="finding"{' open' if not cards else ''}>
<summary><span class="place">{escape(target_label(check['target']))}</span>
<span class="values"><span title="PDF 印刷值">{escape(observed)}</span> /
<span title="复算值">{escape(rounded)}</span></span><span class="kind">{STATUS_NAMES[check['status']]}</span></summary>
<div class="pages">{page_html}<div><p><strong>{op}</strong> · 四舍五入至 {calc['decimals']} 位小数<br>{formula}</p>
{evidence}{details}</div></div></details>""")
    metrics = result["metrics"]
    summary = f"{metrics['matched']} 项一致 · {metrics['mismatched']} 项不一致 · {metrics['unchecked']} 项待核对"
    warnings = "".join(f"<li>{escape(warning)}</li>" for warning in result["warnings"])
    notice = f'<details class="notice"><summary>PDF 提取提示</summary><ul>{warnings}</ul></details>' if warnings else ""
    (stage / "index.html").write_text(f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>统计口径核对</title><style>{css}.pages > div {{overflow-wrap: anywhere}}</style></head><body><main>
<header><h1>统计口径核对</h1><a href="findings.json">导出 JSON</a></header>
<div class="documents"><span>PDF · {escape(result['pdf_file'])}</span><span>CSV · {escape(result['csv_file'])}</span></div>
<div class="coverage"><strong>{summary}</strong></div>{notice}
<section aria-label="统计口径核对结果">{''.join(cards)}</section></main></body></html>""", encoding="utf-8")


def stats_cli(argv):
    parser = argparse.ArgumentParser(prog="paperproof check-stats", description=__doc__)
    parser.add_argument("pdf", type=Path, nargs="?")
    parser.add_argument("csv", type=Path, nargs="?")
    parser.add_argument("rules", type=Path, nargs="?")
    parser.add_argument("-o", "--output", type=Path, help="write HTML, JSON and PDF page previews")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--json", action="store_true", help="emit JSON to stdout")
    options.add_argument("--schema", action="store_true", help="print the result schema")
    options.add_argument("--rules-schema", action="store_true", help="print the input rules schema")
    args = parser.parse_args(argv)
    if args.schema or args.rules_schema:
        if any((args.pdf, args.csv, args.rules, args.output)):
            parser.error("schemas take no input or output paths")
        print((RULES_SCHEMA if args.rules_schema else RESULT_SCHEMA).read_text(encoding="utf-8"), end="")
        return 0
    if not all((args.pdf, args.csv, args.rules)):
        parser.error("provide PDF, source CSV and rules JSON")
    try:
        result = compare_stats(args.pdf, args.csv, args.rules, args.output)
    except PaperProofError as error:
        if args.json:
            print(json.dumps({**error.result(), "mode": "stats_vs_pdf"}))
        else:
            print(f"PaperProof: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result))
    else:
        counts = result["metrics"]
        print(f"{counts['matched']} matched, {counts['mismatched']} mismatched, {counts['unchecked']} unchecked")
        if args.output:
            print(args.output.expanduser().resolve() / "index.html")
        else:
            print("Use --json or -o for source locations.")
    return 0
