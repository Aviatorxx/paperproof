"""Extract and rank possible links without using numerical equality as a signal."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import chain, combinations, product
import json
import re

from .alignment import cell_from
from .consistency import ABSOLUTE, APPROXIMATE, BASIS, normalize
from .discovery_layout import (
    CLASS_SCOPE, DELTA_ROW, IMAGENET_PRETRAIN, MEAN_ACCURACY, SEGMENTATION_DATASET, VISION_METRICS,
    aggregate_table_cells, fgvc_mean_cells, image_training, line_text, scale_name, split_name,
    split_table_counts, table_bands,
    vision_table_cells,
)
from .relative_links import indexed_words, relative_links, words_at
from .symbol_links import symbolic_links
from .tables import Cell, compact, key, page_captions, scalar


METRICS = (
    ("top-1 error rate", r"\btop[\s-]*1\s+error(?:\s+rate)?\b"),
    ("top-5 error rate", r"\btop[\s-]*5\s+error(?:\s+rate)?\b"),
    ("top-1 accuracy", r"\btop[\s-]*1(?:\s+(?:acc\.?|accuracy))?(?!\d)"),
    ("top-5 accuracy", r"\btop[\s-]*5(?:\s+(?:acc\.?|accuracy))?(?!\d)"),
    ("AUC gap", r"\b(?:AUC gap|gap in AUC)\b"),
    ("AUC", r"\b(?:AUROC|AUC|area under (?:the )?ROC curve)\b"),
    ("accuracy", r"\b(?:accurac(?:y|ies)|acc\.)"),
    ("F1", r"\bF[ -]?1(?:[ -](?:score|measure))?\b"),
    ("precision", r"\bprecision\b"),
    ("recall", r"\brecall\b"),
    ("exact match", r"\bexact[ -]match\b"),
    ("word error rate", r"\b(?:WER|word error rate)\b"),
    ("success rate", r"\bsuccess rate\b"),
    ("error rate", r"\berror rate\b"),
    ("latency", r"\b(?:latency|inference time|response time)\b"),
    ("throughput", r"\bthroughput\b"),
    ("BLEU", r"\bBLEU\b"),
    ("ROUGE-L", r"\bROUGE[ -]L\b"),
    ("parameters", r"\b(?:parameters|parameter count|params\.)\b"),
    ("speedup", r"\bspeed[ -]?up\b"),
)
METRIC_REGEX = re.compile("|".join(f"(?P<m{i}>{pattern})" for i, (_, pattern) in enumerate(METRICS)), re.I)
DATASETS = re.compile(
    r"\b(?:(?:ImageNet|Ima-\s*geNet)(?:[- ]?(?:21k|22k|1k)|[- ](?:A|C|R|V2|Sketch|Real)|\s+ILSVRC2012)?"
    r"|ILSVRC2012|CIFAR[- ]*(?:100|10)|"
    r"GSM8K|MMLU(?:-Pro)?|MATH-500|MBPP(?:-test|-train)?|HumanEval|TriviaQA|MS[ -]?COCO|"
    r"SVHN|MNIST|LibriSpeech|SQuAD(?:[- ]?v?2(?:\.0)?)?|WMT[0-9]{2}|GLUE|SuperGLUE|"
    r"Cityscapes|ADE20K|PASCAL[- ]Context|COCO[- ]Stuff(?:[- ](?:10K|164K))?|Penn Treebank|WikiText[- ]?(?:2|103))\b", re.I)
MODEL_TOKEN = re.compile(r"\b[A-Za-z][A-Za-z0-9]*(?:(?:[-_][A-Za-z0-9]+)|(?:-\s+[a-z][A-Za-z0-9]*))*\b")
MIXED_CASE = re.compile(r"[a-z][A-Z]")
FIGURE = re.compile(r"^(?:Figure|Fig\.)\s+[A-Z]?\d+(?:[.-]\d+)*(?:[.:]|\s+[–—])", re.I)
TABLE_CAPTION = re.compile(r"^Table\s+[A-Z]?\d+(?:[.-]\d+)*(?:[.:]|\s+[–—])", re.I)
ABSTRACT = re.compile(r"^Abstract(?:\b|[—–])", re.I)
ABSTRACT_TITLE = re.compile(r"^Abstract(?:\s+Abstract)?$", re.I)
INTRO = re.compile(r"^(?:[1I][.]?\s+)?Introduction\b|^(?:Keywords|Index Terms)\b", re.I)
NUMBERED_INTRO = re.compile(r"^[1I]\.?(?:\s+)Introduction\b", re.I)
REFERENCES = re.compile(r"^(?:(?:[0-9]+\.?|[IVX]+\.)\s+)?(?:References|Bibliography)\s*$", re.I)
APPENDIX = re.compile(r"^(?:Appendix\b|[A-Z](?:\.\d+)*\.?\s+[A-Z][a-z]+(?:\s+[A-Za-z][A-Za-z-]*){0,9}$)")
REF_NUMBER = re.compile(r"\b(?:fig(?:ure)?|tab(?:le)?|sec(?:tion)?|eq(?:uation)?|appendix|page)\.?\s*$", re.I)
COUNT_SUFFIX = re.compile(r"^\s*(?:samples?|examples?|trials?|cases?|seeds?|runs?|epochs?|models?)\b", re.I)
BUDGET_SUFFIX = re.compile(r"^\s*(?:of\s+(?:the\s+)?)?(?:data|train(?:ing)?\s+(?:set|data))\b", re.I)
COMPARATIVE = re.compile(r"\b(?:from|ranges? from|between)\s*$|\b(?:outperform\w*|increas\w*|reduc\w*|"
                         r"decreas\w*|improv\w*)\b[^,;.!?]{0,72}\bby\s*$", re.I)
UNRESOLVED_REFERENT = re.compile(r"\b(?:this|the)\s+(?:teacher|baseline|competitor)\b"
                                 r"[^.!?]{0,38}\b(?:achiev\w*|obtain\w*|reach\w*|scor\w*)\s*$", re.I)
CLAUSE_BREAK = re.compile(r"\b(?:despite|whereas|although|while|but|respectively)\b|[/;]", re.I)
DENOMINATOR = re.compile(r"\b(?:n\s*=\s*|out of\s+)([1-9][0-9,]*)\b", re.I)
TRAINING_FIELD = re.compile(r"\b(?:pre[ -]?train\w*|training data|train data)\b", re.I)
TRAINED_ON = re.compile(r"\b(?:pre[ -]?train\w*\s+(?:on|with|using)|train\w*\s+(?:on|with))\s+"
                        r"(?:(?:the|same|public|original|large|larger)\s+){0,4}$", re.I)
SCRATCH = re.compile(r"\b(?:from scratch|(?:no|without) pre[ -]?training)\b", re.I)
SCRATCH_OTHERS = re.compile(r"\b(?:others?|unmarked(?: models?)?)\b.{0,100}\bfrom scratch\b", re.I)
SCALE = re.compile(r"(?<!\w)(21k|22k|1k)(?=\b|/)", re.I)
COUNT_METRIC = "sample count"
COUNT_HEADING = re.compile(r"^(?:#\s*(?:test|train|validation|dev)|#?\s*(?:n|samples?|examples?)|"
                           r"(?:sample|dataset|test|training|train|validation|eval)\s+(?:set\s+)?"
                           r"(?:n|size|count|samples?|examples?|images))$", re.I)
SENTENCE_END = re.compile(r"[.!?](?:[)\]]*)\s+(?=[A-Z])")
METRIC_WORDS = re.compile(r"\b[a-z]{4,}(?:-[a-z]{3,})?\b")
COMMON = frozenset("""
    about absolute accuracy achieved achieves achieved after algorithm analysis averaged average baseline
    best between both compared comparison competitive current dataset demonstrate efficient evaluated
    evaluation experiment experimental figure following improvement improved improves including input
    learning mean method models network only other overall paper performance reported relative result
    results same score scores shown shows significantly table test tested testing than their them then
    these this those training transfer using value values with within work works imagenet
""".split())
ROLE_ORDER = {"abstract": 0, "body": 1, "figure_caption": 2, "table_caption": 3, "table": 4}


@dataclass(frozen=True)
class Mention:
    role: str
    metric: str
    metric_cue: str
    context: str
    cell: dict
    target: dict
    model: str = ""
    dataset: str = ""
    basis: dict | None = None
    denominator: dict | None = None
    scope_notes: tuple[str, ...] = ()
    pretraining: str = ""
    table_id: str = ""
    split: str = ""
    display_unit: str = ""
    evaluation_scale: str = ""
    configuration: str = ""
    class_count: int | None = None
    inference_steps: int | None = None
    backbone: str = ""

    def for_review(self):
        return {"role": self.role, "context": self.context, "value": self.cell,
                "model": self.model, "dataset": self.dataset, "metric_cue": self.metric_cue,
                "pretraining": self.pretraining, "evaluation_scale": self.evaluation_scale,
                "configuration": self.configuration, "split": self.split, "class_count": self.class_count,
                "inference_steps": self.inference_steps, "backbone": self.backbone}

    def for_check(self):
        spec = {"role": self.role, "target": self.target}
        if self.basis:
            spec["basis"] = self.basis
        if self.denominator:
            spec["denominator"] = self.denominator
        if self.display_unit:
            spec["display_unit"] = self.display_unit
        return spec


def metric_hits(text):
    for hit in METRIC_REGEX.finditer(text):
        label = METRICS[int(hit.lastgroup[1:])][0]
        yield label, hit.start(), hit.end(), hit[0]
    # A numerical gap between the two transfer conditions can put AUC on the
    # other side of the number, or state the unit earlier in the paragraph.
    if re.search(r"\bAUC\b", text, re.I) and re.search(r"within[ -]family", text, re.I):
        for hit in re.finditer(r"\bgap\b", text, re.I):
            if not re.search(r"\bAUC\s+$", text[max(0, hit.start() - 8):hit.start()], re.I):
                yield "AUC gap", hit.start(), hit.end(), hit[0]


def dataset_names(text):
    return [(data_id(match[0]), match.start(), match.end()) for match in DATASETS.finditer(text)]


def prose_scope(text, start, end, left, right, datasets):
    local = [d for d in datasets if left <= d[1] < right]
    training = [d for d in local if d[2] <= start and TRAINED_ON.search(text[left:d[1]])]
    pretraining = training[-1][0] if training else ""
    if SCRATCH.search(text[max(left, start - 100):start]):
        pretraining = "scratch"
    evaluation = [d for d in local if d not in training]
    if not evaluation and not training:
        evaluation = [d for d in datasets if 0 <= start - d[2] <= 100
                      and not TRAINED_ON.search(text[max(0, d[1] - 95):d[1]])]
    dataset = nearest(evaluation, start, end, before=100)
    return dataset, pretraining, len({d[0] for d in evaluation}) > 1


def table_training(row, title, training_cell=""):
    if training_cell:
        if training_cell.strip().casefold() in {"none", "-", "–", "—", "scratch"}:
            return "scratch"
        named = dataset_names(training_cell)
        if named:
            return named[0][0]
    if not re.search(r"\bImageNet\b", title, re.I):
        return ""
    scale = SCALE.search(training_cell or row)
    if scale:
        return data_id("ImageNet" + scale[1])
    return "scratch" if SCRATCH_OTHERS.search(title) and TRAINING_FIELD.search(title) else ""


def data_id(name):
    folded = re.sub(r"[-\s]", "", name.casefold())
    return "imagenet" if folded in {"ilsvrc2012", "imagenetilsvrc2012", "imagenet1k"} else folded


def model_names(text):
    dataset_spans = [(a, b) for _, a, b in dataset_names(text)]
    for match in MODEL_TOKEN.finditer(text):
        model = re.sub(r"-\s+", "", match[0])
        if ((not any(char.isdigit() for char in model) and not MIXED_CASE.search(model))
                or any(a <= match.start() < b for a, b in dataset_spans)):
            continue
        if (list(metric_hits(model)) or re.fullmatch(r"[A-Z]?\d+[A-Z]?", model, re.I)
                or model.casefold() in {"convnet", "convnets", "auc", "f1", "top1", "top5"}):
            continue
        if re.fullmatch(r"(?:fig(?:ure)?|table|sec(?:tion)?|eq(?:uation)?)[_-]?\d+", model, re.I):
            continue
        yield model.casefold(), match.start(), match.end()


def nearest(cues, start, end, before=175, after=65):
    earlier = [(value, finish) for value, _, finish in cues if 0 <= start - finish <= before]
    if earlier:
        return max(earlier, key=lambda item: item[1])[0]
    return next((value for value, begin, _ in cues if 0 <= begin - end <= after), "")


def page_groups(lines, middle, width, asymmetric=False):
    def split(words):
        left = [w for w in words if w["x1"] <= middle]
        right = [w for w in words if w["x0"] >= middle]
        return left, right

    def across(words):
        left, right = split(words)
        return (left and right and len(left) + len(right) == len(words)
                and right[0]["x0"] - left[-1]["x1"] >= 8
                and left[-1]["x1"] - left[0]["x0"] >= width * .14
                and right[-1]["x1"] - right[0]["x0"] >= width * .14)

    if sum(bool(across(words)) for words in lines) < 6:
        if not asymmetric:
            return [lines]
        lanes = [[], []]
        for words in lines:
            for values, row in zip(lanes, split(words), strict=True):
                if (len(row) >= 6 and row[-1]["x1"] - row[0]["x0"] >= width * .23
                        and (len(row) == len(words) or across(words))):
                    values.append(row[0]["top"])
        if not all(len(lane) >= 6 for lane in lanes) or min(map(max, lanes)) - max(map(min, lanes)) < 90:
            return [lines]
    columns = [[], [], []]
    for words in lines:
        left, right = split(words)
        if len(left) + len(right) == len(words) and (not left or not right or right[0]["x0"] - left[-1]["x1"] >= 8):
            if left:
                columns[0].append(left)
            if right:
                columns[1].append(right)
        else:
            columns[2].append(words)
    return columns


def recognized_table_boxes(tables):
    boxes = defaultdict(list)
    for table in tables.values():
        cells = [column[2] for column in table.columns.values()]
        cells.extend(cell for _, row in table.rows.values() for cell in row.values())
        grouped = defaultdict(list)
        for cell in cells:
            grouped[cell.page].append(cell.bbox)
        for page, group in grouped.items():
            boxes[page].append((min(b[0] for b in group), min(b[1] for b in group),
                                max(b[2] for b in group), max(b[3] for b in group)))
    return boxes


def outside_tables(word, boxes):
    x, y = ((word["x0"] + word["x1"]) / 2, (word["top"] + word["bottom"]) / 2)
    return not any(x0 <= x <= x1 and top <= y <= bottom for x0, top, x1, bottom in boxes)


def prose_blocks(pages, tables, recovered_boxes, structured=False):
    table_boxes = recognized_table_boxes(tables)
    references = False
    restart = None
    for number, page in enumerate(pages.pdf.pages, start=1):
        lines = [words for _, words in pages.lines(number)]
        groups = page_groups(lines, (page.bbox[0] + page.bbox[2]) / 2, page.width, asymmetric=structured)
        for group in groups:
            section, role, buffer, previous = "body", "body", [], None
            for line in group:
                words = [word for word in line if outside_tables(word, table_boxes[number] + recovered_boxes[number])]
                if not words:
                    continue
                text = normalize(" ".join(word["text"] for word in words))
                if references:
                    if not APPENDIX.match(text) or restart == number:
                        continue
                    references = False
                if REFERENCES.fullmatch(text):
                    if buffer and role != "table_caption":
                        yield number, role, buffer
                    references = True
                    restart = number
                    break
                top = min(word["top"] for word in words)
                height = max(word["bottom"] - word["top"] for word in words)
                next_role = role
                if number <= 2 and ABSTRACT.match(text):
                    section = next_role = "abstract"
                elif INTRO.match(text):
                    section = next_role = "body"
                elif FIGURE.match(text):
                    next_role = "figure_caption"
                elif TABLE_CAPTION.match(text):
                    next_role = "table_caption"
                gap = previous is not None and top - previous > max(14, 1.6 * height)
                if gap and not (FIGURE.match(text) or TABLE_CAPTION.match(text)):
                    next_role = section
                if buffer and (gap or next_role != role):
                    if role != "table_caption":
                        yield number, role, buffer
                    buffer = []
                buffer.extend(words)
                previous, role = top, next_role
            else:
                if buffer and role != "table_caption":
                    yield number, role, buffer
            if references and not structured:
                return


COUNT_WORD = r"(?:exam(?:-\s*)?ples?|instances?|samples?|problems?|items?|questions?|images?|lines?)"
AFTER_COUNT = re.compile(
    rf"^\s*(?:{COUNT_WORD}\s+)?(?:in\s+(?:the\s+)?|for\s+)?(?P<split>train(?:ing)?|test(?:ing)?|validation|dev)"
    rf"(?=\s*(?:[.,;)]|$)|\s+(?:set|split|subset|{COUNT_WORD}|data))", re.I)
BEFORE_COUNT = re.compile(
    r"\b(?P<split>train(?:ing)?|test(?:ing)?|validation|dev)\s+(?:data(?:set)?|set|split|portion)\b"
    r"[^.;!?\d]{0,55}(?:contains?|com\s*-?\s*prises?|has|includes?|consists? of|of|:)\s*$", re.I)
SUBSET_COUNT = re.compile(r"\b(?:subsampl\w*|randomly (?:sample|select)|filtered|held[- ]out subset)\b", re.I)
BUILT_SPLIT = re.compile(
    rf"^\s*(?:(?:training\s+)?{COUNT_WORD}\s+|out of\s+(?:the\s+)?[0-9,]+\s+{COUNT_WORD}[^.!?;]{{0,75}}?)?"
    r"\s*(?:to\s+(?:construct|create|build|form|make)\s+|as\s+)(?:(?:the|our|a|new)\s+){0,3}"
    r"(?P<split>train(?:ing)?|test(?:ing)?|validation|dev)\s+(?:dataset|data|set|split)\b", re.I)
REASSIGNED_SPLIT = re.compile(r"\bas\s+(?:(?:the|our|a|new)\s+){0,3}"
                              r"(?P<split>train(?:ing)?|test(?:ing)?|validation|dev)\s+(?:dataset|set|split)\s*$", re.I)


def count_links(blocks, bands):
    rows = defaultdict(list)
    aliases = {}
    for band, counts in split_table_counts(bands):
        for name, split, cell in counts:
            value = total_cell(cell)
            if not value:
                continue
            dataset = data_id(name)
            token = re.escape(name)
            # An uppercase identifier such as MATH can also be an ordinary
            # word in the description of a different dataset.
            aliases[token if name.isalpha() and name.isupper() else f"(?i:{token})"] = dataset
            context = f"Table {band.number} · {name} / {split} · {band.title[:160]}"
            rows[dataset, split].append(Mention("table", COUNT_METRIC, split, context, value, region(value),
                                                dataset=dataset, table_id=band.number, split=split))
    if not aliases:
        return
    label = re.compile(r"(?<![\w-])(?:" + "|".join(sorted(aliases, key=len, reverse=True))
                       + r")(?![\w-])")
    captions = ((band.page, "table_caption", band.caption_words, band.number) for band in bands if band.caption_words)
    for page, role, words, table_id in chain(((p, r, w, "") for p, r, w in blocks), captions):
        text, spans = indexed_words(words)
        mentions = list(label.finditer(text))
        if not mentions:
            continue
        for a, b, word in spans:
            printed = total_cell(cell_from([word], Cell, page))
            if not printed:
                continue
            source = next((m for m in reversed(mentions) if 0 <= a - m.end() <= 340), None)
            if source is None:
                continue
            before = text[max(source.start(), a - 95):a]
            after = text[b:b + 165]
            derived = BUILT_SPLIT.match(after)
            if word["text"].startswith("("):
                derived = derived or REASSIGNED_SPLIT.search(before)
            split = derived or AFTER_COUNT.match(after) or BEFORE_COUNT.search(before)
            if (not split or APPROXIMATE.search(before) or re.search(r"\bcluster\s*#?\s*$", before, re.I) or
                    (not derived and SUBSET_COUNT.search(before.rsplit(".", 1)[-1])) or
                    re.search(r"\bout of\s+(?:the\s+)?$", before, re.I)):
                continue
            kind = split_name(split["split"])
            dataset = data_id(source[0])
            options = rows[dataset, kind]
            if not options:
                continue
            supporting = text[max(source.start(), a - 105):b + max(55, derived.end() if derived and derived.re is BUILT_SPLIT else 0)]
            left = Mention(role, COUNT_METRIC, kind, supporting, printed, region(printed),
                           dataset=dataset, split=kind, table_id=table_id,
                           scope_notes=("constructed_split",) if derived else ())
            for right in options:
                if not table_id or (right.table_id == table_id and right.cell["page"] == page):
                    yield left, right


def numeric_spans(tokens):
    taken = False
    for index, (token, start, end, word) in enumerate(tokens):
        if taken:
            taken = False
            continue
        cleaned = token.strip(" ,;:()[]").rstrip(".")
        if token.startswith("[") and token.rstrip(",.;").endswith("]"):
            continue
        parsed = scalar(cleaned)
        if parsed is None:
            continue
        words = [word]
        if not parsed[2] and index + 1 < len(tokens):
            suffix, _, suffix_end, next_word = tokens[index + 1]
            combined = scalar(f"{cleaned} {suffix.strip(' ,;:()[]').rstrip('.')}")
            if combined and combined[2] and next_word["x0"] - word["x1"] <= 7 and abs(next_word["top"] - word["top"]) < 3:
                parsed, end = combined, suffix_end
                words.append(next_word)
                taken = True
        yield start, end, words, parsed


def pick_metric(text, start, end, hits, numbers):
    ranked = []
    for metric, a, b, cue in hits:
        if a >= end:
            gap, direction, sep = a - end, 1, text[end:a]
            crossed = any(end <= x < a for x, _, _, _ in numbers)
        elif b <= start:
            gap, direction, sep = start - b, 0, text[b:start]
            crossed = any(b <= x < start for x, _, _, _ in numbers)
        else:
            continue
        if gap <= 32 and not crossed and not SENTENCE_END.search(sep) and not CLAUSE_BREAK.search(sep):
            ranked.append((gap, 0 if metric in {"AUC gap", "top-1 accuracy", "top-5 accuracy"} else 1,
                           direction, metric, cue))
    if not ranked:
        return None
    best = min(ranked)
    if any(other[:3] == best[:3] and other[3] != best[3] for other in ranked):
        return None
    return best[-2:]


def cell_evidence(words, page, parsed):
    value = asdict(cell_from(words, Cell, page))
    magnitude, negative, unit = parsed
    value.update(value=str(magnitude.copy_negate() if negative else magnitude), unit=unit)
    return value


def region(value):
    return {"page": value["page"], "bbox": list(value["bbox"])}


def sentence_bounds(text, start, end):
    boundaries = [m.start() + 1 for m in SENTENCE_END.finditer(text)]
    return max((b for b in boundaries if b < start), default=0), min((b for b in boundaries if b > end), default=len(text))


def supporting_locators(text, start, end, tokens, page, parsed_unit):
    left, right = sentence_bounds(text, start, end)
    sentence = text[left:right]
    denominator = None
    counts = list(DENOMINATOR.finditer(sentence))
    if len(counts) == 1:
        a, b = counts[0].span(1)
        words = [w for _, x0, x1, w in tokens if x0 < b + left and x1 > a + left]
        if words:
            denominator = region(asdict(cell_from(words, Cell, page)))
    cues = [match for expression in BASIS.values() for match in expression.finditer(sentence)]
    if parsed_unit in {"%", "pp"}:
        cues.extend(ABSOLUTE.finditer(sentence))
    basis = None
    if len(cues) == 1:
        match = cues[0]
        a, b = match.span()
        words = [w for _, x0, x1, w in tokens if x0 < b + left and x1 > a + left]
        if words:
            basis = {"page": page, "quote": match[0], "within": list(cell_from(words, Cell, page).bbox)}
    return basis, denominator


def prose_mentions(blocks):
    for page, role, words in blocks:
        normalized = [normalize(w["text"]) for w in words]
        text = " ".join(normalized)
        hits = list(metric_hits(text))
        if not hits:
            continue
        tokens, offset = [], 0
        for token, word in zip(normalized, words, strict=True):
            tokens.append((token, offset, offset + len(token), word))
            offset += len(token) + 1
        numbers = list(numeric_spans(tokens))
        models, datasets = list(model_names(text)), dataset_names(text)
        for start, end, value_words, parsed in numbers:
            if REF_NUMBER.search(text[max(0, start - 22):start]) or COUNT_SUFFIX.match(text[end:]):
                continue
            metric = pick_metric(text, start, end, hits, numbers)
            if metric is None:
                continue
            label, cue = metric
            left, right = sentence_bounds(text, start, end)
            before = text[max(left, start - 95):start]
            if COMPARATIVE.search(before) or UNRESOLVED_REFERENT.search(before):
                continue
            magnitude, _, unit = parsed
            if unit == "%" and BUDGET_SUFFIX.match(text[end:]):
                continue
            if label.startswith("AUC") and (not unit and not 0 <= magnitude <= 1 or unit == "%" and magnitude < 20):
                continue
            if label in {"accuracy", "top-1 accuracy", "top-5 accuracy", "F1"} and not unit and magnitude == magnitude.to_integral_value():
                if not re.search(r"\b(?:at|is|was|of|reaches|achieves|scored)\s*$", before, re.I):
                    continue
            # Keep the explicitly named entity when possible. An omitted
            # entity can be proposed with lexical evidence, never by value.
            model = nearest([cue for cue in models if left <= cue[1] < right], start, end)
            if not model:
                model = nearest(models, start, end, before=120, after=0)
            dataset, pretraining, mixed = prose_scope(text, start, end, left, right, datasets)
            notes = []
            if mixed:
                notes.append("dataset_scope")
            if APPROXIMATE.search(before):
                notes.append("qualified_value")
            basis, denominator = supporting_locators(text, start, end, tokens, page, parsed[2])
            cell = cell_evidence(value_words, page, parsed)
            context = text[max(0, start - 175):min(len(text), end + 135)].strip()
            yield Mention(role, label, cue, context, cell, region(cell), model, dataset, basis, denominator, tuple(notes),
                          pretraining=pretraining)


def table_mentions(tables):
    for table in tables.values():
        training_column = next((col for col, (heading, _, _) in table.columns.items()
                                if TRAINING_FIELD.search(heading)), None)
        for col_id, (column, heading_unit, _) in table.columns.items():
            metrics = list(metric_hits(column))
            if len(metrics) != 1:
                continue
            metric = metrics[0][0]
            for row, cells in table.rows.values():
                cell = cells[col_id]
                parsed = scalar(cell.text.strip(" ,;:()[]"))
                if not parsed:
                    continue
                magnitude, negative, inline = parsed
                identity = next((name for name, _, _ in model_names(row)), "")
                datasets = dataset_names(row) or dataset_names(column) or dataset_names(table.title)
                dataset = next((name for name, _, _ in datasets), "")
                printed = {**asdict(cell), "unit": inline or heading_unit,
                           "value": str(magnitude.copy_negate() if negative else magnitude)}
                target = {"table": table.number, "row": row, "column": column}
                label = f"Table {table.number} · {row} / {column} · {compact(table.title)[:200]}"
                notes = ("dataset_scope",) if len({d[0] for d in datasets}) > 1 else ()
                training = cells[training_column].text if training_column else ""
                yield Mention("table", metric, column, label, printed, target, identity, dataset, scope_notes=notes,
                              pretraining=table_training(row, table.title, training), table_id=table.number)


def count_split(heading, dataset):
    for name, aliases in (("train", ("train", "training")), ("test", ("test",)), ("validation", ("validation", "dev"))):
        if any(token in key(heading).lstrip("# ").split() for token in aliases):
            return name
        if any(dataset.casefold().endswith("-" + token) for token in aliases):
            return name
    return ""


def total_cell(cell):
    parsed = scalar(cell.text.strip(" (),;"))
    if not parsed:
        return None
    value, negative, unit = parsed
    if negative or unit or value <= 0 or value != value.to_integral_value():
        return None
    return {**asdict(cell), "value": str(value), "unit": ""}


def count_mention(number, title, row, heading, cell):
    datasets = dataset_names(row)
    value = total_cell(cell)
    if not value or len({name for name, _, _ in datasets}) != 1:
        return None
    dataset, start, end = datasets[0]
    model = next((name for name, _, _ in model_names(row)), "")
    label = f"Table {number} · {row} / {heading} · {compact(title)[:160]}"
    return Mention("table", COUNT_METRIC, heading, label, value, region(value), model, dataset,
                   table_id=number, split=count_split(heading, row[start:end]))


def count_headers(lines, caption):
    x0, top = caption["x0"] - 3, caption["top"]
    for i, (_, words) in enumerate(lines):
        words = [w for w in words if w["x0"] >= x0]
        if not words:
            continue
        y = words[0]["top"]
        if not top - 250 <= y <= top + 110:
            continue
        start = next((w for w in words if key(w["text"]) == "dataset"), None)
        if start is None or abs(start["x0"] - caption["x0"]) > 22:
            continue
        heads = [(w, normalize(w["text"])) for w in words if w["x0"] > start["x1"] and COUNT_HEADING.fullmatch(w["text"])]
        if heads:
            yield i, y, start["x0"] - 4, heads


def count_table_mentions(pages, tables):
    for table in tables.values():
        for col, (heading, unit, _) in table.columns.items():
            if unit or not COUNT_HEADING.fullmatch(heading):
                continue
            for row, cells in table.rows.values():
                mention = count_mention(table.number, table.title, row, heading, cells[col])
                if mention:
                    yield mention
    for page_number, page in enumerate(pages.pdf.pages, start=1):
        lines = pages.lines(page_number)
        for caption, match in page_captions(page, lines):
            number = match[1].upper()
            if number in tables:
                continue
            title = match[2] or match[3]
            if not re.search(r"\b(?:datasets?|sample sizes?|examples)\b", title, re.I):
                continue
            for i, y, x0, heads in sorted(count_headers(lines, caption), key=lambda item: abs(item[1] - caption["top"])):
                recovered, previous = [], y
                before_caption = y < caption["top"]
                for _, row in lines[i + 1:]:
                    words = [w for w in row if w["x0"] >= x0]
                    if not words:
                        continue
                    top = words[0]["top"]
                    if (before_caption and top >= caption["top"]) or top - previous > 22:
                        break
                    first_col = heads[0][0]["x0"]
                    label = compact(" ".join(w["text"] for w in words if w["x1"] < first_col - 10))
                    counts = []
                    for head, heading in heads:
                        center = (head["x0"] + head["x1"]) / 2
                        matches = [w for w in words if abs((w["x0"] + w["x1"]) / 2 - center) <= 20
                                   and total_cell(cell_from([w], Cell, page_number))]
                        if len(matches) == 1:
                            mention = count_mention(number, title, label, heading, cell_from(matches, Cell, page_number))
                            if mention:
                                counts.append(mention)
                    if not counts and not before_caption:
                        break
                    recovered.extend(counts)
                    previous = top
                if len({item.dataset for item in recovered}) >= 2:
                    yield from recovered
                    break


def recovery_header(lines, top, bottom):
    for index, (_, words) in enumerate(lines):
        y = min(word["top"] for word in words)
        if not top <= y < bottom:
            continue
        text = normalize(" ".join(word["text"] for word in words))
        marker = re.search(r"\b(?:Model|Method|System)\b", text, re.I)
        if not marker:
            continue
        found = []
        for metric, start, end, cue in metric_hits(text):
            if start <= marker.end():
                continue
            off, selected = 0, []
            for word in words:
                stop = off + len(normalize(word["text"]))
                if off < end and stop > start:
                    selected.append(word)
                off = stop + 1
            if selected:
                found.append((metric, cue, (selected[0]["x0"] + selected[-1]["x1"]) / 2))
        if found:
            return index, y, found
    return None


def recovered_tables(pages, tables):
    """Recover named rows below metric headings in otherwise unread tables."""
    mentions, boxes = [], defaultdict(list)
    for number, page in enumerate(pages.pdf.pages, start=1):
        lines = pages.lines(number)
        for caption, match in page_captions(page, lines):
            if match[1].upper() in tables:
                continue
            title = (match[2] or match[3]).strip()
            header = recovery_header(lines, caption["bottom"], caption["bottom"] + 115)
            if not header:
                continue
            start, last, columns = header
            legend = normalize(" ".join(w["text"] for _, row in lines[:start]
                                        for w in row if caption["top"] <= w["top"] < last))
            first = min(center for _, _, center in columns)
            group = []
            for _, words in lines[start + 1:]:
                top = min(word["top"] for word in words)
                if top - last > 24:
                    break
                label = normalize(" ".join(word["text"] for word in words if word["x1"] < first - 18))
                model = next((value for value, _, _ in model_names(label)), "")
                if not model:
                    continue
                row_data = dataset_names(label) or dataset_names(title)
                dataset = row_data[0][0] if row_data else ""
                pretraining = table_training(label, legend)
                selected = set()
                for word in words:
                    value = scalar(normalize(word["text"]).strip(" ,;:()[]"))
                    if not value or not value[2]:
                        continue
                    center = (word["x0"] + word["x1"]) / 2
                    metric, cue, header_center = min(columns, key=lambda col: abs(col[2] - center))
                    if abs(header_center - center) > 25 or metric in selected:
                        continue
                    selected.add(metric)
                    cell = cell_evidence([word], number, value)
                    context = f"Table {match[1]} · {label} / {cue} · {title[:140]}"
                    group.append(Mention("table", metric, cue, context, cell, region(cell), model, dataset,
                                         scope_notes=("recovered_table",), pretraining=pretraining, table_id=match[1]))
                if selected:
                    last = top
            if len({item.model for item in group}) >= 2:
                boxes[number].append((min(item.cell["bbox"][0] for item in group) - 4, header[1] - 2,
                                      max(item.cell["bbox"][2] for item in group) + 4, last + 12))
                mentions.extend(group)
    return mentions, boxes


def scope_terms(mention):
    return set(METRIC_WORDS.findall(key(mention.context))) - COMMON


def family(model):
    return re.split("[-_]", model, maxsplit=1)[0]


def compatible(left, right):
    if left.metric == COUNT_METRIC:
        if (not left.dataset or left.dataset != right.dataset
                or (left.role == "table" and left.table_id == right.table_id)
                or (left.split and right.split and left.split != right.split)
                or (left.model and right.model and left.model != right.model)):
            return None
        model_scope = bool(left.model) != bool(right.model)
        return (3 if model_scope else 10), {
            "metric": COUNT_METRIC, "shared_model": left.model if left.model == right.model else "",
            "model_family": "", "shared_dataset": left.dataset, "shared_pretraining": "",
            "shared_terms": [left.split] if left.split and left.split == right.split else [],
            "review_reasons": list(left.scope_notes) + (["count_scope", "count_model_scope"]
                                                        if model_scope else ["count_scope"]),
        }
    same_model = left.model and left.model == right.model
    same_dataset = left.dataset and left.dataset == right.dataset
    same_family = left.model and right.model and (
        left.model == family(right.model) or right.model == family(left.model))
    if left.model and right.model and not (same_model or same_family):
        return None
    if left.pretraining and right.pretraining and left.pretraining != right.pretraining:
        return None
    if (bool(left.pretraining) != bool(right.pretraining) and "table" not in (left.role, right.role)
            and not (same_model and family(left.model) != left.model and same_dataset)):
        return None
    if "table" in (left.role, right.role) and not (same_model or (same_family and same_dataset)):
        return None
    if bool(left.model) != bool(right.model) and not same_dataset:
        return None
    if left.metric == "AUC gap":
        def gap_scope(mention):
            text = key(mention.context)
            if "logprob baseline" in text:
                return "baseline"
            if "within-family" in text and "cross-family" in text:
                return "transfer"
            return ""

        scopes = gap_scope(left), gap_scope(right)
        if all(scopes) and scopes[0] != scopes[1]:
            return None
    reviews = list(left.scope_notes + right.scope_notes)
    if left.dataset and right.dataset and not same_dataset:
        return None
    terms = sorted(scope_terms(left) & scope_terms(right), key=lambda term: (-len(term), term))[:5]
    shared = len(terms)
    if "dataset_scope" in reviews and bool(left.dataset) != bool(right.dataset) and shared < 2:
        return None
    if same_family and not same_model and not same_dataset and shared < 4:
        return None
    if not (same_model or (same_family and (same_dataset or shared >= 2)) or (same_dataset and shared >= 3) or shared >= 4):
        return None
    if same_family and not same_model:
        reviews.append("model_family")
    if bool(left.pretraining) != bool(right.pretraining):
        reviews.append("pretraining_unspecified")
    if not same_model and not same_dataset:
        reviews.append("context_only")
    if bool(left.model) != bool(right.model):
        reviews.append("one_model_missing")
    if bool(left.dataset) != bool(right.dataset):
        reviews.append("one_dataset_missing")
    score = (6 if same_model else 3 if same_family else 0) + (4 if same_dataset else 0) + shared
    if score < 4:
        return None
    return score, {"metric": left.metric, "shared_model": left.model if same_model else "",
                   "model_family": family(left.model) if same_family and not same_model else "",
                   "shared_dataset": left.dataset if same_dataset else "", "shared_terms": terms,
                   "shared_pretraining": left.pretraining if left.pretraining == right.pretraining else "",
                   "review_reasons": list(dict.fromkeys(reviews))}


def location(mention):
    return (mention.cell["page"], *(round(n, 3) for n in mention.cell["bbox"]))


def scope_anchor(left, right, evidence):
    """Return the occurrence whose model or training scope needs selection."""
    if "table_scope" in evidence["review_reasons"]:
        return left, right
    if evidence["model_family"]:
        return (left, right) if left.model == family(left.model) else (right, left)
    if "pretraining_unspecified" in evidence["review_reasons"]:
        return (right, left) if left.pretraining else (left, right)
    return None


SCALE_IN_PROSE = re.compile(r"\b(single[- ]scale|multi[- ]scale)\s+"
                            r"(?:mIoU|mean IoU|testing|test|evaluation|inference)\b", re.I)
SCORE_VERB = re.compile(r"\b(?:achiev\w*|reach\w*|report\w*|yield\w*|obtain\w*|scor\w*)\s*$", re.I)
OWN_REPORT = re.compile(r"\bour\s+(?:\w+\s+){0,2}(?:method|model|version|network)\b", re.I)
TABLE_REF = re.compile(r"\bTable\s+([A-Z]?\d+(?:[.-]\d+)*)\b", re.I)
ORDERED_CLASSES = re.compile(r"\bm\s*IoU(?:\s+of)?\s+(\d+(?:\.\d+)?\s*%)\s+and\s+"
                             r"(\d+(?:\.\d+)?\s*%)\s*(?:,\s*)?respectively\b", re.I)
STEP_VALUE = r"(?:step\s+([1-9]\d*)|([1-9]\d*)\s+(?:(?:sampling|denoising|inference)\s+)?steps?)"
STEP_MARKER = re.compile(r"\(\s*" + STEP_VALUE + r"\s*\)", re.I)
AFTER_SCORE_STEP = re.compile(r"\s*(?:m\s*IoU\s*)?" + STEP_MARKER.pattern, re.I)
AFTER_SCORE_SCALE = re.compile(r"\s*(?:m\s*IoU\s*)?(?:\(\s*|(?:under|for|with|using)\s+)"
                               r"(single[- ]scale|multi[- ]scale)(?=\s|\))", re.I)
CLOSE_CLASS = re.compile(r"\s*\(\s*m\s*IoU\s*([1-9][0-9]{1,2})\s*\)", re.I)
GAIN_LEAD = re.compile(r"\b(?:by\s+|(?:margins?|gains?|improvements?|increases?|reductions?)\s+of\s+|"
                       r"(?:improv(?:es|ed)|gain(?:s|ed))\s+)(?=[+−-]?\d)", re.I)
GAIN_VALUE = re.compile(r"[+−-]?\d+(?:\.\d+)?(?:\s*(?:%|(?:percentage\s+)?points?\b|pp\b))?", re.I)
GAIN_SERIES_MORE = re.compile(r"\s*(?:\(\s*m\s*IoU\s*\d*\s*\)\s*)?(?:,\s*(?:and\s+)?|and\s+)", re.I)
GAIN_AFTER = re.compile(r"\s*(?:percentage\s+points?|points?|pp|%)?\s*"
                        r"(?:\([^)]{0,35}\)\s*)?(?:higher|lower|better|worse)\b", re.I)
PAREN_BASELINE_SCORE = re.compile(r"\b(?:compared? (?:to|with)|versus)\b[^;()]{1,90}\(\s*m\s*IoU\s*=\s*$", re.I)
RESOURCE_AFTER = re.compile(r"^\s*(?:(?:fewer|more|less|lower|higher)\s+)?"
                            r"(?:parameters?|params?\.?|GFLOPs?|FLOPs?|computation(?:s|al cost)?|memory)\b", re.I)
SCORE_POSITION = re.compile(r"\d+(?:\.\d+)?\s*%")
SCORE_SERIES = re.compile(r"\b(?:achiev\w*|yield\w*|report\w*|reach\w*)\s+(" + SCORE_POSITION.pattern +
                          r"(?:\s*(?:,\s*(?:and\s+)?|and\s+)" + SCORE_POSITION.pattern + r"){1,7})\s*m\s*IoU\b", re.I)
BACKBONE_SERIES = re.compile(r"\bon\s+([\w ,-]+?)\s+backbones?\s*,?\s+respectively\b", re.I)
PRIOR_SECTION_TAIL = re.compile(r"\b(?:in|with|of|and|for)\s*$", re.I)
NEXT_RESULT_SECTION = re.compile(r"\b[A-Z][\w-]{1,16}\.\s+We\s+(?:evaluate|compare|report)\b")
COCO_REFERENCE = re.compile(r"COCO\s+\[\d+\]\s+val2017\b", re.I)


def backbone_score_scopes(text, backbones):
    scopes = {}
    for series in SCORE_SERIES.finditer(text):
        _, end = sentence_bounds(text, *series.span())
        labels = BACKBONE_SERIES.search(text, series.end(), end)
        if not labels:
            continue
        names = [x.casefold() for x in re.findall(r"[\w-]+", labels[1]) if x.casefold() != "and"]
        scores = list(SCORE_POSITION.finditer(text, *series.span(1)))
        if len(names) != len(scores) or len(set(names)) != len(scores) or any(n not in backbones for n in names):
            continue
        scale = SCALE_IN_PROSE.search(text, series.end(), labels.start())
        scopes.update({m.start(): (name, scale_name(scale[1]) if scale else "")
                       for m, name in zip(scores, names, strict=True)})
    return scopes


def gain_positions(text):
    """Locate change magnitudes, including a list governed by a single change cue."""
    positions = set()
    for marker in GAIN_LEAD.finditer(text):
        pos = marker.end()
        while amount := GAIN_VALUE.match(text, pos):
            positions.add(amount.start())
            following = GAIN_SERIES_MORE.match(text, amount.end())
            if not following:
                break
            pos = following.end()
    return positions


def steps_for_score(text, left, start, end, right):
    # A score's immediate parenthesis overrides an earlier step in a comparison.
    suffix = AFTER_SCORE_STEP.match(text, end, right)
    if suffix:
        return int(suffix[1] or suffix[2])
    for marker in reversed(list(STEP_MARKER.finditer(text, max(left, start - 115), start))):
        if not re.search(r"\d+(?:\.\d+)?\s*(?:%|m\s*IoU\b)", text[marker.end():start], re.I):
            return int(marker[1] or marker[2])
    return None


def segmentation_class_scopes(text):
    ordered = {}
    for pair in ORDERED_CLASSES.finditer(text):
        context = text[max(0, pair.start() - 185):pair.start()]
        classes = list(CLASS_SCOPE.finditer(context))
        if len(classes) == 2 and re.search(r"\band\b", context[classes[0].end():classes[1].start()]):
            ordered.update({pair.start(i): int(label[1]) for i, label in enumerate(classes, 1)})
    return ordered


def segmentation_scope(text, start, end, left, right):
    local = text[left:right]
    previous = text[max(0, left - 320):left]
    suffix = re.match(r"\s*(?:m\s*IoU\s+)?(?:on|for)\s+(?:the\s+)?", text[end:right], re.I)
    mentions = [(data_id(m[0]), m.start(), m.end()) for m in SEGMENTATION_DATASET.finditer(local)]
    dataset = nearest(mentions, start - left, end - left, before=150)
    if suffix:
        target = end + suffix.end()
        directly_after = SEGMENTATION_DATASET.match(text, target)
        if directly_after:
            dataset = data_id(directly_after[0])
        elif re.match(r"COCO\s+\[\d+\]", text[target:right], re.I) and COCO_REFERENCE.search(previous + local):
            dataset = "cocoval2017"
    if not dataset:
        prior = {data_id(m[0]) for m in SEGMENTATION_DATASET.finditer(previous)}
        if len(prior) == 1:
            dataset = prior.pop()
    table = next((m[1].upper() for m in reversed(list(TABLE_REF.finditer(previous + local)))), "")
    classes = {int(m[1]) for m in CLASS_SCOPE.finditer(local)}
    if not classes:
        classes = {int(m[1]) for m in CLASS_SCOPE.finditer(previous[-170:])}
    return dataset, table, next(iter(classes)) if len(classes) == 1 else None


def narrow_vision_scope(options, fields):
    compatible = [item for item in options if all(not value or not getattr(item, field)
                                                  or getattr(item, field) == value for field, value in fields)]
    for field, value in fields:
        if value:
            exact = [item for item in compatible if getattr(item, field) == value]
            if exact:
                compatible = exact
    return compatible


def scoped_vision_links(pages, blocks, bands, covered):
    cells = [item for item in vision_table_cells(bands)
             if (item.band.page, item.band.number, item.metric) not in covered or item.evaluation_scale or item.class_count]
    cells.extend(fgvc_mean_cells(bands))
    if not cells:
        return
    families = {family(item.model) for item in cells}
    names = sorted({item.model for item in cells} | families, key=lambda name: (-len(name), name))
    identity = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, names)) + r")s?(?![\w-])", re.I)
    first_page = pages.lines(1)
    title = " ".join(line_text(words) for y, words in first_page if y < 135)
    abstract_at = next((y for y, words in first_page if ABSTRACT_TITLE.fullmatch(line_text(words))), None)
    intro_at = next((y for y, words in first_page if NUMBERED_INTRO.match(line_text(words))), None)
    paper_families = {family(m[0].casefold().removesuffix("s")) for m in identity.finditer(title)} & families
    paper_model = next(iter(paper_families)) if len(paper_families) == 1 else ""
    owned = {item.model for item in cells if item.owned}
    segmentation_owners = {item.model for item in cells if item.owned and item.metric == "mIoU" and item.configuration}
    benchmark_backbones = {item.backbone for item in cells if item.metric == "mIoU" and item.backbone}
    anchors = defaultdict(list)
    continued_section = None
    for page, role, words in blocks:
        text, spans = indexed_words(words)
        previous_dataset = ""
        next_section = NEXT_RESULT_SECTION.search(text)
        if re.match(r"^m\s*IoU\s+metrics?\b", text, re.I) and continued_section and continued_section[0] == page - 1:
            previous_dataset = continued_section[1]
        heading = SEGMENTATION_DATASET.match(text)
        if heading and text[heading.end():].startswith(".") and PRIOR_SECTION_TAIL.search(text):
            continued_section = (page, data_id(heading[0]))
        mean_hits = list(MEAN_ACCURACY.finditer(text))
        hits = [hit for hit in metric_hits(text) if not any(m.start() <= hit[1] < m.end() for m in mean_hits)]
        hits.extend(("mIoU", hit.start(), hit.end(), hit[0]) for hit in VISION_METRICS["mIoU"].finditer(text))
        hits.extend(("mean accuracy", hit.start(), hit.end(), hit[0]) for hit in mean_hits)
        tokens = [(normalize(word["text"]), start, end, word) for start, end, word in spans]
        numbers = list(numeric_spans(tokens))
        named = list(identity.finditer(text))
        counts = segmentation_class_scopes(text)
        backbone_scopes = backbone_score_scopes(text, benchmark_backbones)
        gains = gain_positions(text)
        for start, end, value_words, parsed in numbers:
            picked = pick_metric(text, start, end, hits, numbers)
            amount, negative, unit = parsed
            if negative or not 0 < amount <= 100 or unit not in ("%", "") or amount < 1:
                continue
            if line_text(value_words).lstrip("([ ").startswith("+") or not unit and amount == amount.to_integral_value():
                continue
            left, right = sentence_bounds(text, start, end)
            before = text[max(left, start - 115):start]
            after = text[end:end + 32]
            dataset, table_ref, classes = "", "", None
            if start in counts:
                picked = "mIoU", "mIoU · respectively"
            if start in backbone_scopes:
                picked = "mIoU", "mIoU · backbones in stated order"
            if not picked and unit == "%" and SCORE_VERB.search(before) and OWN_REPORT.search(before):
                dataset, table_ref, classes = segmentation_scope(text, start, end, left, right)
                if dataset and table_ref and any(item.metric == "mIoU" and item.dataset == dataset
                                                  and item.band.number == table_ref for item in cells):
                    picked = "mIoU", f"mIoU · Table {table_ref}"
            if not picked or picked[0] not in (*VISION_METRICS, "accuracy", "mean accuracy"):
                continue
            value_text = line_text(value_words)
            if (picked[0] in {"mIoU", "mean accuracy"} and (start in gains or RESOURCE_AFTER.match(after) or
                    (not value_text.endswith((",", ")", ";")) and GAIN_AFTER.match(text, end, right)))):
                continue
            if (COMPARATIVE.search(before) or UNRESOLVED_REFERENT.search(before)
                    or REF_NUMBER.search(before) or COUNT_SUFFIX.match(after)
                    or (value_text.startswith("(") and
                        re.search(r"\b(?:prev(?:ious)? best|surpass\w*)\b", before, re.I))
                    or (not value_text.endswith((",", ")", ";"))
                        and re.match(r"\s+(?:higher|lower|better|worse|faster|slower)\b", after, re.I))):
                continue
            if (not unit and page > 1 and not (picked[0] == "mIoU" and re.match(r"\s+mIoU\b", after, re.I)) and not re.search(
                    r"\b(?:obtain\w*|achiev\w*|reach\w*|attain\w*|scor\w*|result\w*|accuracy|mIoU)\b",
                    before, re.I)):
                continue
            candidates = [m for m in named if max(0, start - 260) <= m.start() < min(start, right)]
            if picked[0] == "mIoU":
                self_names = [m for m in candidates if m[0].casefold() in owned]
                close_owner = (self_names and self_names[-1].start() >= left and
                               re.search(r"\bachiev\w*\b", text[self_names[-1].end():start], re.I) and
                               not re.search(r"\b(?:compared|than|versus)\b", text[self_names[-1].end():start], re.I))
                if self_names and (close_owner or OWN_REPORT.search(before) or not any(m.start() >= left for m in candidates)):
                    candidates = self_names
            chosen = candidates[-1][0].casefold() if candidates else paper_model
            chosen = chosen if chosen in names else chosen.removesuffix("s")
            baseline = PAREN_BASELINE_SCORE.search(before) if picked[0] == "mIoU" else None
            if baseline and not any(m.start() >= max(left, start - 115) + baseline.start() for m in candidates):
                continue
            if picked[0] == "mIoU" and OWN_REPORT.search(before) and paper_model in owned and chosen not in owned:
                chosen = paper_model
            if picked[0] == "mIoU" and OWN_REPORT.search(before) and chosen not in owned and len(segmentation_owners) == 1:
                chosen = next(iter(segmentation_owners))
            if not chosen:
                continue
            context = text[max(0, start - 180):min(len(text), end + 105)]
            origin = max(left, start - 120)
            local = text[origin:min(right, end + 90)]
            datasets = dataset_names(local)
            metric, cue = picked
            if metric == "mIoU":
                dataset, table_ref, classes = segmentation_scope(text, start, end, left, right)
                if not dataset and previous_dataset and (not next_section or start < next_section.start()):
                    dataset = previous_dataset
                classes = counts.get(start, classes)
                if not dataset and table_ref:
                    subjects = {item.dataset for item in cells if item.metric == metric and item.band.number == table_ref
                                and (item.model == chosen or family(item.model) == chosen)}
                    if len(subjects) == 1:
                        dataset = subjects.pop()
                class_label = CLOSE_CLASS.match(text, end, right)
                if class_label:
                    classes = int(class_label[1])
                if not dataset and re.search(r"\bval(?:idation)?\s+(?:set|split)\b", local, re.I):
                    known = {item.dataset for item in cells if item.metric == metric and family(item.model) == family(chosen)}
                    if len(known) == 1:
                        dataset = next(iter(known))
            elif metric == "mean accuracy":
                if not re.search(r"\bFGVC\b", text[max(0, left - 175):right], re.I):
                    continue
                dataset = "fgvc"
            else:
                evaluation = [d for d in datasets if d[0] not in {"imagenet21k", "imagenet22k"}]
                dataset = nearest(evaluation, start - origin, end - origin, before=105)
                if metric == "accuracy":
                    if chosen in families or not re.search(r"\baccuracy of\s*$", before, re.I):
                        continue
                    metric = "top-1 accuracy"
                if not dataset:
                    previous = {d[0] for d in dataset_names(text[max(0, start - 245):start])
                                if d[0] not in {"imagenet21k", "imagenet22k"}}
                    if len(previous) == 1 and next(iter(previous)).startswith("imagenet"):
                        dataset = next(iter(previous))
            if not dataset and chosen in families and not (candidates and metric == "mIoU"):
                continue
            opposite = [item for item in cells if item.metric == metric and
                        (item.model == chosen or family(item.model) == chosen)
                        and (not dataset or dataset == item.dataset)]
            if not opposite:
                continue
            if metric == "mIoU" and table_ref:
                cited = [item for item in opposite if item.band.number == table_ref]
                if cited:
                    opposite = cited
            steps = steps_for_score(text, left, start, end, right) if metric == "mIoU" else None
            if steps and any(item.inference_steps for item in opposite):
                opposite = [item for item in opposite if item.inference_steps == steps]
            size = re.search(r"\b(?:resolution|image size|input size)(?:\s+of)?\s+([1-9][0-9]{2})(?![0-9][0-9])", before, re.I)
            trained = re.search(r"\bImageNet[- ]?(1k|21k|22k)\s+pre[- ]?training\b", before, re.I)
            training = data_id("ImageNet" + trained[1]) if trained else ""
            if metric == "mean accuracy":
                training = image_training(IMAGENET_PRETRAIN.search(text[max(0, left - 145):end]))
            modes = [m for m in SCALE_IN_PROSE.finditer(local) if 0 <= start - origin - m.end() <= 95]
            if not modes:
                modes = [m for m in SCALE_IN_PROSE.finditer(local) if 0 <= m.start() - (end - origin) < 28]
            direct_mode = AFTER_SCORE_SCALE.match(text, end, right) if metric == "mIoU" else None
            mode = scale_name(direct_mode[1]) if direct_mode else (
                scale_name(modes[-1][1]) if modes and metric == "mIoU" else "")
            configurations = {item.configuration for item in opposite if item.configuration and
                              re.search(r"(?<![\w-])" + re.escape(item.configuration) + r"(?![\w-])", before, re.I)}
            configuration = next(iter(configurations)) if len(configurations) == 1 else ""
            backbone = ""
            if metric == "mIoU":
                named_backbones = {m[0].casefold() for m in MODEL_TOKEN.finditer(text[max(0, start - 470):start])
                                   if "-" in m[0]}
                backbones = {item.backbone for item in opposite if item.backbone and
                             (item.backbone in named_backbones or (item.backbone.count("-") >= 2 and
                              item.backbone.removesuffix("-base") in named_backbones))}
                backbone = next(iter(backbones)) if len(backbones) == 1 else ""
                if start in backbone_scopes:
                    backbone, explicit_mode = backbone_scopes[start]
                    mode = explicit_mode or mode
                if not configuration and (OWN_REPORT.search(before) or
                        re.search(r"(?<![\w-])" + re.escape(chosen) + r"\s+\w+\s+(?:m\s*IoU\b|of\b)", before, re.I)):
                    unmodified = [item for item in opposite if item.configuration != "shrunk"]
                    if unmodified:
                        opposite = unmodified
            opposite = narrow_vision_scope(opposite, (("evaluation_scale", mode), ("configuration", configuration),
                                                     ("training", training), ("input_size", size[1] if size else ""),
                                                     ("class_count", classes), ("backbone", backbone)))
            if not opposite:
                continue
            value = cell_evidence(value_words, page, parsed)
            source_role = role
            if (page == 1 and abstract_at is not None and intro_at is not None
                    and abstract_at < value["bbox"][1] < intro_at and
                    (value["bbox"][2] < pages.pdf.pages[0].width / 2 or abs(words[0]["top"] - abstract_at) < 22)):
                source_role = "abstract"
            lhs = Mention(source_role, metric, cue, context, value, region(value), chosen, dataset, pretraining=training,
                          evaluation_scale=mode, configuration=configuration, class_count=classes, inference_steps=steps,
                          backbone=backbone)
            anchors[metric, family(chosen)].append((lhs, {item.cell for item in opposite}))
            repeated_mean = (metric == "mean accuracy" and training and all(c.training == training for c in opposite)
                             and len({(c.band.page, c.band.number) for c in opposite}) == len(opposite))
            for item in opposite:
                magnitude, _, unit = scalar(item.cell.text)
                display_unit = "%" if "%" in item.heading else ""
                printed = {**asdict(item.cell), "value": str(magnitude), "unit": unit}
                row = f"Table {item.band.number} · {item.row_label} / {item.heading} · {item.band.title[:125]}"
                rhs = Mention("table", metric, item.heading, row, printed, region(printed), item.model, item.dataset,
                              pretraining=item.training, table_id=item.band.number, display_unit=display_unit,
                              evaluation_scale=item.evaluation_scale, configuration=item.configuration,
                              class_count=item.class_count, inference_steps=item.inference_steps, backbone=item.backbone)
                reasons = ["hierarchical_header"]
                if bool(item.evaluation_scale) != bool(mode):
                    reasons.append("evaluation_scale_unspecified")
                if bool(item.class_count) != bool(classes):
                    reasons.append("class_count_unspecified")
                if bool(item.inference_steps) != bool(steps):
                    reasons.append("inference_steps_unspecified")
                if ((len(opposite) > 1 and not repeated_mean) or chosen != item.model or
                        (item.training and not training)):
                    reasons.append("table_scope")
                yield 14, lhs, rhs, {
                    "metric": metric, "shared_model": chosen if chosen == item.model else "",
                    "model_family": family(item.model) if chosen != item.model else "",
                    "shared_dataset": dataset, "shared_pretraining": training if training == item.training else "",
                    "shared_evaluation_scale": mode if mode == item.evaluation_scale else "",
                    "shared_class_count": classes if classes == item.class_count else None,
                    "shared_inference_steps": steps if steps == item.inference_steps else None,
                    "shared_backbone": backbone if backbone == item.backbone else "",
                    "shared_terms": [term for term in (item.heading, item.partition, item.input_size, backbone) if term],
                    "review_reasons": reasons,
                }
    for (metric, model), mentions in anchors.items():
        abstracts = [(a, rows) for a, rows in mentions if a.role == "abstract" and a.model == model]
        body = [(b, rows) for b, rows in mentions if b.role == "body" and b.model != model]
        for (left, lr), (right, rr) in product(abstracts, body):
            if (left.model not in {model, right.model} or not lr & rr
                    or not left.dataset or (right.dataset and right.dataset != left.dataset)):
                continue
            yield 12, left, right, {
                "metric": metric, "shared_model": left.model if left.model == right.model else "",
                "model_family": model if left.model != right.model else "", "shared_dataset": left.dataset,
                "shared_pretraining": "", "shared_terms": [], "review_reasons": ["table_scope"],
            }


def improvement_mention(role, item, cell, cue):
    magnitude, negative, unit = scalar(normalize(cell.text).strip(" ,;:()[]"))
    value = {**asdict(cell), "value": str(magnitude.copy_negate() if negative else magnitude), "unit": unit}
    basis = {"page": cue.page, "quote": normalize(cue.text), "within": list(cue.bbox)}
    metric = f"{item.metric} relative improvement"
    context = f"Table {item.table} · {item.baseline} / {item.metric} · {normalize(cue.text)}"
    return Mention(role, metric, item.metric, context, value, region(value), basis=basis)


AVERAGE_CUE = re.compile(r"\b(?:averag(?:e|ing|ed)|mean|on average)\b", re.I)
BASELINE_CUE = re.compile(r"\b(?:strongest|best)(?:\s+(?:evaluated|competing))?\s+baseline\b|"
                          r"\bbase model\b|\b(?:state-of-the-art|SOTA)(?:\s+[A-Za-z-]+){0,4}\s+methods\b", re.I)


def average_links(pages, blocks, bands):
    tables = defaultdict(list)
    for item in aggregate_table_cells(bands):
        tables[item.method.casefold()].append(item)
    if not tables:
        return
    named = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, sorted(tables, key=len, reverse=True)))
                       + r")(?![\w-])", re.I)
    metric = "average relative improvement"
    intro_at = next((y for y, words in pages.lines(1) if NUMBERED_INTRO.match(line_text(words))), None)
    settings_by_method = {name: {item.setting for item in values if item.setting} for name, values in tables.items()}
    for page, role, words in blocks:
        text, spans = indexed_words(words)
        names = list(named.finditer(text))
        if not names:
            continue
        tokens = [(normalize(word["text"]), a, b, word) for a, b, word in spans]
        for start, end, value_words, parsed in numeric_spans(tokens):
            if parsed[2] != "%":
                continue
            left, right = sentence_bounds(text, start, end)
            local = text[max(left, start - 240):min(right, end + 135)]
            a = max(left, start - 240)
            prox = text[max(left, start - 38):min(right, end + 55)]
            if not AVERAGE_CUE.search(prox) or APPROXIMATE.search(text[max(left, start - 22):start]):
                continue
            basis = next((m for m in BASIS["relative_change"].finditer(local)
                          if abs(a + m.start() - end) <= 62 or abs(a + m.end() - start) <= 62), None)
            sources = [m for m in names if a <= m.start() < start]
            if not basis or not sources:
                continue
            stated_after = re.match(r"\s+for\s+(" + named.pattern + r")", text[end:end + 40], re.I)
            method = (stated_after[1] if stated_after else sources[-1][0]).casefold()
            target = local[:max(0, start - a)]
            if re.search(r"\b(?:ranges?|from|between)\s*$", target, re.I) or re.match(
                    r"\s*(?:[-–—]|to\s+)[+-]?\d", text[end:end + 12], re.I):
                continue
            references = re.findall(r"\bTable\s+([A-Z]?\d+)\b", text[max(left, start - 165):start], re.I)
            choices = []
            settings = {setting for setting in settings_by_method[method] if
                        re.search(rf"\b{re.escape(setting)}\b", target, re.I)}
            baseline = BASELINE_CUE.search(local)
            for item in tables[method]:
                delta = DELTA_ROW.match(normalize(item.basis.text))
                if delta and (not baseline or not re.search(r"strongest|best", baseline[0], re.I)):
                    continue
                defined = BASELINE_CUE.search(item.band.title)
                if baseline and defined and ("base model" in baseline[0].casefold()) != (
                        "base model" in defined[0].casefold()):
                    continue
                if references and item.band.number not in {n.upper() for n in references}:
                    continue
                if settings and item.setting and item.setting not in settings:
                    continue
                choices.append((item, baseline))
            if not choices:
                continue
            cue = cell_from(words_at(spans, a + basis.start(), a + basis.end()), Cell, page)
            left_basis = {"page": cue.page, "quote": normalize(cue.text), "within": list(cue.bbox)}
            printed = cell_evidence(value_words, page, parsed)
            source_role = "abstract" if page == 1 and intro_at and printed["bbox"][1] < intro_at else role
            lhs = Mention(source_role, metric, cue.text, local, printed, region(printed), method, basis=left_basis)
            for item, baseline in choices:
                cell = item.cell
                magnitude, negative, _ = scalar(cell.text)
                value = {**asdict(cell), "value": str(magnitude.copy_negate() if negative else magnitude), "unit": item.unit}
                other_basis = {"page": item.basis.page, "quote": normalize(item.basis.text), "within": list(item.basis.bbox)}
                context = f"Table {item.band.number} · {item.row} · {item.band.title[:160]}"
                rhs = Mention("table", metric, item.basis.text, context, value, region(value), method,
                              basis=other_basis, table_id=item.band.number, display_unit=item.unit)
                reasons = ["average_scope"]
                if len(choices) > 1:
                    reasons.append("table_scope")
                yield 21, lhs, rhs, {
                    "metric": metric, "shared_model": method, "model_family": "", "shared_dataset": "",
                    "shared_pretraining": "", "shared_terms": [item.setting] if item.setting else [],
                    "comparison_scope": baseline[0] if baseline else "", "review_reasons": reasons,
                }


def symbolic_average_links(blocks, bands):
    metric = "average relative improvement"
    for role, body, definition, prose, (method, dataset, backbone, band, cell) in symbolic_links(blocks, bands):
        lhs_parsed = scalar(normalize(body.text).strip(" ,;:()[]"))
        if lhs_parsed is None:
            continue
        magnitude, negative, _ = lhs_parsed
        lhs_value = {**asdict(body), "value": str(magnitude.copy_negate() if negative else magnitude), "unit": "%"}
        magnitude, negative, _ = scalar(cell.text)
        rhs_value = {**asdict(cell), "value": str(magnitude.copy_negate() if negative else magnitude), "unit": "%"}
        basis = {"page": definition.page, "quote": normalize(definition.text), "within": list(definition.bbox)}
        left = Mention(role, metric, definition.text, prose, lhs_value, region(lhs_value), method, dataset, basis)
        context = f"Table {band.number} · {method} / {dataset} / {backbone} · {band.title[:125]}"
        right = Mention("table", metric, definition.text, context, rhs_value, region(rhs_value), method, dataset,
                        basis, table_id=band.number, display_unit="%")
        yield 24, left, right, {
            "metric": metric, "shared_model": method, "model_family": "", "shared_dataset": dataset,
            "shared_pretraining": "", "shared_terms": [backbone, definition.text], "review_reasons": ["average_scope"],
        }


def propose(pages, tables):
    buckets = defaultdict(lambda: defaultdict(list))
    counts = dict.fromkeys(ROLE_ORDER, 0)
    seen = set()
    recovered, regions = recovered_tables(pages, tables)
    blocks = list(prose_blocks(pages, tables, regions))
    bands = list(table_bands(pages))
    structured_regions = defaultdict(list, {n: boxes.copy() for n, boxes in regions.items()})
    for band in bands:
        structured_regions[band.page].append(band.bbox)
    structured = list(prose_blocks(pages, tables, structured_regions, structured=True))
    existing_tables = [*table_mentions(tables), *recovered]
    covered = {(item.cell["page"], item.table_id.upper(), item.metric) for item in existing_tables}
    for mention in chain(prose_mentions(blocks), existing_tables,
                         count_table_mentions(pages, tables)):
        identity = (mention.role, location(mention), mention.metric)
        if identity in seen:
            continue
        seen.add(identity)
        counts[mention.role] += 1
        buckets[mention.metric][mention.role].append(mention)
    ranked = []
    for roles in buckets.values():
        pairs = [product(roles[first], roles[second]) for first, second in combinations(sorted(roles, key=ROLE_ORDER.get), 2)]
        count_mentions = [m for m in roles.get("table", ()) if m.metric == COUNT_METRIC]
        pairs.append(combinations(sorted(count_mentions, key=location), 2))
        for candidates in pairs:
            for left, right in candidates:
                if location(left) == location(right):
                    continue
                evidence = compatible(left, right)
                if evidence:
                    score, details = evidence
                    ranked.append((score, left, right, details))
    def derived_counts():
        for left, right in count_links(structured, bands):
            score, evidence = compatible(left, right)
            yield score + 13, left, right, evidence

    existing = {(location(left), location(right), left.metric) for _, left, right, _ in ranked}
    for score, left, right, evidence in chain(derived_counts(), scoped_vision_links(pages, structured, bands, covered),
                                              average_links(pages, structured, bands),
                                              symbolic_average_links(structured, bands)):
        signature = (location(left), location(right), left.metric)
        if signature in existing:
            continue
        ranked.append((score, left, right, evidence))
        existing.add(signature)
        for mention in (left, right):
            identity = (mention.role, location(mention), mention.metric)
            if identity not in seen:
                counts[mention.role] += 1
                seen.add(identity)
    ordered_pairs = set()
    for role, item in relative_links(pages, blocks):
        left = improvement_mention(role, item, item.body, item.body_basis)
        right = improvement_mention("table", item, item.table_value, item.table_basis)
        pair = (location(left), location(right), left.metric)
        if pair in ordered_pairs:
            continue
        ordered_pairs.add(pair)
        for mention in (left, right):
            identity = (mention.role, location(mention), mention.metric)
            if identity not in seen:
                counts[mention.role] += 1
                seen.add(identity)
        ranked.append((22, left, right, {
            "metric": left.metric, "shared_model": "", "model_family": "",
            "shared_dataset": "", "shared_pretraining": "", "shared_terms": [],
            "review_reasons": [], "ordered_metrics": list(item.order), "comparison_scope": item.baseline,
        }))
    alternatives = defaultdict(int)
    for score, left, right, _ in ranked:
        alternatives[(location(left), left.metric, right.role, score)] += 1
        alternatives[(location(right), right.metric, left.role, score)] += 1
    for score, left, right, evidence in ranked:
        if (alternatives[(location(left), left.metric, right.role, score)] > 1
                or alternatives[(location(right), right.metric, left.role, score)] > 1):
            evidence["review_reasons"].append("competing_location")
    ranked.sort(key=lambda item: (-item[0], location(item[1]), location(item[2]), item[1].metric))
    return ranked, counts


def candidate_pair(left, right, evidence, digest):
    identity = json.dumps([digest, left.metric, location(left), location(right)], ensure_ascii=False)
    identifier = sha256(identity.encode("utf-8")).hexdigest()[:20]
    dimensions = ["value", "unit"]
    if left.denominator or right.denominator:
        dimensions.append("denominator")
    if left.basis or right.basis or "pp" in {left.cell["unit"], right.cell["unit"]}:
        dimensions.append("basis")
    rule = {"id": f"{left.metric} · {identifier}", "left": left.for_check(), "right": right.for_check(),
            "confirmed": True, "compare": dimensions}
    if left.metric == COUNT_METRIC:
        dimensions = rule["compare"] = ["denominator"]
        rule["left"]["denominator"] = left.target
        rule["right"]["denominator"] = right.target
    return identifier, rule, {"id": identifier, "evidence": evidence, "left": left.for_review(),
                              "right": right.for_review(), "compare": dimensions,
                              "status": "needs_review" if evidence["review_reasons"] else "candidate"}
