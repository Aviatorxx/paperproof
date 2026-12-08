"""Read repeated-header long tables with two left-side row groups."""

from bisect import bisect_right
import re

from .alignment import cell_from, page_lines, word_center


def scientific_cell(words, cell, page):
    item = cell_from(words, cell, page)
    if len(words) != 3 or words[1]["text"] != "×":
        return item
    power = words[2]["chars"]
    if len(power) < 3 or "".join(char["text"] for char in power[:2]) != "10":
        return item
    exponent = "".join(char["text"] for char in power[2:])
    if (not re.fullmatch(r"[+-−]?[0-9]+", exponent)
            or any(char["size"] >= power[0]["size"] * .88 for char in power[2:])):
        return item
    return cell(f"{words[0]['text']} × 10^{exponent}", page, item.bbox)


def rules_for(page):
    edges = sorted((edge["x0"], edge["x1"], edge["top"]) for edge in page.horizontal_edges
                   if edge["x1"] - edge["x0"] >= 26)
    return list(dict.fromkeys(tuple(round(value, 1) for value in edge) for edge in edges))


def intervals(boundaries):
    return zip(boundaries, boundaries[1:])


def read_grouped(page, caption, cell, scalar, inherited="", next_caption=None):
    """Use scoped rules to read hierarchical labels, rather than filling blanks by row."""
    rules = rules_for(page)
    candidates = sorted((edge for edge in rules if edge[0] <= caption["x0"] <= edge[1]
                         and edge[1] - edge[0] >= 220 and caption["top"] < edge[2] <= caption["top"] + 32),
                        key=lambda edge: edge[2])
    for left, right, top in candidates:
        limit = min(page.bbox[3] - 15, next_caption) if next_caption is not None else page.bbox[3] - 15
        own = [edge for edge in rules if left - 1 <= edge[0] and edge[1] <= right + 1
               and top + 2 <= edge[2] < limit]
        full = sorted({y for a, b, y in own if abs(a - left) <= 1 and abs(b - right) <= 1})
        if len(full) < 2 or full[0] - top > 48:
            continue
        header_bottom = full[0]
        underlines = [(a, b, y) for a, b, y in own if top < y < header_bottom and b < right - 2]
        if len(underlines) < 2 or max(row[2] for row in underlines) - min(row[2] for row in underlines) > 1:
            continue
        underlines.sort()
        first = underlines[0][0]
        if first - left < 45 or any(a[1] >= b[0] for a, b in zip(underlines, underlines[1:])):
            continue
        bottom = full[-1]
        inner = sorted({y for a, b, y in own if left + 5 < a < first - 25 and abs(b - right) <= 1
                        and header_bottom + 3 < y < bottom - 3})
        if not inner:
            continue
        split = sorted({a for a, b, y in own if y in inner and abs(b - right) <= 1})
        if len(split) != 1:
            continue
        result = read_banded(page, cell, scalar, inherited, left, top, right, bottom,
                             header_bottom, full, inner, split[0], underlines)
        if result is not None:
            return result
    return None


def read_banded(page, cell, scalar, inherited, left, top, right, bottom,
                header_bottom, outer_rules, inner_rules, group_split, underlines):
    lines = page_lines(page.crop((left, top, right, bottom)), return_chars=True)
    first_value = underlines[0][0] - 2
    header_words = [word for y, words in lines if y < underlines[0][2] for word in words]
    leading = [word for word in header_words if word_center(word) < first_value]
    if len(leading) != 3 or not all(word["text"].isalpha() for word in leading):
        return None
    id_header, group_header, leaf_header = sorted(leading, key=word_center)
    leaf_start = leaf_header["x0"] - 4
    if not word_center(id_header) < group_split < word_center(group_header) < leaf_start:
        return None
    separators = [(a[1] + b[0]) / 2 for a, b in zip(underlines, underlines[1:])]
    headers = [[] for _ in underlines]
    for word in header_words:
        if word_center(word) >= first_value:
            headers[bisect_right(separators, word_center(word))].append(word)
    if any(not words for words in headers):
        return None
    page_number = page.page_number
    result = [[cell_from(leading, cell, page_number),
               *(cell_from(words, cell, page_number) for words in headers)]]
    body = [(y, words) for y, words in lines if header_bottom < y < bottom]

    def group_text(lower, upper, start, end):
        words = [word for y, line in body if lower < y < upper for word in line
                 if start <= word_center(word) < end]
        return " ".join(word["text"] for word in words)

    last_id = inherited
    for low, high in intervals(outer_rules):
        if high - low < 5:
            continue
        explicit = group_text(low, high, left, group_split)
        if explicit:
            last_id = explicit
        if not last_id:
            return None
        subdivisions = [low, *(y for y in inner_rules if low < y < high), high]
        for start, end in intervals(subdivisions):
            subgroup = group_text(start, end, group_split, leaf_start)
            for y, words in body:
                if not start < y < end:
                    continue
                leaf = [word for word in words if leaf_start <= word_center(word) < first_value]
                values = [[] for _ in headers]
                for word in words:
                    if word_center(word) >= first_value:
                        values[bisect_right(separators, word_center(word))].append(word)
                if not any(values):
                    continue
                if not subgroup or not leaf or any(not group for group in values):
                    return None
                cells = [scientific_cell(group, cell, page_number) for group in values]
                if any(item.text not in {"–", "—", "-"} and scalar(item.text) is None for item in cells):
                    return None
                name = cell_from(leaf, cell, page_number)
                label = f"{last_id} / {subgroup} / {name.text}"
                result.append([cell(label, page_number, name.bbox), *cells])
    if len(result) > 2:
        return result, last_id
    return None
