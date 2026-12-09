"""Read simple, captioned tables and compare scalar values by row and column."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re
import unicodedata

from .alignment import infer_rows, page_lines, word_center
from .grouped import read_grouped


CAPTION = re.compile(r"^(?:Table\s*|表\s*)([A-Z]?\d+(?:[.-]\d+)*)\s*"
                     r"(?:(?:[.:：]\s*)(.+)|(?:[–—-]\s*)?(continued\b.*))$", re.I)
NUMBER = re.compile(
    r"(?P<sign>[+-])?\s*(?P<number>(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)"
    r"(?:\.[0-9]*)?|\.[0-9]+)(?P<exponent>[eE][+-]?[0-9]+)?\s*(?P<unit>.*?)"
)
UNIT_TOKEN = re.compile(
    r"(?:%|‰|pp|°(?:C|F)?|dB|[Kk]iB|[MGT]iB|[kMGT]?B|rpm|mol|m?in|kg|h|"
    r"[pnumµcdkMGT]?(?:s|g|A|K|m|V|W|J|Hz|Pa|L|l|eV|F|N|Ω))"
    r"(?:\^?[+-]?[0-9]+)?"
)
HEADER = re.compile(r"(.+?)\s*(?:\(([^()]+)\)|\[([^\[\]]+)\])$")
SCIENTIFIC = re.compile(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*×\s*10\^([+-]?\d+)")
UNIT_COLUMNS = {"unit", "units", "单位"}
CHARACTERS = str.maketrans({"−": "-", "μ": "µ", "℃": "°C", "℉": "°F"})


@dataclass(frozen=True)
class Cell:
    text: str
    page: int
    bbox: tuple[float, float, float, float]


@dataclass
class Table:
    number: str
    title: str
    page: int
    columns: dict[str, tuple[str, str, Cell]]
    rows: dict[str, tuple[str, dict[str, Cell]]]
    last_page: int
    last_group: str = ""


def compact(text):
    return " ".join(text.split())


def key(text):
    return compact(unicodedata.normalize("NFKC", text)).casefold()


def normalize_unit(text):
    text = unicodedata.normalize("NFKC", text).translate(CHARACTERS).replace("⋅", "·").strip()
    if text.casefold() in {"pp", "p.p", "p.p.", "percentage point", "percentage points", "个百分点"}:
        return "pp"
    text = re.sub(r"\s*([/·^])\s*", r"\1", text)
    return re.sub(r"\s+", "·", text)


def is_unit(text):
    return all(UNIT_TOKEN.fullmatch(token) for token in re.split(r"[/·]", text))


def header_parts(text):
    match = HEADER.fullmatch(text)
    if match:
        unit = normalize_unit(match[2] or match[3])
        if is_unit(unit):
            return match[1], unit
    return text, ""


def scalar(text):
    text = unicodedata.normalize("NFKC", text).translate(CHARACTERS)
    scientific = SCIENTIFIC.fullmatch(text)
    if scientific:
        text = f"{scientific[1]}e{scientific[2]}"
    parsed = NUMBER.fullmatch(text)
    if not parsed:
        return None
    unit = normalize_unit(parsed["unit"])
    if unit and not is_unit(unit):
        return None
    try:
        magnitude = Decimal(parsed["number"].replace(",", "") + (parsed["exponent"] or ""))
    except InvalidOperation:
        return None
    return magnitude, parsed["sign"] == "-", unit


def grid_rows(table, page_number):
    return [
        [Cell(compact(text or ""), page_number, box) if box else None
         for text, box in zip(values, row.cells, strict=True)]
        for values, row in zip(table.extract(), table.rows, strict=True)
    ]


def word_groups(words):
    groups = []
    for word in sorted(words, key=lambda item: item["x0"]):
        if not groups or word["x0"] - groups[-1][-1]["x1"] >= 10:
            groups.append([])
        groups[-1].append(word)
    return groups


def line_cells(words, page_number):
    return [
        Cell(" ".join(word["text"] for word in group), page_number,
             (group[0]["x0"], min(word["top"] for word in group),
              max(word["x1"] for word in group), max(word["bottom"] for word in group)))
        for group in word_groups(words)
    ]


def booktabs_rows(page, caption, bottom):
    """Read a top/header/bottom ruled table with well-separated one-line cells."""
    edges = sorted(page.horizontal_edges, key=lambda edge: edge["top"])
    for top in edges:
        if not caption["bottom"] - 1 <= top["top"] <= caption["bottom"] + 30:
            continue
        left, right = top["x0"], top["x1"]
        if right - left < 72 or not left - 2 <= caption["x0"] < right:
            continue
        rules = [edge["top"] for edge in edges
                 if top["top"] + 4 < edge["top"] < bottom
                 and abs(edge["x0"] - left) < 2 and abs(edge["x1"] - right) < 2]
        if len(rules) < 2:
            continue
        middle, end, *later = rules
        # A nearby fourth rule makes the table boundary ambiguous. Rules
        # further down the page can belong to notes or a running footer.
        if later and later[0] - end <= 48:
            continue
        # Vector rules can extend beyond the visible page in publisher PDFs.
        page_left, page_top, page_right, page_bottom = page.bbox
        left, right = max(left, page_left), min(right, page_right)
        start, end = max(top["top"], page_top), min(end, page_bottom)
        if right - left < 72 or not start < middle < end:
            continue
        crop = page.crop((left, start, right, end))
        words = crop.extract_words(x_tolerance=2, y_tolerance=2)
        header = line_cells([word for word in words if word["bottom"] <= middle], page.page_number)
        body = crop.crop((left, middle, right, end))
        rows = [header]
        for line in body.extract_text_lines(return_chars=False, y_tolerance=2):
            row_words = [word for word in words if line["top"] - 0.4 <= word["top"]
                         and word["bottom"] <= line["bottom"] + 0.4]
            rows.append(line_cells(row_words, page.page_number))
        return rows
    return []


def indexed_table(number, title, page, rows, weak_layout=False):
    if len(rows) < 2 or len(rows[0]) < 2:
        raise ValueError("未能识别表头和数据行")
    width = len(rows[0])
    if any(len(row) != width or any(cell is None for cell in row) for row in rows):
        raise ValueError("行列未对齐，可能有合并、缺失或换行单元格")

    columns, positions = {}, []
    labels = [key(header_parts(cell.text)[0]) for cell in rows[0][1:]]
    for position, cell in enumerate(rows[0][1:]):
        name, unit = header_parts(cell.text)
        if weak_layout and labels.count(key(name)) > 1:
            continue  # A repeated leaf heading needs a group heading to identify it.
        if not name or key(name) in columns:
            raise ValueError("列名为空或重复")
        columns[key(name)] = (name, unit, cell)
        positions.append(position)
    if not columns:
        raise ValueError("没有可以唯一定位的列标题")

    indexed_rows = {}
    for label, *cells in rows[1:]:
        row_key = key(label.text)
        if not row_key or row_key in indexed_rows:
            raise ValueError("行名为空或重复")
        indexed_rows[row_key] = (label.text, dict(zip(columns, (cells[i] for i in positions), strict=True)))
    return Table(number, title, page, columns, indexed_rows, page)


def page_captions(page, lines):
    left, _, right, _ = page.bbox
    middle = (left + right) / 2
    captions = []
    for _, physical_line in lines:
        for start, end in ((left, right), (left, middle), (middle, right)):
            words = [word for word in physical_line if start <= word_center(word) < end]
            if not words:
                continue
            match = CAPTION.match(" ".join(word["text"] for word in words))
            if not match:
                continue
            first = words[0]
            if any(abs(first["x0"] - other["x0"]) < 3 and abs(first["top"] - other["top"]) < 3
                   for other, _ in captions):
                continue  # Prefer the unsplit caption when present.
            captions.append((first, match))
    return sorted(captions, key=lambda entry: (entry[0]["top"], entry[0]["x0"]))


def matching_title(title):
    return key(re.split(r"(?<!\d)\.(?=\s|$)", title, maxsplit=1)[0])


def read_tables(pdf):
    tables, ambiguous, warnings = {}, set(), []
    for page in pdf.pages:
        if not page.chars:
            warnings.append(f"第 {page.page_number} 页没有可提取的文本。")
            continue
        lines = page_lines(page)
        captions = page_captions(page, lines)
        if not captions:
            continue
        grids = page.find_tables()
        for index, (caption, match) in enumerate(captions):
            number = match[1].upper()
            title = (match[2] or match[3]).strip()
            continuation = bool(re.match(r"continued\s+(?:from|on)\b", title, re.I))
            label = f"第 {page.page_number} 页的表 {number}"
            earlier = tables.get(number)
            if number in ambiguous:
                continue
            next_captions = [other["top"] for other, _ in captions[index + 1:]
                             if abs(other["x0"] - caption["x0"]) < page.width / 3]
            bottom = min(next_captions, default=page.bbox[3])
            candidates = [grid for grid in grids if caption["bottom"] - 1 <= grid.bbox[1]
                          <= min(bottom, caption["bottom"] + 42)
                          and grid.bbox[0] - 2 <= caption["x0"] < grid.bbox[2]]
            if len(candidates) > 1:
                warnings.append(f"{label}下方有多个候选表格。")
                continue
            rows = grid_rows(candidates[0], page.page_number) if candidates else booktabs_rows(page, caption, bottom)
            weak_layout = False
            try:
                fragment = indexed_table(number, title, page.page_number, rows)
            except ValueError:
                inherited = earlier.last_group if continuation and earlier and earlier.last_page + 1 == page.page_number else ""
                grouped = read_grouped(page, caption, Cell, scalar, inherited, next_caption=bottom)
                if grouped is None:
                    rows = infer_rows(lines, page, caption, Cell, scalar)
                    weak_layout = True
                else:
                    rows, last_group = grouped
                try:
                    fragment = indexed_table(number, title, page.page_number, rows, weak_layout=weak_layout)
                except ValueError as error:
                    warnings.append(f"{label}{error}。" if not continuation else f"{label}的续表未能可靠合并。")
                    continue
                if grouped is not None:
                    fragment.last_group = last_group
            if continuation:
                if (earlier is None or page.page_number != earlier.last_page + 1
                        or list(earlier.columns) != list(fragment.columns)
                        or earlier.rows.keys() & fragment.rows.keys()
                        or any(earlier.columns[name][1] != fragment.columns[name][1] for name in earlier.columns)):
                    warnings.append(f"{label}的续表缺少相邻表头、列名与单位不一致，或行名无法唯一对齐，请手工核对。")
                    continue
                earlier.rows.update(fragment.rows)
                earlier.last_page = page.page_number
                earlier.last_group = fragment.last_group
                continue
            if earlier:
                tables.pop(number)
                ambiguous.add(number)
                warnings.append(f"{label}的表号重复，请手工核对出现该表号的所有位置。")
                continue
            if weak_layout and len(fragment.columns) != len(rows[0]) - 1:
                warnings.append(f"{label}有重名列，重名列留待人工核对。")
            tables[number] = fragment
    if not tables and not warnings:
        warnings.append("未找到可读取的带编号表题的表格。")
    return tables, warnings


def compare(old_tables, new_tables):
    findings, warnings = [], []
    coverage = {}
    compared_tables = compared_cells = 0

    def add(number, title, row, column, kinds, old, new):
        findings.append(dict(table=number, title=title, row=row, column=column,
                             kinds=kinds, old=old, new=new))

    for number in dict.fromkeys([*old_tables, *new_tables]):
        before, after = old_tables.get(number), new_tables.get(number)
        if not before or not after:
            side = "校样" if before else "作者稿"
            warnings.append(f"表 {number} 在{side}中没有可读取的对应表。")
            continue
        if matching_title(before.title) != matching_title(after.title):
            warnings.append(f"表 {number} 的两版表题不同，请手工确认是否为同一张表。")
            continue
        common_columns = [column for column in before.columns if column in after.columns]
        common_rows = [row for row in before.rows if row in after.rows]
        for part, left, right in (("列", before.columns, after.columns), ("行", before.rows, after.rows)):
            for name in sorted(left.keys() ^ right.keys()):
                warnings.append(f"表 {number} 中的{part}“{name}”未能对齐。")
        if not common_rows or not common_columns:
            continue
        compared_tables += 1
        table_start = compared_cells
        for col in common_columns:
            name, old_unit, old_header = before.columns[col]
            _, new_unit, new_header = after.columns[col]
            if old_unit != new_unit:
                add(number, before.title, None, name, ["unit"], old_header, new_header)

        for row in common_rows:
            row_label, old_cells = before.rows[row]
            _, new_cells = after.rows[row]
            for col in common_columns:
                old, new = old_cells[col], new_cells[col]
                display_name = before.columns[col][0]
                if col in UNIT_COLUMNS:
                    compared_cells += 1
                    if normalize_unit(old.text) != normalize_unit(new.text):
                        add(number, before.title, row_label, display_name, ["unit"], old, new)
                    continue
                previous, current = scalar(old.text), scalar(new.text)
                if previous is None or current is None:
                    if old.text == new.text and old.text in {"-", "–", "—"}:
                        continue
                    if re.search(r"[0-9]", old.text + new.text):
                        warnings.append(f"表 {number}，{row_label} / {display_name} 中的"
                                        f"“{old.text}”和“{new.text}”无法按单个数值核对。")
                    continue
                compared_cells += 1
                kinds = [kind for kind, left, right in zip(("number", "sign", "unit"), previous, current, strict=True)
                         if left != right]
                if kinds:
                    add(number, before.title, row_label, display_name, kinds, old, new)
        coverage[number] = {"author_pages": list(range(before.page, before.last_page + 1)),
                            "proof_pages": list(range(after.page, after.last_page + 1)),
                            "matched_rows": len(common_rows), "matched_columns": len(common_columns),
                            "compared_cells": compared_cells - table_start}

    metrics = dict(matched_tables=compared_tables, compared_cells=compared_cells,
                   author_tables=len(old_tables), proof_tables=len(new_tables), table_coverage=coverage)
    return findings, warnings, metrics
