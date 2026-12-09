"""Geometry for discovery in captioned tables with inline section headings."""

from collections import defaultdict
from dataclasses import dataclass, replace
import re

from .alignment import cell_from, word_center
from .consistency import normalize
from .grouped import rules_for
from .relative_links import indexed_words, words_at
from .tables import Cell, key, page_captions, scalar


@dataclass
class TableBand:
    page: int
    number: str
    title: str
    bbox: tuple
    lines: list
    caption_words: tuple = ()


def line_text(words):
    return normalize(" ".join(w["text"] for w in words))


def caption_aligned(x, rule):
    left, right, _ = rule
    return left - (right - left) * .24 <= x < right - 36


def caption_block(lines, caption, left, right, stop):
    """Follow wrapped lines in the caption's column without consuming a new block."""
    y = caption["top"]
    result = []
    previous = None
    for top, line in lines:
        if not y - 4 <= top < min(stop, y + 76):
            continue
        words = [w for w in line if min(left - 2, caption["x0"] - 1) <= w["x0"] <= right + 6]
        if not words:
            continue
        row = line_text(words)
        if previous is not None and (top - previous > 17 or
                                     re.match(r"^(?:Fig(?:ure)?\.?\s+\d|Table\s+[A-Z]?\d|\d+\.\d+\.?\s+[A-Z])", row)):
            break
        result.extend(words)
        previous = top
    return tuple(result)


def numeric_tail(lines, rules, top):
    """Find the end of a band with an open bottom, using the last data row."""
    for left, right, edge in sorted(rules, key=lambda rule: -rule[2]):
        if not 0 < top - edge <= 110:
            continue
        for y, line in reversed(lines):
            if y >= top:
                continue
            if top - y > 29 or y < edge:
                break
            words = [w for w in line if left - 2 <= word_center(w) <= right + 2]
            count = sum(scalar(w["text"]) is not None for w in words)
            if count >= 2 and len(words) >= 4:
                return [(left, right, max(w["bottom"] for w in words) + 1)]
    return []


def opening_headers(crop, edge, caption_bottom):
    """Recover a header above the first rule under a top caption."""
    prior = [(y, words) for y, words in crop if words and max(caption_bottom, edge - 32) <= y < edge]
    markers = [i for i, (_, row) in enumerate(prior) if len(row) >= 3
               and any(MODEL_HEADING.fullmatch(w["text"]) for w in row[:4])]
    if not markers:
        return []
    anchor = markers[-1]
    first = anchor
    while first > max(0, anchor - 2) and prior[first][0] - prior[first - 1][0] <= 13:
        first -= 1
    header = prior[first:]
    if not any(VISION_METRICS["mIoU"].search(line_text(words)) for _, words in header):
        return []
    return header


def continued_numeric_rows(crop, end, next_caption):
    """Allow an open footer when rows continue uninterrupted past an internal rule."""
    continuation = []
    previous = end
    for top, words in crop:
        if top < end or not words:
            continue
        if top >= next_caption or top - previous > 18:
            break
        if len(words) < 4 or sum(scalar(w["text"]) is not None for w in words) < 2:
            break
        continuation.append((top, words))
        previous = top
    return continuation


def table_bands(pages):
    for n, page in enumerate(pages.pdf.pages, 1):
        lines = pages.lines(n)
        captions = page_captions(page, lines)
        if not captions:
            continue
        rules = [r for r in rules_for(page) if r[1] - r[0] >= 120]
        occupied = []
        for cap, match in captions:
            x, y = cap["x0"], cap["top"]
            aligned = [r for r in rules if caption_aligned(x, r)]
            previous = [r for r in aligned if 0 <= y - r[2] <= 29]
            if not previous:
                previous = numeric_tail(lines, aligned, y)
            following = [r for r in aligned if 0 <= r[2] - cap["bottom"] <= 112]
            for above, edges in ((True, previous), (False, following)):
                if not edges:
                    continue
                left, right, edge = (max if above else min)(edges, key=lambda r: r[2])
                same = [t for a, b, t in aligned if abs(a - left) < 2 and abs(b - right) < 2]
                near_captions = [c["top"] for c, _ in captions if c is not cap and caption_aligned(
                    c["x0"], (left, right, edge))]
                if above:
                    fence = max((t + 18 for t in near_captions if t < y), default=page.bbox[1])
                    start, end = min((t for t in same if fence < t < edge - 8), default=edge), edge
                    body_start = max(start - 24, fence)
                else:
                    fence = min((t for t in near_captions if t > y), default=page.bbox[3])
                    start, end = edge, max((t for t in same if edge + 8 < t < fence), default=edge)
                    body_start = edge
                if end - start < 18 or any(
                        min(right, r) - max(left, l) > (right - left) / 2
                        and min(end, b) - max(start, t) > 8 for l, t, r, b in occupied):
                    continue
                crop = [(top, [w for w in words if left - 2 <= word_center(w) <= right + 2]) for top, words in lines]
                body = [(top, row) for top, row in crop if row and body_start <= top < end]
                if not body:
                    continue
                header = opening_headers(crop, start, cap["bottom"]) if not above else []
                caption_words = [w for top, row in lines if y - 3 <= top < (y + 23 if above else start)
                                 for w in row if min(left - 2, x - 1) <= word_center(w) <= right + 5]
                title = re.sub(r"(?<=\w)-\s+(?=[a-z])", "", line_text(caption_words))
                if header and near_captions and SEGMENTATION_DATASET.search(title):
                    more = continued_numeric_rows(crop, end, fence)
                    if more:
                        body.extend(more)
                        end = max(w["bottom"] for w in more[-1][1]) + 1
                occupied.append((left, start, right, end))
                stop = page.bbox[3] if above else header[0][0] if header else start
                yield TableBand(n, match[1].upper(), title or (match[2] or match[3]),
                                (left - 2, header[0][0] if header else body_start, right + 2, end), header + body,
                                caption_block(lines, cap, left, right, stop))
                break


def word_columns(words, markers):
    """Read at most one scalar per heading; retain the original bounding box."""
    for label, center in markers:
        eligible = [w for w in words if abs(word_center(w) - center) <= 17
                    and min(markers, key=lambda item: abs(item[1] - word_center(w)))[0] == label
                    and scalar(normalize(w["text"]))]
        if len(eligible) == 1:
            yield label, eligible[0]


SPLIT_HEADER = re.compile(r"^#?\s*(train(?:ing)?|test(?:ing)?|validation|dev)(?:\s+(?:set|split|size|count))?$", re.I)
DATA_LABEL = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)*")
SPLIT_ROW_LABEL = re.compile(r"(?<![\w-])(" + DATA_LABEL.pattern + r")\s+"
                             r"(train(?:ing)?|test(?:ing)?|validation|dev)\b", re.I)
PAREN_COUNT = re.compile(r"\(\s*([0-9]+(?:,[0-9]{3})*)\s+(?:samples?|examples?|instances?)\s*\)", re.I)
ROW_COUNT_HEADER = re.compile(r"^#?(?:data|count|size|samples?|examples?|instances?)$", re.I)


def split_name(text):
    word = text.casefold().lstrip("# ")
    return "validation" if word == "dev" else word.removesuffix("ing")


def split_table_counts(bands):
    for band in bands:
        if not re.search(r"\bdatasets?\b", band.title, re.I) or not re.search(
                r"\b(?:splits?|counts?|statistics|examples?|size)\b", band.title, re.I):
            continue
        for i, (_, words) in enumerate(band.lines):
            if words[0]["text"].casefold() != "dataset":
                continue
            markers = [(split_name(w["text"]), word_center(w)) for w in words[1:] if SPLIT_HEADER.fullmatch(w["text"])]
            # A preceding '#' separates count headings from later text such as 'EVAL. SPLIT'.
            tagged = [(split_name(w["text"]), word_center(w)) for j, w in enumerate(words)
                      if j > 0 and words[j - 1]["text"] == "#" and SPLIT_HEADER.fullmatch(w["text"])]
            markers = tagged or markers
            if len(markers) < 2 or len({m[0] for m in markers}) != len(markers):
                matches = row_split_counts(band, i) or nested_split_counts(band, i)
                if len({name for name, _, _ in matches}) >= 2:
                    yield band, matches
                    break
                continue
            label_x = words[0]["x0"]
            matches = []
            for _, row in band.lines[i + 1:]:
                first = row[0]
                if abs(label_x - first["x0"]) > 7 or not DATA_LABEL.fullmatch(first["text"]):
                    continue
                for split, word in word_columns(row, markers):
                    matches.append((first["text"], split, cell_from([word], Cell, band.page)))
            if len({name for name, _, _ in matches}) >= 2:
                yield band, matches
                break


def row_split_counts(band, header_index):
    """Resolve a vertical split column under a merged dataset label."""
    _, header = band.lines[header_index]
    split = next((word for word in header if key(word["text"]) == "split"), None)
    count = next((word for word in reversed(header) if ROW_COUNT_HEADER.fullmatch(word["text"])), None)
    if not split or not count or count["x0"] - split["x1"] < 8:
        return []
    label = ""
    matches = []
    previous = band.lines[header_index][0]
    for top, words in band.lines[header_index + 1:]:
        if top - previous > 25:
            break
        source = [w for w in words if w["x1"] < split["x0"] - 7]
        if source:
            label = source[0]["text"] if DATA_LABEL.fullmatch(source[0]["text"]) else ""
        mode = next((w["text"] for w in words if abs(w["x0"] - split["x0"]) <= 12
                     and SPLIT_HEADER.fullmatch(w["text"])), None)
        value = [w for w in words if abs(word_center(w) - word_center(count)) <= 15 and scalar(w["text"])]
        if label and mode and len(value) == 1:
            matches.append((label, split_name(mode), cell_from(value, Cell, band.page)))
        previous = top
    return matches


def nested_split_counts(band, header_index):
    """Use the printed dataset and split just above a parenthesized count."""
    matches = []
    rows = band.lines[header_index + 1:]
    for i, (top, labels) in enumerate(rows):
        text, spans = indexed_words(labels)
        scopes = list(SPLIT_ROW_LABEL.finditer(text))
        if not scopes:
            continue
        candidates = []
        for lower, numbers in rows[i + 1:i + 4]:
            if lower - top >= 17:
                break
            below, numeric_spans = indexed_words(numbers)
            if SPLIT_ROW_LABEL.search(below):
                break
            for match in PAREN_COUNT.finditer(below):
                token = words_at(numeric_spans, *match.span(1))
                if len(token) == 1:
                    candidates.append((word_center(token[0]), token[0]))
            if candidates:
                break
        seen = set()
        for scope in scopes:
            name, split = scope.groups()
            fields = words_at(spans, *scope.span())
            center = (fields[0]["x0"] + fields[-1]["x1"]) / 2
            nearest = [word for x, word in candidates if abs(x - center) <= 21]
            if len(nearest) == 1:
                token = nearest[0]
                if token["x0"] in seen:
                    continue
                seen.add(token["x0"])
                matches.append((name, split_name(split), cell_from(nearest, Cell, band.page)))
    return matches


VISION_METRICS = {
    "top-1 accuracy": re.compile(r"(?<!\w)(?:top[ -]?1(?:\s+acc\.?|\s+accuracy)?|acc@1)(?!\w|\s+error)", re.I),
    "top-5 accuracy": re.compile(r"(?<!\w)(?:top[ -]?5(?:\s+acc\.?|\s+accuracy)?|acc@5)(?!\w|\s+error)", re.I),
    "mIoU": re.compile(r"(?<!\w)m\s*IoU(?![A-Za-z])", re.I),
}
MODEL_HEADING = re.compile(r"\b(?:model|method|network|backbone)\b", re.I)
MODEL_ID = re.compile(r"[A-Za-z][A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)+(?:[./][A-Za-z0-9]+)*")
TRAIN_BLOCK = re.compile(r"\bImageNet[- ]?(1k|21k|22k)\s+(?:pre[- ]?)?trained\b", re.I)
SEGMENTATION_DATASET = re.compile(r"\b(?:ADE20K|Cityscapes|PASCAL[- ]Context|"
                                  r"COCO[- ]Stuff(?:[- ](?:10K|164K))?|COCO\s+val2017)\b", re.I)
SCALE_HEADER = re.compile(r"(?<![\w-])\(?\+?(s\.?s\.?|m\.?s\.?|single[- ]scale|multi[- ]scale)"
                          r"(?:\s*\+\s*flip)?\)?\*?(?![\w-])", re.I)
CLASS_SCOPE = re.compile(r"\b([1-9][0-9]{1,2})[ -]+class(?:es)?\b", re.I)
METRIC_CLASS = re.compile(r"\s*(?:\(\s*)?([1-9][0-9]{1,2})(?:[ -]+class(?:es)?)?\)?(?!\d|\.\d)", re.I)
BENCHMARK_HEADER = re.compile(
    r"(?:ImageNet(?:[- ]?(?:1K|[ACR]|V2|Sketch))?|IN-(?:1K|[ACR]|V2)|ImNet|Sketch|Real|V2|val|validation|test)"
    r"(?:[↑↓])?", re.I)


def vision_dataset(heading):
    axes = [word.strip("↑↓").casefold() for word in heading.split()]
    for suffix in ("a", "c", "r", "v2", "sketch", "real"):
        if {f"in-{suffix}", f"imagenet-{suffix}"} & set(axes) or suffix in {"v2", "sketch", "real"} and suffix in axes:
            return "imagenet" + suffix
    return "imagenet"


@dataclass(frozen=True)
class MetricCell:
    band: TableBand
    metric: str
    model: str
    dataset: str
    partition: str
    training: str
    row_label: str
    heading: str
    cell: Cell
    input_size: str
    evaluation_scale: str = ""
    configuration: str = ""
    class_count: int | None = None
    backbone: str = ""
    owned: bool = False
    inference_steps: int | None = None


@dataclass(frozen=True)
class MetricHeading:
    metric: str
    center: float
    label: str
    scale: str = ""
    class_count: int | None = None


def scale_name(label):
    label = re.sub(r"[^a-z]", "", label.casefold())
    return "single-scale" if label in {"ss", "singlescale"} else "multi-scale"


def metric_header(rows, index, run):
    header = rows[max(run, index - 3):index + 1]
    words = rows[index][1]
    text, spans = indexed_words(words)
    standalone_scale = [w for w in words if re.fullmatch(r"\+\s*m\.?s\.?", w["text"], re.I)]
    class_words = []
    result = []
    for metric, pattern in VISION_METRICS.items():
        for match in pattern.finditer(text):
            core = words_at(spans, *match.span())
            x = (core[0]["x0"] + core[-1]["x1"]) / 2
            above = [w for _, row in header for w in row if abs(word_center(w) - x) <= 14]
            group = [w for w in above if w not in core and BENCHMARK_HEADER.fullmatch(w["text"])]
            scale = ""
            class_count = None
            if metric == "mIoU":
                stop = match.end()
                classes = METRIC_CLASS.match(text, stop)
                if classes:
                    class_count = int(classes[1])
                    labels = words_at(spans, *classes.span(1))
                    class_words.extend(labels)
                    group.extend(w for w in words_at(spans, stop, classes.end()) if w not in core)
                    stop = classes.end()
                nearby = [w for top, row in rows[index + 1:index + 4] for w in row
                          if top - rows[index][0] <= 15 and abs(word_center(w) - x) <= 13
                          and SCALE_HEADER.fullmatch(w["text"])]
                units = [w for top, row in rows[index:index + 4] for w in row
                         if top - rows[index][0] <= 15 and abs(word_center(w) - x) <= 17
                         and w["text"] == "(%)"]
                modes = {scale_name(m[1]) for m in SCALE_HEADER.finditer(line_text(core + nearby))}
                suffix = re.match(r"\s*[-–]?\s*" + SCALE_HEADER.pattern, text[stop:], re.I)
                if suffix:
                    suffix_words = words_at(spans, stop, stop + suffix.end())
                    if not any(w in standalone_scale for w in suffix_words):
                        modes.add(scale_name(suffix[1]))
                        group.extend(w for w in suffix_words if w not in core)
                if len(modes) == 1:
                    scale = modes.pop()
                    group.extend(nearby)
                group.extend(w for w in units if w not in group)
                if class_count and group:
                    x = (min(w["x0"] for w in core + group) + max(w["x1"] for w in core + group)) / 2
            result.append(MetricHeading(metric, x, line_text(group + core), scale, class_count))
    if any(w not in class_words and scalar(normalize(w["text"])) for w in words):
        return ()
    plain = [h for h in result if h.metric == "mIoU" and not h.scale]
    if len(plain) == 1 and len(standalone_scale) == 1:
        word = standalone_scale[0]
        if word_center(word) - plain[0].center >= 15:
            result.append(MetricHeading("mIoU", word_center(word), word["text"], "multi-scale", plain[0].class_count))
    return result


def segmentation_axis(rows, start, end, x, title):
    """Resolve a column's parent dataset using its printed center."""
    for _, words in reversed(rows[start:end + 1]):
        text, spans = indexed_words(words)
        axes = []
        for match in SEGMENTATION_DATASET.finditer(text):
            tokens = words_at(spans, *match.span())
            axes.append(((tokens[0]["x0"] + tokens[-1]["x1"]) / 2, match[0]))
        if len(axes) > 1:
            return key(min(axes, key=lambda item: abs(item[0] - x))[1]).replace("-", "").replace(" ", "")
    datasets = {key(m[0]).replace("-", "").replace(" ", "") for m in SEGMENTATION_DATASET.finditer(title)}
    return next(iter(datasets)) if len(datasets) == 1 else ""


def paired_segmentation_columns(heading, rows, start, end, title):
    columns = [(h, segmentation_axis(rows, start, end, h.center, title)) for h in heading]
    for column, dataset in columns:
        siblings = [h for h, label in columns if label == dataset and h.class_count == column.class_count]
        if (dataset and not column.scale and len(siblings) == 2 and
                any(h.scale == "multi-scale" and re.search(r"\+\s*(?:ms|flip)\b", h.label, re.I) for h in siblings)):
            column = replace(column, scale="single-scale")
        yield column, dataset


OWNED_MODEL = re.compile(r"^([A-Za-z][\w+ /.-]{0,55}?)\s*[#†‡]*\s*\(\s*(?:([^,)]{1,24}),\s*)?ours\s*\)", re.I)
COMPOSITE_METHOD = re.compile(r"^([A-Za-z][\w-]+)[†‡*#]*(?:\s*\[\d+\])?\s*\+\s*([A-Za-z][\w-]+)[†‡*#]*(?=\s|$)")
STEP_ROW = re.compile(r"^[\w-]+\s*\(\s*(?:step\s+([1-9]\d*)|([1-9]\d*)\s+(?:sampling\s+)?steps?)\s*\)", re.I)


def model_row(rows, index, first_metric, backbone_x, segmentation):
    top, words = rows[index]
    prefix = [w for w in words if word_center(w) < first_metric - 37]
    models = [w for w in prefix if MODEL_ID.match(w["text"])]
    configuration = ""
    if segmentation:
        # The model name can span a row with the right-aligned value columns.
        if index > 0 and index + 1 < len(rows):
            earlier, above = rows[index - 1]
            later, below = rows[index + 1]
            if top - earlier <= 13 and later - top <= 13 and line_text(above).endswith("+"):
                lead = MODEL_ID.match(above[0]["text"]) if above else None
                tail = below[0]["text"] if below and below[0]["x0"] < first_metric - 37 else ""
                if lead and DATA_LABEL.fullmatch(tail):
                    return lead[0], key(tail), line_text(above + prefix + below)
        label = line_text(prefix)
        composite = COMPOSITE_METHOD.match(label)
        if composite and (OWNED_MODEL.match(label) or not re.match(r"\s*\[\d+\]", label[composite.end():])):
            return composite[2], key(composite[1]), label
        owned = OWNED_MODEL.match(label)
        if owned:
            return owned[1], key(owned[2] or ""), label
    if models:
        chosen = min(models, key=lambda w: abs(word_center(w) - backbone_x)) if backbone_x else models[0]
        return MODEL_ID.match(chosen["text"])[0], configuration, line_text(prefix)
    return "", "", ""


def vision_table_cells(bands):
    for band in bands:
        if not re.search(r"\bImageNet\b", band.title, re.I) and not SEGMENTATION_DATASET.search(band.title):
            continue
        heading, training, input_pos = [], "", None
        columns = []
        start = 0
        end = 0
        backbone_x = None
        for index, (_, row) in enumerate(band.lines):
            text = line_text(row)
            train_label = TRAIN_BLOCK.search(text)
            if train_label and len(row) <= 10 and not any(scalar(w["text"]) for w in row):
                training = "imagenet" + (train_label[1].lower() if train_label[1].lower() != "1k" else "")
            markers = [w for w in row[:4] if MODEL_HEADING.fullmatch(w["text"])]
            if markers:
                # Retain the preceding cells from a stacked header.
                start = max(0, index - 2)
                heading = []
                backbone_x = next((word_center(w) for w in markers if w["text"].casefold() == "backbone"), None)
            if index - start <= 6 or markers:
                staged = metric_header(band.lines, index, start)
                if markers and not staged:
                    staged = next((h for j in range(index - 1, start - 1, -1)
                                   if (h := metric_header(band.lines, j, start))
                                   and all(item.metric == "mIoU" for item in h)), ())
                if staged:
                    labels = [line_text(ws) for _, ws in band.lines[start:index + 1]]
                    if any(MODEL_HEADING.search(label) for label in labels):
                        if (heading and not markers and band.lines[index][0] - band.lines[end][0] <= 12
                                and all(h.metric == "mIoU" for h in [*heading, *staged])):
                            staged = [*heading, *(h for h in staged if all(abs(p.center - h.center) > 12 for p in heading))]
                        heading = staged
                        end = index
                        if all(h.metric == "mIoU" for h in heading):
                            columns = list(paired_segmentation_columns(heading, band.lines, start, end, band.title))
                        else:
                            columns = [(h, vision_dataset(h.label)) for h in heading]
                        input_pos = next((word_center(w) for _, row in band.lines[start:index + 1] for w in row
                                          if w["text"].casefold() == "size"), None)
            if not heading or len(row) < 4:
                continue
            segmentation = any(h.metric == "mIoU" for h in heading)
            model, configuration, prefix = model_row(band.lines, index, min(h.center for h in heading), backbone_x, segmentation)
            if not model:
                continue
            numeric = [w for w in row if (v := scalar(w["text"])) and v[2] in ("", "%") and 0 <= v[0] <= 100]
            if not numeric:
                continue
            input_size = next((w["text"][:3] for w in row if input_pos is not None
                               and abs(word_center(w) - input_pos) <= 8
                               and re.fullmatch(r"[1-9][0-9]{2}(?:[²2])?", w["text"])), "")
            backbone = next((m[0].casefold() for w in row if backbone_x is not None
                             and abs(w["x0"] - backbone_x) <= 24 and
                             (m := (MODEL_ID.match(w["text"]) or re.fullmatch(r"R\d{2,3}", w["text"], re.I)))), "")
            owned = bool(OWNED_MODEL.match(prefix)) or "(ours)" in prefix.casefold()
            step_label = STEP_ROW.match(prefix) if segmentation else None
            inference_steps = int(step_label[1] or step_label[2]) if step_label else None
            row_results = defaultdict(list)
            for column, dataset in columns:
                metric, center, cue, scale = column.metric, column.center, column.label, column.scale
                tolerance = 14 if segmentation else 12
                result = [w for w in numeric if abs(word_center(w) - center) <= tolerance
                          and min(heading, key=lambda h: abs(h.center - word_center(w))).center == center]
                if len(result) != 1:
                    continue
                if not dataset:
                    continue
                partition = "validation" if re.search(r"\bval\b", cue, re.I) else ""
                # Explicit legend markers are part of the printed scope.
                label = prefix if configuration else line_text(row[:row.index(result[0])])
                row_results[metric, dataset, partition, scale, column.class_count, cue].append(
                    MetricCell(band, metric, model.casefold(), dataset, partition, training, label, cue,
                               cell_from(result, Cell, band.page), input_size, scale, configuration,
                               column.class_count, backbone, owned, inference_steps)
                )
            # Repeated headers without a resolved scope cannot identify a cell.
            for indistinguishable in row_results.values():
                if len(indistinguishable) == 1:
                    yield indistinguishable[0]


MEAN_ACCURACY = re.compile(r"\b(?:mean|average|ave\.)\s+acc(?:uracy)?\.?(?!\w)", re.I)
FGVC_COLUMNS = re.compile(r"\b(?:CUB|NABirds|Oxford|Stanford)\b", re.I)
IMAGENET_PRETRAIN = re.compile(r"\bImageNet[- ]*\s*(1k|21k|22k)\b", re.I)


def fgvc_mean_cells(bands):
    """Read the mean accuracy column of an FGVC comparison."""
    for band in bands:
        caption = line_text(band.caption_words) or band.title
        title_scope = re.search(r"\bFGVC\b", caption, re.I)
        header = [(top, row) for top, row in band.lines if top - band.lines[0][0] <= 55]
        center = None
        heading = ""
        for index, (top, row) in enumerate(header):
            text, spans = indexed_words(row)
            upper = header[index - 1][1] if index else ()
            scores = list(MEAN_ACCURACY.finditer(text))
            fine_grained = len(set(FGVC_COLUMNS.findall(line_text([*upper, *row])))) >= 3
            if not (title_scope or fine_grained):
                continue
            fgvc = next((w for w in [*upper, *row] if w["text"].casefold() == "fgvc"), None)
            if fgvc and scores:
                scores = [min(scores, key=lambda m: abs(word_center(fgvc) - word_center(words_at(spans, *m.span())[0])))]
            if len(scores) == 1:
                match = scores[0]
                words = words_at(spans, *match.span())
                center = (words[0]["x0"] + words[-1]["x1"]) / 2
                heading = "FGVC " + match[0] + (" (%)" if text[match.end():].lstrip().startswith("(%)") else "")
                break
            if fine_grained:
                stacked = [w for w in row if re.fullmatch(r"Acc\.?", w["text"], re.I) and
                           any(v["text"].casefold() == "mean" and abs(word_center(v) - word_center(w)) <= 10 for v in upper)]
                if len(stacked) == 1:
                    center = word_center(stacked[0])
                    heading = "FGVC Mean Acc" + (" (%)" if any(w["text"] == "(%)" and
                                                               abs(word_center(w) - center) <= 10 for w in row) else "")
                    break
        if center is None:
            continue
        setting = IMAGENET_PRETRAIN.search(caption)
        training = image_training(setting)
        for y, row in band.lines:
            if y <= top:
                continue
            text = line_text(row)
            block = IMAGENET_PRETRAIN.search(text)
            if block and re.search(r"\bpre[- ]?train\w*\b", text, re.I):
                training = image_training(block)
            owned = OWNED_MODEL.match(text)
            measures = [w for w in row if abs(word_center(w) - center) <= 11 and
                        (value := scalar(w["text"])) and value[2] in ("", "%") and 0 <= value[0] <= 100]
            if owned and len(measures) == 1:
                yield MetricCell(band, "mean accuracy", owned[1].casefold(), "fgvc", "", training, owned[0],
                                 heading, cell_from(measures, Cell, band.page), "", owned=True)


def image_training(match):
    return "imagenet" + (match[1].lower() if match[1].lower() != "1k" else "") if match else ""


AVERAGE_GAIN = re.compile(r"\b(?:avg\.?|average|mean)\s+rel(?:\.|ative)?\s+(?:gain|improv(?:ement)?\.?)\b", re.I)
DELTA_ROW = re.compile(r"^[Δδ∆]\s*rel\s*\(\s*%\s*\)", re.I)
SETTING = re.compile(r"^([A-Za-z][A-Za-z -]{0,24})\s+(?:setting|protocol|split)$", re.I)


@dataclass(frozen=True)
class AverageCell:
    band: TableBand
    method: str
    setting: str
    row: str
    cell: Cell
    basis: Cell
    unit: str


def aggregate_table_cells(bands):
    for band in bands:
        heading, previous, setting = None, None, ""
        first = band.lines[0][0]
        for index, (top, row) in enumerate(band.lines):
            text, spans = indexed_words(row)
            if (section := SETTING.fullmatch(text)) and len(row) <= 5:
                setting = section[1].casefold()
                continue
            if top - first <= 55:
                header = row.copy()
                if index + 1 < len(band.lines) and band.lines[index + 1][0] - top <= 17:
                    header.extend(band.lines[index + 1][1])
                ends = [w for w in header if w["x0"] >= band.bbox[0] + .60 * (band.bbox[2] - band.bbox[0])]
                for w in ends:
                    subwords = [item for item in ends if abs(word_center(w) - word_center(item)) <= 21]
                    joined, positions = indexed_words(subwords)
                    if cue := AVERAGE_GAIN.search(joined):
                        evidence = words_at(positions, *cue.span())
                        if any("%" in item["text"] for item in subwords):
                            heading = (sum(map(word_center, evidence)) / len(evidence), cell_from(evidence, Cell, band.page))
                            break
            if delta := DELTA_ROW.match(text):
                last = row[-1]
                numeric = [w for w in row if scalar(w["text"])]
                marker = words_at(spans, *delta.span())
                if (previous and len(numeric) >= 3 and numeric[-1] is last and scalar(last["text"])[2] == "%"
                        and sum(scalar(w["text"])[2] == "%" for w in numeric) == 1
                        and any(re.search(r"\bAvg\.?", line_text(h), re.I) for _, h in band.lines[:5])):
                    label = line_text(previous[:3]).split("(ours)")[0].strip()
                    if "(ours)" in line_text(previous[:3]) and DATA_LABEL.fullmatch(label):
                        yield AverageCell(band, label, "", text, cell_from([last], Cell, band.page),
                                          cell_from(marker, Cell, band.page), "%")
            elif heading and len(row) >= 4:
                eligible = [w for w in row if abs(word_center(w) - heading[0]) <= 14
                            and (v := scalar(w["text"])) and v[2] in ("", "%")]
                if len(eligible) == 1:
                    prefix = [w["text"] for w in row if word_center(w) < band.bbox[0] + (band.bbox[2] - band.bbox[0]) * .18]
                    first_word = prefix[0] if prefix else ""
                    if DATA_LABEL.fullmatch(first_word):
                        yield AverageCell(band, first_word, setting, " ".join(prefix),
                                          cell_from(eligible, Cell, band.page), heading[1], "%")
            previous = row
