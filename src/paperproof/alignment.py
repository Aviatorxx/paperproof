"""Geometry fallback for tables with a readable caption and aligned columns."""

from bisect import bisect_right
from collections import Counter
from math import ceil
from statistics import median


def page_lines(page, return_chars=False):
    words = sorted(page.extract_words(x_tolerance=1.3, y_tolerance=2, return_chars=return_chars),
                   key=lambda word: ((word["top"] + word["bottom"]) / 2, word["x0"]))
    lines = []
    for word in words:
        y = (word["top"] + word["bottom"]) / 2
        if not lines or y - lines[-1][0] > 2.4:
            lines.append((y, []))
        lines[-1][1].append(word)
    return [(y, sorted(line, key=lambda word: word["x0"])) for y, line in lines]


def word_center(word):
    return (word["x0"] + word["x1"]) / 2


def cell_from(words, cell, page_number):
    return cell(" ".join(word["text"] for word in words), page_number,
                (min(word["x0"] for word in words), min(word["top"] for word in words),
                 max(word["x1"] for word in words), max(word["bottom"] for word in words)))


def numeric_tail(words, scalar):
    """Take the rightmost values; keep at least one token for a row label."""
    index = len(words)
    values = []
    while index > 1:
        word = words[index - 1]
        text = word["text"]
        if text in {"-", "–", "—"} or scalar(text) is not None:
            values.append(word)
            index -= 1
            continue
        if index > 2:
            previous = words[index - 2]
            combined = previous["text"] + " " + text
            if word["x0"] - previous["x1"] <= 5 and scalar(combined) is not None:
                values.append({**previous, "text": combined, "x1": word["x1"]})
                index -= 2
                continue
        break
    if len(values) < 2 or sum(scalar(word["text"]) is not None for word in values) < 2:
        return None
    label = words[:index]
    if values[-1]["x0"] - label[-1]["x1"] < 6:
        return None
    return label, values[::-1]


def coherent_runs(lines, scalar):
    runs = []
    for index, (y, words) in enumerate(lines):
        parsed = numeric_tail(words, scalar)
        if parsed is None:
            continue
        label, values = parsed
        centers = [word_center(word) for word in values]
        if runs:
            reference, previous = runs[-1]
            last_y = lines[previous[-1][0]][0]
            if (y - last_y <= 48 and len(reference) == len(centers)
                    and all(abs(a - b) <= 8 for a, b in zip(reference, centers))):
                previous.append((index, label, values))
                continue
        runs.append((centers, [(index, label, values)]))
    return [items for _, items in runs if len(items) >= 2]


def split_headers(lines, run, cell, page_number):
    start, label, _ = run[0]
    centers = [median(word_center(row[2][col]) for row in run) for col in range(len(run[0][2]))]
    first_gap = centers[0] - label[-1]["x1"]
    dividers = [centers[0] - min(first_gap / 2, (centers[1] - centers[0]) / 2)]
    dividers.extend((left + right) / 2 for left, right in zip(centers, centers[1:]))
    candidates = []
    for y, words in lines[max(0, start - 6):start]:
        if lines[start][0] - y > 52:
            continue
        groups = [[] for _ in range(len(centers) + 1)]
        for word in words:
            groups[bisect_right(dividers, word_center(word))].append(word)
        filled = sum(bool(group) for group in groups[1:])
        candidates.append((filled, y, groups))
    if not candidates:
        return None
    count, anchor, groups = max(candidates, key=lambda candidate: candidate[:2])
    if count < max(2, ceil(len(centers) * .72)):
        return None
    groups = [words.copy() for words in groups]
    for _, y, suffix in candidates:
        if not 0 < y - anchor <= 15:
            continue
        for index, words in enumerate(suffix):
            groups[index].extend(words)
    # Words split mid-header cannot be safely named even when a value is aligned.
    if any(not group for group in groups[1:]):
        return None
    headers = [cell_from(words, cell, page_number) if words else cell("", page_number, (0, 0, 0, 0))
               for words in groups]
    if any(len(header.text) > 64 or len(header.text.split()) > 8 for header in headers[1:]):
        return None  # A neighbouring prose column is not a metric heading.
    return headers


def infer_rows(lines, page, caption, cell, scalar):
    """Find nearby numeric runs with repeated x coordinates and a real header."""
    middle = (page.bbox[0] + page.bbox[2]) / 2
    bounds = [(page.bbox[0], page.bbox[2])]
    left, right = (page.bbox[0], middle) if caption["x0"] < middle else (middle, page.bbox[2])
    bounds.append((left, right))
    caption_y = caption["top"]
    options = []
    for left, right in bounds:
        panel = [(y, [word for word in words if left <= word_center(word) < right]) for y, words in lines
                 if abs(y - caption_y) < 345]
        for side in (-1, 1):
            region = [(y, words) for y, words in panel if words and (y - caption_y) * side > 5]
            for run in coherent_runs(region, scalar):
                edge = run[-1][0] if side < 0 else run[0][0]
                distance = abs(region[edge][0] - caption_y)
                if distance > (75 if side < 0 else 115):
                    continue
                header = split_headers(region, run, cell, page.page_number)
                if header is None:
                    continue
                left_edge = run[0][1][0]["x0"]
                right_edge = run[0][2][-1]["x1"]
                tolerance = min(65, max(45, (right_edge - left_edge) * .25))
                if not left_edge - tolerance <= caption["x0"] < right_edge:
                    continue
                body = [[cell_from(label, cell, page.page_number),
                         *(cell_from([word], cell, page.page_number) for word in values)]
                        for _, label, values in run]
                normalized_labels = [row[0].text.casefold() for row in body]
                if len(set(normalized_labels)) != len(normalized_labels):
                    body = qualify_repeated_labels(body, normalized_labels, region, run, cell, page.page_number)
                    if not body:
                        continue
                options.append((distance, -len(run[0][2]), -len(body), [header, *body]))
    if not options:
        return []
    return min(options, key=lambda option: option[:3])[3]


def qualify_repeated_labels(body, labels, lines, run, cell, page):
    duplicates = Counter(labels)
    group = ""
    previous = run[0][0] - 1
    for row, label, (index, label_words, values) in zip(body, labels, run, strict=True):
        intervening = [words for _, words in lines[previous + 1:index] if words]
        aligned = [words for words in intervening if abs(words[0]["x0"] - label_words[0]["x0"]) <= 5
                   and words[-1]["x1"] < values[0]["x0"] - 8]
        if len(aligned) == 1:
            group = " ".join(word["text"] for word in aligned[0])
        elif intervening:
            group = ""
        if duplicates[label] > 1:
            if not group:
                return []
            row[0] = cell(f"{group} / {row[0].text}", page, row[0].bbox)
        previous = index
    if len({row[0].text.casefold() for row in body}) != len(body):
        return []
    return body
