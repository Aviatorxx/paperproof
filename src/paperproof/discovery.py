"""Extract and rank possible links without using numerical equality as a signal."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import chain, combinations, product
import json
import re

from .alignment import cell_from
from .consistency import ABSOLUTE, APPROXIMATE, BASIS, normalize
from .tables import Cell, compact, key, page_captions, scalar


METRICS = (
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
    r"\b(?:ImageNet(?:[- ]?(?:21k|22k|1k)|\s+ILSVRC2012)?|ILSVRC2012|CIFAR[- ]?(?:10|100)|"
    r"GSM8K|MMLU(?:-Pro)?|MATH-500|MBPP(?:-test|-train)?|HumanEval|TriviaQA|MS[ -]?COCO|"
    r"SVHN|MNIST|LibriSpeech|SQuAD(?:[- ]?v?2(?:\.0)?)?|WMT[0-9]{2}|GLUE|SuperGLUE|"
    r"Cityscapes|ADE20K|Penn Treebank|WikiText[- ]?(?:2|103))\b", re.I)
MODEL_TOKEN = re.compile(r"\b[A-Za-z][A-Za-z0-9]*(?:(?:[-_][A-Za-z0-9]+)|(?:-\s+[a-z][A-Za-z0-9]*))*\b")
MIXED_CASE = re.compile(r"[a-z][A-Z]")
FIGURE = re.compile(r"^(?:Figure|Fig\.)\s+[A-Z]?\d+(?:[.-]\d+)*(?:[.:]|\s+[–—])", re.I)
TABLE_CAPTION = re.compile(r"^Table\s+[A-Z]?\d+(?:[.-]\d+)*(?:[.:]|\s+[–—])", re.I)
ABSTRACT = re.compile(r"^Abstract(?:\b|[—–])", re.I)
INTRO = re.compile(r"^(?:[1I][.]?\s+)?Introduction\b|^(?:Keywords|Index Terms)\b", re.I)
REFERENCES = re.compile(r"^(?:(?:[0-9]+\.?|[IVX]+\.)\s+)?(?:References|Bibliography)\s*$", re.I)
REF_NUMBER = re.compile(r"\b(?:fig(?:ure)?|tab(?:le)?|sec(?:tion)?|eq(?:uation)?|appendix|page)\.?\s*$", re.I)
COUNT_SUFFIX = re.compile(r"^\s*(?:samples?|examples?|trials?|cases?|seeds?|runs?|epochs?|models?)\b", re.I)
COMPARATIVE = re.compile(r"\b(?:from|ranges? from|between)\s*$|\b(?:outperform\w*|increas\w*|reduc\w*|"
                         r"decreas\w*|improv\w*)\b[^,;.!?]{0,72}\bby\s*$", re.I)
CLAUSE_BREAK = re.compile(r"\b(?:despite|whereas|although|while|but|respectively)\b|[/;]", re.I)
DENOMINATOR = re.compile(r"\b(?:n\s*=\s*|out of\s+)([1-9][0-9,]*)\b", re.I)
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
ROLE_ORDER = {"abstract": 0, "body": 1, "figure_caption": 2, "table": 3}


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

    def for_review(self):
        return {"role": self.role, "context": self.context, "value": self.cell,
                "model": self.model, "dataset": self.dataset, "metric_cue": self.metric_cue}

    def for_check(self):
        spec = {"role": self.role, "target": self.target}
        if self.basis:
            spec["basis"] = self.basis
        if self.denominator:
            spec["denominator"] = self.denominator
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


def page_groups(lines, middle, width):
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


def prose_blocks(pages, tables, recovered_boxes):
    table_boxes = recognized_table_boxes(tables)
    for number, page in enumerate(pages.pdf.pages, start=1):
        lines = [words for _, words in pages.lines(number)]
        groups = page_groups(lines, (page.bbox[0] + page.bbox[2]) / 2, page.width)
        references = False
        for group in groups:
            if references:
                break
            section, role, buffer, previous = "body", "body", [], None
            for line in group:
                words = [word for word in line if outside_tables(word, table_boxes[number] + recovered_boxes[number])]
                if not words:
                    continue
                text = normalize(" ".join(word["text"] for word in words))
                if REFERENCES.fullmatch(text):
                    if buffer and role != "table_caption":
                        yield number, role, buffer
                    references = True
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
        if references:
            break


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


def prose_mentions(pages, tables, recovered_boxes):
    for page, role, words in prose_blocks(pages, tables, recovered_boxes):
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
            if COMPARATIVE.search(before):
                continue
            magnitude, _, unit = parsed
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
            local_datasets = [d for d in datasets if left <= d[1] < right]
            dataset = nearest(local_datasets, start, end) or nearest(datasets, start, end, before=100, after=0)
            notes = []
            if len({d[0] for d in local_datasets}) > 1:
                notes.append("dataset_scope")
            if APPROXIMATE.search(before):
                notes.append("qualified_value")
            basis, denominator = supporting_locators(text, start, end, tokens, page, parsed[2])
            cell = cell_evidence(value_words, page, parsed)
            context = text[max(0, start - 175):min(len(text), end + 135)].strip()
            yield Mention(role, label, cue, context, cell, region(cell), model, dataset, basis, denominator, tuple(notes))


def table_mentions(tables):
    for table in tables.values():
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
                yield Mention("table", metric, column, label, printed, target, identity, dataset, scope_notes=notes)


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
                if dataset == "imagenet" and re.search(r"\(21k\)", label, re.I):
                    dataset = "imagenet21k"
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
                                         scope_notes=("recovered_table",)))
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
    same_model = left.model and left.model == right.model
    same_dataset = left.dataset and left.dataset == right.dataset
    same_family = left.model and right.model and (
        left.model == family(right.model) or right.model == family(left.model))
    if left.model and right.model and not (same_model or same_family):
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
        if not (left.dataset.startswith(right.dataset) or right.dataset.startswith(left.dataset)
                or "dataset_scope" in reviews):
            return None
        reviews.append("dataset_scope")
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
                   "review_reasons": list(dict.fromkeys(reviews))}


def location(mention):
    return (mention.cell["page"], *(round(n, 3) for n in mention.cell["bbox"]))


def propose(pages, tables):
    buckets = defaultdict(lambda: defaultdict(list))
    counts = dict.fromkeys(ROLE_ORDER, 0)
    seen = set()
    recovered, regions = recovered_tables(pages, tables)
    for mention in chain(prose_mentions(pages, tables, regions), table_mentions(tables), recovered):
        identity = (mention.role, location(mention), mention.metric)
        if identity in seen:
            continue
        seen.add(identity)
        counts[mention.role] += 1
        buckets[mention.metric][mention.role].append(mention)
    ranked = []
    for roles in buckets.values():
        for first, second in combinations(sorted(roles, key=ROLE_ORDER.get), 2):
            for left, right in product(roles[first], roles[second]):
                if location(left) == location(right):
                    continue
                evidence = compatible(left, right)
                if evidence:
                    score, details = evidence
                    ranked.append((score, left, right, details))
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
    return identifier, rule, {"id": identifier, "evidence": evidence, "left": left.for_review(),
                              "right": right.for_review(), "compare": dimensions,
                              "status": "needs_review" if evidence["review_reasons"] else "candidate"}
