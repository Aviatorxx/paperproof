"""Locate explicitly ordered relative improvements in prose and grouped tables."""

from dataclasses import dataclass
import re

from .alignment import cell_from, word_center
from .consistency import BASIS, normalize
from .tables import Cell, key, page_captions, scalar


METRIC = re.compile(r"(?<!\w)(?:Hit\s*@\s*\d+|MRR|MAP|NDCG\s*@\s*\d+|F[ -]?1|BLEU|ROUGE-L|WER)(?!\w)", re.I)
LIST_HEADER = re.compile(r"\b(?:terms of|measured by|metrics\s+(?:are|include)|evaluated (?:with|on))\s*$", re.I)
PERCENTAGE = r"[-+]?\d+(?:\.\d+)?\s*%"
LIST = rf"(?P<values>{PERCENTAGE}(?:\s*(?:,|and)\s*{PERCENTAGE})+)"
HEADER = re.compile(r"\bBaseline\s+(?:Technique|Method|Variant)\b", re.I)
ORIGINAL = re.compile(r"^(?:Original|Baseline)\b", re.I)


@dataclass(frozen=True)
class Improvement:
    table: str
    baseline: str
    metric: str
    order: tuple[str, ...]
    body: Cell
    table_value: Cell
    body_basis: Cell
    table_basis: Cell


def indexed_words(words):
    parts, spans, position = [], [], 0
    for word in words:
        text = normalize(word["text"])
        parts.append(text)
        spans.append((position, position + len(text), word))
        position += len(text) + 1
    return " ".join(parts), spans


def words_at(spans, start, end):
    return [word for left, right, word in spans if left < end and right > start]


def metric_name(value):
    clean = re.sub(r"[-\s]", "", value).casefold()
    if clean.startswith("hit@"):
        return "Hit@" + clean.split("@")[1]
    if clean.startswith("ndcg@"):
        return "NDCG@" + clean.split("@")[1]
    return "ROUGE-L" if clean == "rougel" else clean.upper()


def percent_cells(words, columns, number):
    head_centers = [center for _, center in columns]
    selected = {}
    for word in words:
        parsed = scalar(normalize(word["text"]).strip(",;()"))
        if not parsed or parsed[2] != "%":
            continue
        x = word_center(word)
        index = min(range(len(columns)), key=lambda i: abs(x - head_centers[i]))
        if abs(x - head_centers[index]) > 15:
            continue
        if index in selected:
            return ()
        selected[index] = cell_from([word], Cell, number)
    return tuple(selected[i] for i in range(len(columns))) if len(selected) == len(columns) else ()


def tables_on_page(pages, number):
    """Read relative rows only when a baseline and metric columns are explicit."""
    page = pages.pdf.pages[number - 1]
    lines = pages.lines(number)
    for caption, match in page_captions(page, lines):
        left = caption["x0"] - 5
        for index, (_, words) in enumerate(lines):
            scoped = [word for word in words if word["x0"] >= left]
            if not scoped or not caption["bottom"] <= scoped[0]["top"] <= caption["bottom"] + 95:
                continue
            text, spans = indexed_words(scoped)
            header = HEADER.search(text)
            if not header:
                continue
            metrics = list(METRIC.finditer(text, header.end()))
            if not 2 <= len(metrics) <= 10:
                continue
            columns = []
            for metric in metrics:
                names = words_at(spans, *metric.span())
                columns.append((metric_name(metric[0]), (names[0]["x0"] + names[-1]["x1"]) / 2))
            order = tuple(name for name, _ in columns)
            if len(set(order)) != len(order):
                continue
            technique = words_at(spans, header.start(), header.end())[-1]["x0"] - 6
            split = columns[0][1] - 15
            right = columns[-1][1] + 18
            baseline, active, previous = [], False, scoped[0]["top"]
            for _, line in lines[index + 1:]:
                row = [w for w in line if left <= w["x0"] <= right]
                if not row:
                    continue
                top = min(w["top"] for w in row)
                if top - previous > 23:
                    break
                previous = top
                label_words = [w for w in row if technique <= w["x0"] < split]
                label = normalize(" ".join(w["text"] for w in label_words))
                if ORIGINAL.match(label):
                    baseline, active = [], True
                if not active:
                    continue
                baseline.extend(w["text"] for w in row if w["x0"] < technique)
                basis = BASIS["relative_change"].fullmatch(label)
                if basis:
                    values = percent_cells(row, columns, number)
                    if values and baseline:
                        yield match[1].upper(), normalize(" ".join(baseline)), order, values, cell_from(label_words, Cell, number)
                    active = False
            break


def listed_orders(text, end):
    hits = [m for m in METRIC.finditer(text, 0, end)]
    for i, begin in enumerate(hits):
        if not LIST_HEADER.search(text[max(0, begin.start() - 45):begin.start()]):
            continue
        names = [metric_name(begin[0])]
        previous = begin.end()
        for hit in hits[i + 1:]:
            between = text[previous:hit.start()]
            if not re.fullmatch(r"\s*(?:,\s*(?:and\s+)?|and\s+)", between, re.I):
                break
            names.append(metric_name(hit[0]))
            previous = hit.end()
        if len(names) >= 2:
            yield tuple(names)


def relative_links(pages, blocks):
    table_cache = {}
    for number, role, words in blocks:
        if role not in {"abstract", "body", "figure_caption"}:
            continue
        text, spans = indexed_words(words)
        cues = list(BASIS["relative_change"].finditer(text))
        if not cues:
            continue
        if number not in table_cache:
            table_cache[number] = list(tables_on_page(pages, number))
        groups = table_cache[number]
        for cue in cues:
            orders = set(listed_orders(text, cue.start()))
            if not orders:
                continue
            end = min(cue.end() + 1000, len(text))
            references = re.findall(r"\bTable\s+([A-Z]?\d+)\b", text[max(0, cue.start() - 450):cue.start()], re.I)
            for table, baseline, order, cells, table_basis in groups:
                alternatives = [entry for entry in groups if key(entry[1]) == key(baseline) and entry[2] == order]
                if order not in orders or len(alternatives) != 1 or (references and table not in references):
                    continue
                pattern = re.compile(LIST + r"\s+for\s+" + re.escape(baseline) + r"(?!\w)", re.I)
                matches = list(pattern.finditer(text, cue.end(), end))
                if len(matches) != 1:
                    continue
                series = matches[0]
                values = list(re.finditer(PERCENTAGE, series["values"]))
                if len(values) != len(order):
                    continue
                context = cell_from(words_at(spans, *cue.span()), Cell, number)
                located = []
                for mark, name, printed in zip(values, order, cells, strict=True):
                    a, b = mark.span()
                    start = series.start("values")
                    found = words_at(spans, start + a, start + b)
                    if not found:
                        break
                    body = cell_from(found, Cell, number)
                    if not scalar(normalize(body.text).strip(" ,;:()[]")):
                        break
                    located.append(Improvement(table, baseline, name, order, body, printed, context, table_basis))
                if len(located) == len(order):
                    yield from ((role, item) for item in located)
