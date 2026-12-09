"""Check explicitly linked claims within a single text-based PDF."""

import argparse
from dataclasses import asdict
from decimal import Decimal, DecimalException
from html import escape
import json
from pathlib import Path
import re
import sys
import unicodedata

import pdfplumber
from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException

from . import __version__
from .alignment import cell_from, page_lines
from .cli import PaperProofError, figure, input_pdf, pdf_problem, publish_report
from .csv_diff import exact_delta, number
from .data_check import check_summary, locate_table_cell
from .stats_check import nonblank, region_cell, reject_duplicates, require_fields, target_identity
from .tables import CHARACTERS, Cell, compact, is_unit, normalize_unit, read_tables, scalar


ROLES = {"abstract": "摘要", "body": "正文", "figure_caption": "图注", "table_caption": "表注", "table": "表格"}
DIMENSIONS = {"value": "数值", "unit": "单位", "denominator": "分母", "basis": "提升口径"}
BASIS = {
    "percentage_points": re.compile(r"(?<!\w)(?:percentage[ -]points?|p\.p\.?|pp)(?!\w)|百分点", re.I),
    "relative_change": re.compile(r"(?<!\w)(?:rel\.\s*(?:imp\.?|gain)|[Δδ∆]\s*rel\b|"
                                  r"average relative to|relative[ -](?:improvements?|increases?|"
                                  r"decreases?|reductions?|gains?|changes?))(?!\w)|相对提升|相对变化|相对降幅", re.I),
}
ABSOLUTE = re.compile(r"(?<!\w)(?:abs\.\s*imp\.?|absolute[ -](?:improvements?|increases?|decreases?|"
                      r"gains?|changes?))(?!\w)|绝对提升|绝对变化", re.I)
APPROXIMATE = re.compile(r"(?:\b(?:about|roughly|approximately|around|below|above|at least|up to|"
                         r"more than|less than|over|under)|[<>~≈≤≥])\s*$|(?:约|低于|高于|至少|至多)\s*$", re.I)
SCHEMA_DIR = Path(__file__).parent


def normalize(text):
    return compact(unicodedata.normalize("NFKC", text).translate(CHARACTERS))


def check_locator(locator, quote=False):
    if not isinstance(locator, dict):
        raise ValueError("A PDF locator must be an object.")
    if "quote" in locator or "before" in locator or "after" in locator:
        names = ("page", "quote") if quote else ("page", "before", "after")
        require_fields(locator, names, ("within",))
        if type(locator["page"]) is not int or locator["page"] < 1:
            raise ValueError("A text locator needs a positive PDF page number.")
        if not all(nonblank(locator[field]) and len(locator[field]) <= 300 for field in names[1:]):
            raise ValueError("Use non-blank anchor phrases of at most 300 characters.")
        if "within" in locator:
            target_identity({"page": locator["page"], "bbox": locator["within"]})
    elif quote:
        raise ValueError("A basis cue needs a page and a verbatim quote.")
    else:
        target_identity(locator)


def validate_pair(pair):
    require_fields(pair, ("id", "left", "right"), ("confirmed", "compare", "tolerance"))
    if not nonblank(pair["id"]):
        raise ValueError("Each check needs a non-blank id.")
    if type(pair.get("confirmed", False)) is not bool:
        raise ValueError("confirmed must be true or false.")
    dims = pair.get("compare", ["value", "unit"])
    if (not isinstance(dims, list) or not dims or not all(isinstance(d, str) and d in DIMENSIONS for d in dims)
            or len(set(dims)) != len(dims)):
        raise ValueError("compare must contain distinct dimensions from value, unit, denominator, and basis.")
    tol = pair.get("tolerance", "0")
    parsed = number(tol) if isinstance(tol, str) else None
    if parsed is None or parsed < 0 or ("tolerance" in pair and "value" not in dims):
        raise ValueError("A value tolerance must be a non-negative decimal string.")
    for side in ("left", "right"):
        mention = pair[side]
        require_fields(mention, ("role", "target"), ("display_unit", "denominator", "basis"))
        if not isinstance(mention["role"], str) or mention["role"] not in ROLES:
            raise ValueError("Use the role abstract, body, figure_caption, table_caption, or table.")
        check_locator(mention["target"])
        if "display_unit" in mention:
            unit = mention["display_unit"]
            if not nonblank(unit) or not is_unit(normalize_unit(unit)):
                raise ValueError("display_unit must name a supported unit, for example % or pp.")
        if "denominator" in mention:
            check_locator(mention["denominator"])
        if "basis" in mention:
            check_locator(mention["basis"], quote=True)


def read_links(path):
    if path.suffix.lower() != ".json":
        raise PaperProofError("invalid_input", "Supply a JSON file of linked claims.")
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=reject_duplicates)
        require_fields(data, ("checks",))
        pairs = data["checks"]
        if not isinstance(pairs, list) or not pairs:
            raise ValueError("Supply at least one linked claim.")
        ids = set()
        for index, pair in enumerate(pairs, start=1):
            try:
                validate_pair(pair)
                if pair["id"] in ids:
                    raise ValueError("Each check id must be unique.")
                ids.add(pair["id"])
            except ValueError as error:
                raise ValueError(f"Check {index}: {error}") from error
        return pairs
    except FileNotFoundError as error:
        raise PaperProofError("input_not_found", f"Links file not found: {path.name}") from error
    except ValueError as error:
        raise PaperProofError("invalid_links", str(error)) from error


class TextPages:
    def __init__(self, pdf):
        self.pdf = pdf
        self.cache = {}

    def lines(self, page):
        if page not in self.cache:
            self.cache[page] = page_lines(self.pdf.pages[page - 1])
        return self.cache[page]

    def windows(self, page, within=None):
        if within is not None:
            x0, top, x1, bottom = within
            px0, ptop, px1, pbottom = self.pdf.pages[page - 1].bbox
            if not (px0 <= x0 < x1 <= px1 and ptop <= top < bottom <= pbottom):
                return
            yield [word for _, line in self.lines(page) for word in line
                   if x0 <= word["x0"] <= word["x1"] <= x1 and top <= word["top"] <= word["bottom"] <= bottom]
            return
        for _, line in self.lines(page):
            group = []
            for word in line:
                if group and word["x0"] - group[-1]["x1"] >= 18:
                    yield group
                    group = []
                group.append(word)
            yield group


def text_matches(pages, page, pattern, within=None):
    for words in pages.windows(page, within):
        tokens = [normalize(word["text"]) for word in words]
        line = " ".join(tokens)
        for match in pattern.finditer(line):
            start, stop = match.span(1)
            offset = 0
            selected = []
            for token, word in zip(tokens, words, strict=True):
                end = offset + len(token)
                if offset < stop and end > start:
                    selected.append(word)
                offset = end + 1
            if selected:
                cell = asdict(cell_from(selected, Cell, page))
                # A token can contain punctuation adjacent to the captured value.
                cell.update(text=match[1].strip(), context=line, unit="")
                yield cell


def quote_pattern(quote):
    return re.compile(r"(?<!\w)(" + re.escape(normalize(quote)) + r")(?!\w)", re.I)


def locate_text(pages, locator):
    page = locator["page"]
    if page > len(pages.pdf.pages):
        return None, "page_not_found"
    if "quote" in locator:
        pattern = quote_pattern(locator["quote"])
    else:
        before = re.escape(normalize(locator["before"]))
        after = re.escape(normalize(locator["after"]))
        pattern = re.compile(r"(?=(?<!\w)" + before + r"\s*(?<![0-9.])(.{1,60}?)(?![0-9]|\.[0-9])\s*"
                             + after + r"(?!\w))", re.I)
    matches = list(text_matches(pages, page, pattern, locator.get("within")))
    if len(matches) != 1:
        return None, "ambiguous_anchor" if matches else "anchor_not_found"
    return matches[0], ""


def locate(pages, tables, locator):
    if "table" in locator:
        cell, issue = locate_table_cell(tables, target_identity(locator))
        return (cell[2] if cell else None), issue
    if "bbox" in locator:
        return region_cell(pages.pdf, locator, pages.cache)
    return locate_text(pages, locator)


def numeric_evidence(pages, tables, target, display_unit=None):
    cell, issue = locate(pages, tables, target)
    if cell is None:
        return None, issue
    if APPROXIMATE.search(normalize(target.get("before", ""))):
        return cell, "qualified_value"
    text = cell["text"]
    value = scalar(text) or scalar(text.strip(" ,;:()[]")) or scalar(text.rstrip(".,;:"))
    if value is None:
        return cell, "pdf_value_unreadable"
    magnitude, negative, inline_unit = value
    heading = cell["unit"]
    declared = normalize_unit(display_unit) if display_unit else ""
    unit = inline_unit or heading or declared
    cell.update(value=str(magnitude.copy_negate() if negative else magnitude), unit=unit,
                unit_origin="inline" if inline_unit else "heading" if heading else "declared" if declared else "unstated")
    if (inline_unit and heading and inline_unit != heading) or (declared and unit != declared):
        return cell, "conflicting_units"
    if heading and not inline_unit:
        table_id, _, column_id = target_identity(target)
        header = tables[table_id].columns[column_id][2]
        cell["unit_location"] = asdict(header)
    return cell, ""


def read_mention(pages, tables, mention):
    value, issue = numeric_evidence(pages, tables, mention["target"], mention.get("display_unit"))
    result = {"role": mention["role"], "value": value, "value_issue": issue}
    if "denominator" in mention:
        denominator, denom_issue = numeric_evidence(pages, tables, mention["denominator"])
        result.update(denominator=denominator, denominator_issue=denom_issue)
    if "basis" in mention:
        basis, basis_issue = locate_text(pages, mention["basis"])
        if basis:
            definitions = {name for name, expression in BASIS.items() if expression.search(basis["text"])}
            if value and value.get("unit") in {"%", "pp"} and ABSOLUTE.search(basis["text"]):
                definitions.add("percentage_points")
            if len(definitions) == 1:
                basis["value"] = definitions.pop()
            else:
                basis_issue = "basis_unclassified"
        result.update(basis=basis, basis_issue=basis_issue)
    elif value and value.get("unit") == "pp" and value.get("unit_origin") != "declared":
        origin = value.get("unit_location", value)
        result.update(basis={**origin, "value": "percentage_points"}, basis_issue="")
    return result


def overlaps(left, right):
    if left["page"] != right["page"]:
        return False
    x0, top, x1, bottom = left["bbox"]
    other_x0, other_top, other_x1, other_bottom = right["bbox"]
    return min(x1, other_x1) > max(x0, other_x0) and min(bottom, other_bottom) > max(top, other_top)


def assess(left, right, dimension):
    field = "value" if dimension == "unit" else dimension
    a, b = (side.get(field) for side in (left, right))
    issues = [side.get(field + "_issue", "") for side in (left, right)]
    if any(issues):
        return "needs_review", next(issue for issue in issues if issue)
    if not a or not b:
        return "needs_review", f"{field}_not_linked"
    if dimension == "unit":
        old, new = a["unit"], b["unit"]
        if bool(old) != bool(new):
            return "needs_review", "unit_not_stated"
        return ("match" if old == new else "mismatch"), ""
    if dimension == "denominator":
        counts = [Decimal(cell["value"]) for cell in (a, b)]
        if any(count <= 0 or count != count.to_integral_value() for count in counts) or a["unit"] or b["unit"]:
            return "needs_review", "invalid_denominator"
        return ("match" if counts[0] == counts[1] else "mismatch"), ""
    return ("match" if a["value"] == b["value"] else "mismatch"), ""


def compare_pair(pages, tables, pair, value_issue=""):
    left, right = (read_mention(pages, tables, pair[name]) for name in ("left", "right"))
    requested = pair.get("compare", ["value", "unit"])
    first, second = left["value"], right["value"]
    issue = ""
    if not pair.get("confirmed", False):
        issue = "association_unconfirmed"
    elif first is None or second is None:
        issue = left["value_issue"] if first is None else right["value_issue"]
    elif overlaps(first, second):
        issue = "same_location"
    comparisons = {}
    # Even a value-only rule needs the display units to be compatible.
    supporting = [d for d in ("unit", "denominator", "basis") if d in requested or (d == "unit" and "value" in requested)]
    for dimension in supporting:
        comparisons[dimension] = ("needs_review", issue) if issue else assess(left, right, dimension)
    if "value" in requested:
        reason = issue or left["value_issue"] or right["value_issue"] or value_issue
        if not reason and any(status != "match" for status, _ in comparisons.values()):
            reason = "incompatible_context"
        if reason:
            comparisons["value"] = ("needs_review", reason)
        else:
            try:
                difference = exact_delta(Decimal(first["value"]), Decimal(second["value"])).copy_abs()
                tolerance = Decimal(pair.get("tolerance", "0"))
                comparisons["value"] = ("match" if difference <= tolerance else "mismatch"), ""
            except DecimalException:
                comparisons["value"] = "needs_review", "numeric_precision_limit"
    checks = [{"dimension": dim, "status": comparisons[dim][0], "reason": comparisons[dim][1]}
              for dim in requested]
    states = {c["status"] for c in checks}
    status = "mismatch" if "mismatch" in states else "needs_review" if "needs_review" in states else "match"
    return {"id": pair["id"], "confirmed": pair.get("confirmed", False), "left": left, "right": right,
            "status": status, "comparisons": checks, "tolerance": pair.get("tolerance", "0")}


def compare_consistency(pdf_input, links_input, output=None):
    try:
        source = input_pdf(pdf_input)
        path = Path(links_input).expanduser().resolve()
        pairs = read_links(path)
        needs_tables = any("table" in side.get(field, {}) for pair in pairs for side in (pair["left"], pair["right"])
                           for field in ("target", "denominator"))
        with pdfplumber.open(source) as pdf:
            tables, warnings = read_tables(pdf) if needs_tables else ({}, [])
            pages = TextPages(pdf)
            checks = [compare_pair(pages, tables, pair) for pair in pairs]
            metrics, status = check_summary(checks)
            review = bool(warnings) or any(c["status"] == "needs_review" for pair in checks for c in pair["comparisons"])
            result = {"schema_version": 1, "mode": "pdf_consistency", "tool_version": __version__, "status": status,
                      "pdf_file": source.name, "links_file": path.name, "checks": checks, "metrics": metrics,
                      "warnings": warnings, "review_required": review}
            if output is not None:
                destination = Path(output).expanduser().resolve()
                publish_report(destination, result, lambda stage: write_report(pdf, source, destination, stage, result))
        return result
    except (PSException, PdfminerException, MalformedPDFException, ValueError) as error:
        raise pdf_problem(error) from error
    except OSError as error:
        raise PaperProofError("io_error", str(error)) from error


def find_mentions(pdf_input, phrase, page=None, limit=50):
    if not nonblank(phrase) or len(phrase) > 300 or limit < 0:
        raise PaperProofError("invalid_input", "Use a non-blank phrase of up to 300 characters and a non-negative limit.")
    try:
        source = input_pdf(pdf_input)
        pattern = quote_pattern(phrase)
        matches, count = [], 0
        with pdfplumber.open(source) as pdf:
            if page is not None and not 1 <= page <= len(pdf.pages):
                raise PaperProofError("page_not_found", "The page number is outside this PDF.")
            pages = TextPages(pdf)
            numbers = [page] if page is not None else range(1, len(pdf.pages) + 1)
            for number_ in numbers:
                for match in text_matches(pages, number_, pattern):
                    count += 1
                    if len(matches) < limit:
                        matches.append(match)
                pages.cache.clear()
    except (PSException, PdfminerException, MalformedPDFException, ValueError) as error:
        raise pdf_problem(error) from error
    except OSError as error:
        raise PaperProofError("io_error", str(error)) from error
    return {"schema_version": 1, "mode": "pdf_mentions", "tool_version": __version__, "pdf_file": source.name,
            "phrase": phrase, "matches": matches, "matches_total": count, "matches_omitted": count - len(matches)}


REASONS = {
    "association_unconfirmed": "两处是否为同一指标尚未确认", "same_location": "两处定位重叠",
    "anchor_not_found": "未找到文字锚点", "ambiguous_anchor": "文字锚点匹配到多处",
    "page_not_found": "找不到指定页", "region_outside_page": "选区超出页面",
    "region_cuts_word": "选区只框住部分文字", "region_not_scalar": "选区不是单行可读数值",
    "table_not_found": "找不到表格", "row_or_column_not_found": "找不到唯一的行或列",
    "qualified_value": "原文是约数或范围限定", "pdf_value_unreadable": "无法读取数值",
    "conflicting_units": "单元格、表头或规则的单位冲突", "unit_not_stated": "一侧缺少单位",
    "denominator_not_linked": "缺少一侧的分母证据", "invalid_denominator": "分母须为正整数计数",
    "basis_not_linked": "缺少一侧的提升口径证据", "basis_unclassified": "提升口径不明确",
    "incompatible_context": "口径或单位待确认，暂缓数值比较", "numeric_precision_limit": "精度超出范围",
}
STATES = {"match": "一致", "mismatch": "不一致", "needs_review": "待人工核对"}


def evidence_figures(pdf, source, output, stage, rendered, pair, dimension):
    views = []
    for name, style in (("left", "old"), ("right", "new")):
        side = pair[name]
        field = "value" if dimension == "unit" else dimension
        cell = side.get(field)
        title = ROLES[side["role"]]
        if cell:
            displayed = cell.get("unit_location", cell) if dimension == "unit" else cell
            box = Cell(displayed["text"], displayed["page"], displayed["bbox"])
            details = escape(displayed["text"])
            if dimension == "unit":
                details = escape(cell["unit"] or "未声明")
                if cell.get("unit_origin") == "declared":
                    details += "（规则声明）"
            views.append(f'<div class="excerpt"><p><strong>{title}</strong> · {details}</p>'
                         f'{figure(box, pdf, source, style, output, stage, rendered, label=title)}</div>')
        else:
            issue = side.get(field + "_issue")
            views.append(f'<p><strong>{title}</strong> · {REASONS.get(issue, "无可定位证据")}</p>')
    return '<div class="pages">' + "".join(views) + "</div>"


def write_report(pdf, source, output, stage, result):
    css = Path(__file__).with_name("report.css").read_text(encoding="utf-8")
    rendered, rows = set(), []
    opened = next((c["id"] for c in result["checks"] if c["status"] != "match"), result["checks"][0]["id"])
    for pair in result["checks"]:
        findings = []
        focus = next((i["dimension"] for i in pair["comparisons"] if i["status"] == "mismatch"),
                     pair["comparisons"][0]["dimension"])
        for item in pair["comparisons"]:
            dim, status, reason = item["dimension"], item["status"], item["reason"]
            note = f" · {REASONS.get(reason, reason)}" if reason else ""
            details = evidence_figures(pdf, source, output, stage, rendered, pair, dim)
            expanded = " open" if pair["id"] == opened and dim == focus else ""
            findings.append(f'<details class="dimension"{expanded}><summary>{DIMENSIONS[dim]} · {STATES[status]}{note}</summary>'
                            f'{details}</details>')
        raw = [escape((pair[side]["value"] or {}).get("text", "—")) for side in ("left", "right")]
        expanded = " open" if pair["id"] == opened else ""
        rows.append(f'<details class="finding"{expanded}><summary><span class="place">{escape(pair["id"])}</span>'
                    f'<span class="values">{raw[0]} / {raw[1]}</span><span class="kind">{STATES[pair["status"]]}'
                    f'</span></summary>{"".join(findings)}</details>')
    metrics = result["metrics"]
    summary = f"{metrics['matched']} 项一致 · {metrics['mismatched']} 项不一致 · {metrics['unchecked']} 项待核对"
    warnings = "".join(f"<li>{escape(warning)}</li>" for warning in result["warnings"])
    notice = f'<details class="notice"><summary>PDF 提取提示</summary><ul>{warnings}</ul></details>' if warnings else ""
    (stage / "index.html").write_text(f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>论文内部一致性</title><style>{css}
.dimension > summary {{display:block;padding:8px 16px;border-top:1px solid var(--line)}}
.excerpt {{min-width:0;overflow-wrap:anywhere}} .excerpt p {{margin:0 0 8px}}
</style></head><body><main><header><h1>论文内部一致性</h1><a href="findings.json">导出 JSON</a></header>
<div class="documents"><span>{escape(result['pdf_file'])}</span><span>{escape(result['links_file'])}</span></div>
<div class="coverage"><strong>{summary}</strong></div>{notice}<section aria-label="核对结果">{''.join(rows)}</section>
</main></body></html>""", encoding="utf-8")


def consistency_cli(command, argv):
    parser = argparse.ArgumentParser(prog=f"paperproof {command}", description=__doc__)
    parser.add_argument("pdf", type=Path, nargs="?")
    search = command == "find-mentions"
    parser.add_argument("phrase" if search else "links", nargs="?", type=str if search else Path)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--json", action="store_true")
    if search:
        parser.add_argument("--page", type=int, help="restrict scanning to one physical page")
        parser.add_argument("--limit", type=int, default=50, help="cap returned mentions, retaining the total")
    else:
        parser.add_argument("-o", "--output", type=Path, help="write HTML, JSON and side-by-side previews")
        options.add_argument("--schema", action="store_true", help="print the result schema")
        options.add_argument("--links-schema", action="store_true", help="print the links input schema")
    args = parser.parse_args(argv)
    if not search and (args.schema or args.links_schema):
        if any((args.pdf, args.links, args.output)):
            parser.error("schemas take no input or output paths")
        schema = "consistency-links.schema.json" if args.links_schema else "consistency-result.schema.json"
        print((SCHEMA_DIR / schema).read_text(encoding="utf-8"), end="")
        return 0
    if not args.pdf or not (args.phrase if search else args.links):
        parser.error("provide a PDF and a search phrase" if search else "provide a PDF and linked claims JSON")
    try:
        result = (find_mentions(args.pdf, args.phrase, args.page, args.limit) if search
                  else compare_consistency(args.pdf, args.links, args.output))
    except PaperProofError as error:
        if args.json:
            print(json.dumps({**error.result(), "mode": "pdf_mentions" if search else "pdf_consistency"}))
        else:
            print(f"PaperProof: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result))
    elif search:
        for match in result["matches"]:
            print(f"PDF p. {match['page']} · {match['context']}")
        print(f"{result['matches_total']} mentions, {result['matches_omitted']} omitted")
    else:
        metrics = result["metrics"]
        print(f"{metrics['matched']} matched, {metrics['mismatched']} mismatched, {metrics['unchecked']} unchecked")
        if args.output:
            print(args.output.expanduser().resolve() / "index.html")
    return 0
