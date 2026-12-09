"""Link a paper-defined average relative gain symbol to scoped columns."""

import re

from .alignment import cell_from, word_center
from .consistency import normalize
from .discovery_layout import DATA_LABEL, line_text
from .relative_links import indexed_words, words_at
from .tables import Cell, key, scalar, word_groups


SYMBOL = r"[Δ∆δ]\s*[A-Za-z]{1,3}(?!\w)"
DEFINITION = re.compile(
    rf"\b(?:average|mean)\s+relative\s+(?:improvement|gain)\b.{{0,125}}?(?P<symbol>{SYMBOL})", re.I)
SCORE = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?\s*%(?!\w)")
OTHER_METRIC = re.compile(r"\b(?:avg\.|average performance|mean score|percentage points?)", re.I)


def symbol_definitions(blocks):
    found = {}
    for number, _, words in blocks:
        text, spans = indexed_words(words)
        for match in DEFINITION.finditer(text):
            symbol = re.sub(r"\s+", "", match["symbol"]).casefold()
            if symbol not in found:
                basis = cell_from(words_at(spans, match.start(), match.start() + len(
                    re.match(r"\b(?:average|mean)\s+relative\s+(?:improvement|gain)", match[0], re.I)[0])),
                    Cell, number)
                found[symbol] = basis
    return found


def columns_for_symbol(band, symbol):
    if "(%)" not in band.title:
        return
    for i, (_, words) in enumerate(band.lines[:11]):
        markers = [w for w in words if re.sub(r"\s+", "", w["text"]).casefold() == symbol]
        if len(markers) < 2 or i < 2:
            continue
        _, family_row = band.lines[i - 1]
        _, dataset_row = band.lines[i - 2]
        groups = [group for group in word_groups(family_row) if re.search(r"\bbackbone\b", line_text(group), re.I)]
        datasets = [w for w in dataset_row if DATA_LABEL.fullmatch(w["text"])]
        if len(groups) != len(markers) or not 2 <= len(datasets) <= len(groups):
            continue
        fields = []
        for marker, group in zip(markers, groups, strict=True):
            x = sum(map(word_center, group)) / len(group)
            dataset = min(datasets, key=lambda w: abs(word_center(w) - x))
            name = re.sub(r"\s+backbone\b", "", line_text(group), flags=re.I)
            fields.append((key(dataset["text"]), key(name), marker))
        if len({(dataset, backbone) for dataset, backbone, _ in fields}) != len(fields):
            continue
        for _, row in band.lines[i + 1:]:
            method = row[0]["text"]
            if not DATA_LABEL.fullmatch(method):
                continue
            for dataset, backbone, marker in fields:
                nearby = [w for w in row[1:] if abs(word_center(w) - word_center(marker)) <= 14
                          and scalar(w["text"]) is not None]
                if len(nearby) == 1:
                    yield key(method), dataset, backbone, band, cell_from(nearby, Cell, band.page)
        return


def symbolic_links(blocks, bands):
    for symbol, basis in symbol_definitions(blocks).items():
        cells = [item for band in bands for item in columns_for_symbol(band, symbol)]
        if not cells:
            continue
        for page, role, words in blocks:
            text, spans = indexed_words(words)
            syntax = re.compile(re.escape(symbol) + r"\s*\)", re.I)
            for mark in syntax.finditer(text):
                before = text[max(0, mark.start() - 125):mark.start()]
                after = text[mark.end():mark.end() + 125]
                for score in SCORE.finditer(after):
                    if OTHER_METRIC.search(after[:score.start()]):
                        continue
                    remainder = after[score.end():]
                    matches = [item for item in cells if re.search(r"(?<![\w-])" + re.escape(item[0]) +
                               r"(?![\w-])", before, re.I) and
                               re.search(r"(?<!\w)" + re.escape(item[2]) + r"(?!\w)", before, re.I) and
                               re.match(r"\s+on\s+" + re.escape(item[1]) + r"(?!\w)", remainder, re.I)]
                    if len(matches) != 1:
                        continue
                    found = words_at(spans, mark.end() + score.start(), mark.end() + score.end())
                    if found:
                        body = cell_from(found, Cell, page)
                        yield role, body, basis, normalize(before + mark[0] + after), matches[0]
