"""Review suggested PDF links and check explicitly approved candidate IDs."""

import argparse
from collections import defaultdict
from hashlib import file_digest, sha256
from html import escape
import json
from pathlib import Path
import re
import sys

import pdfplumber
from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException

from . import __version__
from .cli import PaperProofError, figure, input_pdf, pdf_problem, publish_report
from .consistency import ROLES, TextPages, compare_pair, write_report
from .data_check import check_summary
from .discovery import candidate_pair, location, propose, scope_anchor
from .stats_check import reject_duplicates, require_fields
from .tables import Cell, read_tables


SELECTION_MODE = "paperproof_candidate_review"
SCHEMA = Path(__file__).with_name("discovery-result.schema.json")


def fingerprint(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def scope_id(left, right, evidence, digest):
    anchors = scope_anchor(left, right, evidence)
    if anchors is None:
        return None
    source, other = anchors
    key = json.dumps([digest, source.metric, location(source), other.role])
    return sha256(key.encode("utf-8")).hexdigest()[:20]


def review_candidates(ranked, digest, limit):
    candidates, scopes = [], defaultdict(list)
    for _, left, right, evidence in ranked:
        identifier, _, candidate = candidate_pair(left, right, evidence, digest)
        group = scope_id(left, right, evidence, digest)
        if group:
            scopes[group].append(candidate)
        else:
            candidates.append(candidate)
    remaining = max(0, limit - len(candidates))
    shown = []
    for group, options in scopes.items():
        if not remaining:
            break
        shown.append({"id": group, "status": "needs_review", "options": options[:remaining],
                      "options_total": len(options)})
        remaining = max(0, remaining - len(options))
    return {"candidates": candidates[:limit], "candidates_total": len(candidates),
            "candidates_omitted": max(0, len(candidates) - limit), "scope_groups": shown,
            "scope_groups_total": len(scopes), "scope_options_total": sum(map(len, scopes.values())),
            "scope_options_omitted": sum(map(len, scopes.values())) - sum(len(g["options"]) for g in shown)}


def run_discovery(pdf_input, limit=50, output=None):
    if type(limit) is not int or not 0 <= limit <= 500:
        raise PaperProofError("invalid_input", "Limit must be an integer from 0 to 500.")
    try:
        source = input_pdf(pdf_input)
        digest = fingerprint(source)
        with pdfplumber.open(source) as pdf:
            tables, warnings = read_tables(pdf)
            ranked, counts = propose(TextPages(pdf), tables)
            if digest != fingerprint(source):
                raise PaperProofError("pdf_changed", "PDF changed while it was being scanned. Reopen the current file.")
            result = {"schema_version": 1, "mode": "pdf_link_candidates", "tool_version": __version__,
                      "pdf_file": source.name, "pdf_sha256": digest, "status": "candidates_found" if ranked else "no_candidates",
                      **review_candidates(ranked, digest, limit),
                      "mentions_by_role": counts, "warnings": warnings, "review_required": True}
            if output is not None:
                destination = Path(output).expanduser().resolve()
                publish_report(destination, result, lambda stage: write_candidates(pdf, source, destination, stage, result))
        return result
    except (PSException, PdfminerException, MalformedPDFException, ValueError) as error:
        raise pdf_problem(error) from error
    except OSError as error:
        raise PaperProofError("io_error", str(error)) from error


def read_selection(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=reject_duplicates)
        require_fields(data, ("mode", "schema_version", "pdf_sha256", "candidate_ids"))
        if data["mode"] != SELECTION_MODE or type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise ValueError("Use the selection downloaded from the candidate report.")
        digest = data["pdf_sha256"]
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("The selection is missing a valid PDF fingerprint.")
        return data["candidate_ids"], digest
    except FileNotFoundError as error:
        raise PaperProofError("input_not_found", f"Selection file not found: {Path(path).name}") from error
    except ValueError as error:
        raise PaperProofError("invalid_selection", str(error)) from error
    except OSError as error:
        raise PaperProofError("io_error", str(error)) from error


def run_approved(pdf_input, ids, digest=None, output=None, selection_name="Reviewed candidates"):
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 500
            or not all(isinstance(item, str) and re.fullmatch(r"[0-9a-f]{20}", item) for item in ids)
            or len(set(ids)) != len(ids)):
        raise PaperProofError("invalid_selection", "Provide 1 to 500 distinct confirmed candidate IDs.")
    try:
        source = input_pdf(pdf_input)
        current = fingerprint(source)
        if digest is not None and digest != current:
            raise PaperProofError("pdf_changed", "This selection was generated for a different PDF. Review the current PDF again.")
        with pdfplumber.open(source) as pdf:
            tables, warnings = read_tables(pdf)
            pages = TextPages(pdf)
            ranked, _ = propose(pages, tables)
            wanted = set(ids)
            rules = {}
            groups = set()
            for _, left, right, evidence in ranked:
                identifier, rule, _ = candidate_pair(left, right, evidence, current)
                if identifier in wanted:
                    group = scope_id(left, right, evidence, current)
                    if group:
                        if group in groups:
                            raise PaperProofError("conflicting_scope_selection", "Confirm only one alternative in each scope group.")
                        groups.add(group)
                    issue = "qualified_value" if "qualified_value" in evidence["review_reasons"] else ""
                    rules[identifier] = rule, issue
                    if len(rules) == len(wanted):
                        break
            if len(rules) != len(wanted):
                raise PaperProofError("unknown_candidate", "At least one ID is unavailable for this PDF. Generate a fresh report.")
            if current != fingerprint(source):
                raise PaperProofError("pdf_changed", "PDF changed while it was being scanned. Review the current PDF again.")
            checks = [compare_pair(pages, tables, *rules[identifier]) for identifier in ids]
            metrics, status = check_summary(checks)
            review = bool(warnings) or any(c["status"] == "needs_review" for pair in checks for c in pair["comparisons"])
            result = {"schema_version": 1, "mode": "pdf_consistency", "tool_version": __version__, "status": status,
                      "pdf_file": source.name, "links_file": selection_name, "checks": checks, "metrics": metrics,
                      "warnings": warnings, "review_required": review, "candidate_ids": ids, "pdf_sha256": current}
            if output is not None:
                destination = Path(output).expanduser().resolve()
                publish_report(destination, result, lambda stage: write_report(pdf, source, destination, stage, result))
        return result
    except (PSException, PdfminerException, MalformedPDFException, ValueError) as error:
        raise pdf_problem(error) from error
    except OSError as error:
        raise PaperProofError("io_error", str(error)) from error


REVIEW_LABELS = {
    "dataset_scope": "数据集或评估范围待确认",
    "model_family": "只对上了模型系列",
    "context_only": "主要依据是共享措辞",
    "one_model_missing": "一处未明确注明模型",
    "one_dataset_missing": "一处未明确注明数据集",
    "competing_location": "存在依据相近的其它位置",
    "qualified_value": "一处为约数或边界值",
    "recovered_table": "表格值按表头位置识别，待确认同行",
    "pretraining_unspecified": "一处的预训练设置未明确",
    "count_scope": "样本范围需确认",
    "count_model_scope": "一处按模型列出，确认使用的是同一批样本",
    "constructed_split": "表述的是重划后的目标切分",
    "hierarchical_header": "按多层表头与分组定位",
    "table_scope": "模型、数据集、输入尺寸或训练设置待确认",
    "average_scope": "确认平均范围、聚合方式和比较基线",
    "evaluation_scale_unspecified": "一处未注明单尺度或多尺度评估",
    "class_count_unspecified": "一处未注明参与评估的类别数",
    "inference_steps_unspecified": "一处未注明推理步数",
}


def write_candidates(pdf, source, output, stage, result):
    css = Path(__file__).with_name("report.css").read_text(encoding="utf-8")
    rendered = set()

    def card(candidate, group=None):
        evidence = candidate["evidence"]
        view = []
        for side, color in (("left", "old"), ("right", "new")):
            mention = candidate[side]
            value = mention["value"]
            role = ROLES[mention["role"]]
            cell = Cell(value["text"], value["page"], value["bbox"])
            scope = " · ".join(escape(mention[f]) for f in ("model", "backbone", "dataset", "pretraining", "evaluation_scale",
                                                            "configuration", "split") if mention.get(f))
            if mention.get("class_count"):
                scope += f' · {mention["class_count"]} 类'
            if mention.get("inference_steps"):
                scope += f' · 推理 {mention["inference_steps"]} 步'
            view.append(f'<div><p>{scope}</p><p>{escape(mention["context"])}</p>'
                        f'{figure(cell, pdf, source, color, output, stage, rendered, label=role)}</div>')
        why = [f'指标 {evidence["metric"]}']
        if evidence["shared_model"]:
            why.append(f'模型 {evidence["shared_model"]}')
        if evidence["model_family"]:
            why.append(f'模型系列 {evidence["model_family"]}')
        if evidence["shared_dataset"]:
            why.append(f'数据集 {evidence["shared_dataset"]}')
        if evidence.get("shared_class_count"):
            why.append(f'类别数 {evidence["shared_class_count"]}')
        if evidence.get("shared_backbone"):
            why.append(f'骨干网络 {evidence["shared_backbone"]}')
        if evidence.get("shared_inference_steps"):
            why.append(f'推理 {evidence["shared_inference_steps"]} 步')
        if evidence.get("shared_pretraining"):
            why.append(f'预训练 {evidence["shared_pretraining"]}')
        if evidence.get("ordered_metrics"):
            why.append(f'指标顺序 {", ".join(evidence["ordered_metrics"])}')
        if evidence.get("comparison_scope"):
            why.append(f'比较基线 {evidence["comparison_scope"]}')
        if evidence["shared_terms"]:
            why.append(f'共享词 {", ".join(evidence["shared_terms"])}')
        warnings = " · ".join(REVIEW_LABELS[r] for r in evidence["review_reasons"])
        displayed = " / ".join(escape(candidate[side]["value"]["text"]) for side in ("left", "right"))
        locations = " / ".join(f'{ROLES[candidate[side]["role"]]}第 {candidate[side]["value"]["page"]} 页'
                               for side in ("left", "right"))
        identifier = candidate["id"]
        control = f'type="radio" name="{group}"' if group else 'type="checkbox"'
        return f"""<article class="candidate">
<label class="choose"><input {control} value="{identifier}"> 确认这两处属于同一指标和范围</label>
<details class="finding"><summary><span class="place">{escape(evidence['metric'])} · {locations}</span>
<span class="values">{displayed}</span><span class="kind">{'待人工辨认' if warnings else '建议核对'}</span></summary>
<p class="caption">{escape(' · '.join(why))}</p>
{'<p class="caption">' + escape(warnings) + '</p>' if warnings else ''}
<div class="pages">{''.join(view)}</div></details></article>"""

    cards = "".join(card(candidate) for candidate in result["candidates"])
    alternatives = []
    for group in result["scope_groups"]:
        identifier, options, total = group["id"], group["options"], group["options_total"]
        first = options[0]
        places = " / ".join(f'{ROLES[first[s]["role"]]}第 {first[s]["value"]["page"]} 页' for s in ("left", "right"))
        label = escape(f'{first["evidence"]["metric"]} · {places}')
        omitted = f" · 未显示 {total - len(options)} 项" if total > len(options) else ""
        alternatives.append(f'<details class="notice"><summary>{label} · {total} 个待确认选项{omitted}</summary>'
                            f'<label class="choose"><input type="radio" name="{identifier}" value="" checked> 暂不确认</label>'
                            + "".join(card(option, identifier) for option in options) + "</details>")
    count = result["candidates_total"]
    row_count = f"找到 {count} 组候选"
    if result["candidates_omitted"]:
        row_count += f'，另有 {result["candidates_omitted"]} 组未显示'
    if result["scope_groups_total"]:
        row_count += f' · {result["scope_groups_total"]} 组范围待确认'
    if result["scope_options_omitted"]:
        row_count += f'，另有 {result["scope_options_omitted"]} 个范围选项未显示'
    warnings = "".join(f"<li>{escape(warning)}</li>" for warning in result["warnings"])
    notice = f'<details class="notice"><summary>PDF 提取提示</summary><ul>{warnings}</ul></details>' if warnings else ""
    (stage / "index.html").write_text(f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>核对候选关联</title><style>{css}
.candidate {{margin:12px 0; background:white; padding:8px; border:1px solid var(--line)}}
.candidate .finding {{margin:4px 0 0}}
.choose {{font-weight:600;margin:2px 7px;display:inline-flex;align-items:center;gap:6px}}
.pages > div {{min-width:0;overflow-wrap:anywhere}}
#download {{font:inherit;border-radius:4px;padding:4px 12px;background:#095877;color:white;border:0}}
#download:disabled {{opacity:.6}}
.next {{overflow-wrap:anywhere}}
</style></head><body><main data-sha="{result['pdf_sha256']}">
<header><h1>核对候选关联</h1><a href="findings.json">候选 JSON</a></header>
<div class="documents"><span>{escape(result['pdf_file'])}</span><span>{row_count}</span></div>
<div class="coverage"><strong id="count" role="status">已确认 0 组</strong>
<button type="button" id="download" disabled>导出所选关联</button></div>
<p class="next">导出后运行 <code>paperproof check-candidates PDF paperproof-selection.json</code>。</p>
{notice}<section aria-label="候选关联">{cards}</section>
<section aria-label="范围待确认">{''.join(alternatives)}</section></main>
<script>
const checks = [...document.querySelectorAll('main input')];
const button = document.getElementById('download');
const status = document.getElementById('count');
function selected() {{ return checks.filter(box => box.checked && box.value).map(box => box.value); }}
function update() {{
  const count = selected().length;
  status.textContent = '已确认 ' + count + ' 组';
  button.disabled = count === 0;
}}
checks.forEach(box => box.addEventListener('change', update));
button.addEventListener('click', () => {{
  const review = {{mode: '{SELECTION_MODE}', schema_version: 1,
    pdf_sha256: document.querySelector('main').dataset.sha, candidate_ids: selected()}};
  const url = URL.createObjectURL(new Blob([JSON.stringify(review, null, 2)], {{type: 'application/json'}}));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'paperproof-selection.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}});
update();
</script></body></html>""", encoding="utf-8")


def discovery_cli(command, argv):
    parser = argparse.ArgumentParser(prog=f"paperproof {command}", description=__doc__)
    parser.add_argument("pdf", type=Path, nargs="?")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--json", action="store_true", help="print structured output without writing files unless -o is set")
    modes.add_argument("--schema", action="store_true", help="print the JSON result schema")
    parser.add_argument("-o", "--output", type=Path)
    scanning = command == "discover-links"
    if scanning:
        parser.add_argument("--limit", type=int, default=50, help="maximum displayed candidates (0–500)")
    else:
        parser.add_argument("selection", type=Path, nargs="?")
        parser.add_argument("--id", action="append", help="explicitly confirm a candidate ID; repeat for more than one")
    args = parser.parse_args(argv)
    if args.schema:
        if args.pdf or args.output or (not scanning and (args.selection or args.id)):
            parser.error("--schema takes no inputs or output paths")
        schema = SCHEMA if scanning else SCHEMA.with_name("consistency-result.schema.json")
        print(schema.read_text(encoding="utf-8"), end="")
        return 0
    if not args.pdf:
        parser.error("provide a PDF")
    if not scanning and bool(args.id) == bool(args.selection):
        parser.error("provide a downloaded selection file or one or more --id options")
    output = args.output
    if not args.json and output is None:
        output = Path("proof-report/links" if scanning else "proof-report/confirmed")
    try:
        if scanning:
            result = run_discovery(args.pdf, args.limit, output)
        elif args.selection:
            ids, digest = read_selection(args.selection)
            result = run_approved(args.pdf, ids, digest, output, args.selection.name)
        else:
            result = run_approved(args.pdf, args.id, output=output)
    except PaperProofError as error:
        if args.json:
            print(json.dumps({**error.result(), "mode": "pdf_link_candidates" if scanning else "pdf_consistency"}))
        else:
            print(f"PaperProof: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result))
    else:
        if scanning:
            print(f"{result['candidates_total']} candidate links, {result['scope_groups_total']} unresolved scope groups")
        else:
            metrics = result["metrics"]
            print(f"{metrics['matched']} matched, {metrics['mismatched']} mismatched, {metrics['unchecked']} unchecked")
        print(output.expanduser().resolve() / "index.html")
    return 0
