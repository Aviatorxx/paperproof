#!/usr/bin/env python3
"""Compare paper proofs and tabular data locally."""

import argparse
from dataclasses import asdict
from html import escape
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote

import pdfplumber
from pdfminer.pdfdocument import PDFEncryptionError
from pdfminer.psexceptions import PSException
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException

from . import __version__
from .tables import compare, read_tables


KIND_NAMES = {"number": "数值", "sign": "负号", "unit": "单位"}
SCHEMA_VERSION = 1


class PaperProofError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

    def result(self):
        return {"schema_version": SCHEMA_VERSION, "tool_version": __version__, "status": "error",
                "error": {"code": self.code, "message": str(self)}}


def pdf_link(source, output, page):
    try:
        url = quote(Path(os.path.relpath(source, output)).as_posix())
    except ValueError:  # The source and report may be on different Windows drives.
        url = source.as_uri()
    return f"{url}#page={page}"


def figure(cell, pdf, source, side, output, stage, rendered, label=None):
    page = pdf.pages[cell.page - 1]
    image = f"pages/{side}-{cell.page}.png"
    if image not in rendered:
        (stage / image).parent.mkdir(exist_ok=True)
        page.to_image(resolution=125, antialias=True, force_mediabox=True).save(stage / image)
        rendered.add(image)

    x0, top, x1, bottom = cell.bbox
    page_x, page_y, _, _ = page.bbox
    box = dict(left=(x0 - page_x) / page.width, top=(top - page_y) / page.height,
               width=(x1 - x0) / page.width, height=(bottom - top) / page.height)
    style = ";".join(f"{name}:{value:.5%}" for name, value in box.items())
    label = label or ("作者稿" if side == "old" else "校样")
    link = escape(pdf_link(source, output, cell.page), quote=True)
    return f"""<figure class="{side}">
<figcaption><div><strong>{label} · 第 {cell.page} 页</strong><br><span>{escape(source.name)}</span></div>
<a href="{link}" target="_blank" rel="noopener">打开原页 ↗</a></figcaption>
<div class="paper"><img src="{image}" loading="lazy" alt="{label}第 {cell.page} 页">
<span class="mark" style="{style}" aria-hidden="true"></span></div></figure>"""


def write_report(old, new, old_source, new_source, output, stage, findings, warnings, metrics):
    css = Path(__file__).with_name("report.css").read_text(encoding="utf-8")
    rendered, rows = set(), []
    for idx, finding in enumerate(findings):
        old_cell, new_cell = finding["old"], finding["new"]
        table = finding["table"]
        row = finding["row"] or "列标题"
        name = escape(f'{row} / {finding["column"]}')
        kinds = "、".join(KIND_NAMES[kind] for kind in finding["kinds"])
        before = escape(old_cell.text or "（空）")
        after = escape(new_cell.text or "（空）")
        left = figure(old_cell, old, old_source, "old", output, stage, rendered)
        right = figure(new_cell, new, new_source, "new", output, stage, rendered)
        rows.append(f"""<details class="finding" name="findings"{' open' if idx == 0 else ''}>
<summary><span class="place"><span class="table-id">表 {escape(table)}</span> {name}</span>
<span class="values"><span class="before">{before}</span><span aria-label="变为"> → </span>
<span class="after">{after}</span></span><span class="kind">{kinds}</span></summary>
<p class="caption">{escape(finding['title'])}</p><div class="pages">{left}{right}</div></details>""")

    notices = ""
    if warnings:
        items = "".join(f"<li>{escape(message)}</li>" for message in warnings)
        notices = f'<details class="notice"{" open" if not findings else ""}><summary>{len(warnings)} 项待人工核对</summary><ul>{items}</ul></details>'
    audited_tables = []
    for number, info in metrics["table_coverage"].items():
        page_links = []
        for label, source, pages in (("作者稿", old_source, info["author_pages"]),
                                     ("校样", new_source, info["proof_pages"])):
            anchors = [f'<a href="{escape(pdf_link(source, output, page), quote=True)}" '
                       f'target="_blank" rel="noopener">第 {page} 页</a>' for page in pages]
            page_links.append(f'{label} {"、".join(anchors)}')
        audited_tables.append(f'<li>表 {escape(number)} · {info["compared_cells"]} 个数据单元格 · '
                              f'{" · ".join(page_links)}</li>')
    coverage = ''
    if audited_tables:
        coverage = f'<details class="notice coverage-list"><summary>查看各表覆盖范围</summary><ul>{"".join(audited_tables)}</ul></details>'
    body = "\n".join(rows) or '<p class="empty">在已对齐并核对的表格单元格中没有发现目标变化。</p>'
    if not metrics["compared_cells"] and not findings:
        body = '<p class="empty">没有完成数据单元格比对。请查看待人工核对的项目。</p>'

    document = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>论文校样检查</title><style>{css}</style></head>
<body><main><header><h1>论文校样检查</h1><a href="findings.json">导出 JSON</a></header>
<div class="documents"><span><small>作者稿</small>{escape(old_source.name)}</span>
<span><small>校样</small>{escape(new_source.name)}</span></div>
<div class="coverage"><strong>{len(findings)} 处变化</strong><span>{metrics['matched_tables']} 张表已对齐</span>
<span>{metrics['compared_cells']} 个数据单元格已核对</span></div>
{coverage}{notices}<section aria-label="表格变化">{body}</section></main></body></html>"""
    (stage / "index.html").write_text(document, encoding="utf-8")


def input_pdf(source):
    path = Path(source).expanduser().resolve()
    if path.suffix.lower() != ".pdf":
        raise PaperProofError("invalid_input", "Both input files must have a .pdf extension.")
    if not path.is_file():
        raise PaperProofError("input_not_found", f"PDF file not found: {path.name}")
    return path


def pdf_problem(error):
    cause = error.args[0] if isinstance(error, PdfminerException) and error.args else error
    if isinstance(cause, PDFEncryptionError):
        return PaperProofError("encrypted_pdf", "Open and save an unlocked copy of the PDF locally.")
    return PaperProofError("invalid_pdf", str(error) or "The PDF could not be parsed.")


def save_report(old, new, sources, output, result, findings):
    def render(stage):
        write_report(old, new, *sources, output, stage, findings, result["warnings"], result["metrics"])

    publish_report(output, result, render)


def publish_report(output, result, render):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".paperproof-", dir=output) as staging:
        stage = Path(staging)
        render(stage)
        (stage / "findings.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if (stage / "pages").is_dir():
            (output / "pages").mkdir(exist_ok=True)
            for image in (stage / "pages").iterdir():
                image.replace(output / "pages" / image.name)
        (stage / "findings.json").replace(output / "findings.json")
        (stage / "index.html").replace(output / "index.html")


def run(old_source, new_source, output=None):
    """Return schema-v1 evidence; create a report only when output is supplied."""
    try:
        old_source, new_source = (input_pdf(path) for path in (old_source, new_source))
        with pdfplumber.open(old_source) as old, pdfplumber.open(new_source) as new:
            old_tables, old_warnings = read_tables(old)
            new_tables, new_warnings = read_tables(new)
            findings, warnings, metrics = compare(old_tables, new_tables)
            warnings = ([f"作者稿 · {message}" for message in old_warnings]
                        + [f"校样 · {message}" for message in new_warnings] + warnings)
            status = "no_changes_in_scope" if metrics["compared_cells"] else "no_coverage"
            if findings:
                status = "changes_found"
            result = dict(schema_version=SCHEMA_VERSION, tool_version=__version__, status=status,
                          old=old_source.name, new=new_source.name,
                          review_required=bool(warnings or not metrics["compared_cells"]),
                          metrics=metrics, warnings=warnings,
                          findings=[{**item, "old": asdict(item["old"]), "new": asdict(item["new"])}
                                    for item in findings])
            if output is not None:
                save_report(old, new, (old_source, new_source), Path(output).expanduser().resolve(), result, findings)
    except (PSException, PdfminerException, MalformedPDFException, ValueError) as error:
        raise pdf_problem(error) from error
    except OSError as error:
        raise PaperProofError("io_error", str(error)) from error
    return result


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in {"check-data", "data-template"}:
        from .data_check import data_cli

        return data_cli(argv[0], argv[1:])
    if argv and argv[0] == "compare-csv":
        from .csv_diff import csv_cli

        return csv_cli(argv[1:])
    if argv and argv[0] == "check-stats":
        from .stats_check import stats_cli

        return stats_cli(argv[1:])
    if argv and argv[0] in {"check-consistency", "find-mentions"}:
        from .consistency import consistency_cli

        return consistency_cli(argv[0], argv[1:])
    if argv and argv[0] in {"discover-links", "check-candidates"}:
        from .discovery_cli import discovery_cli

        return discovery_cli(argv[0], argv[1:])
    parser = argparse.ArgumentParser(prog="paperproof", description=__doc__,
                                     epilog="Other commands: discover-links, check-candidates, check-consistency, "
                                            "find-mentions, compare-csv, "
                                            "check-stats, check-data, data-template. "
                                            "Run paperproof COMMAND --help for details.")
    parser.add_argument("author_pdf", type=Path, nargs="?", help="author's draft PDF")
    parser.add_argument("proof_pdf", type=Path, nargs="?", help="revised or production proof PDF")
    parser.add_argument("-o", "--output", type=Path, help="write index.html, findings.json and page previews here")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--demo", action="store_true", help="compare the two packaged sample PDFs")
    modes.add_argument("--schema", action="store_true", help="print the JSON Schema for --json output")
    parser.add_argument("--json", action="store_true", help="emit only JSON to stdout; skip files unless -o is given")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)
    if args.schema:
        if args.author_pdf or args.proof_pdf or args.output:
            parser.error("--schema takes no PDF or output directory arguments")
        print(Path(__file__).with_name("result.schema.json").read_text(encoding="utf-8"), end="")
        return 0
    if args.demo:
        if args.author_pdf or args.proof_pdf:
            parser.error("--demo supplies both PDFs; omit positional arguments")
        demo = Path(__file__).with_name("demo")
        sources = demo / "author.pdf", demo / "proof.pdf"
    elif args.author_pdf and args.proof_pdf:
        sources = args.author_pdf, args.proof_pdf
    else:
        parser.error("provide AUTHOR_PDF and PROOF_PDF, or run paperproof --demo")

    output = args.output if args.json else (args.output or Path("proof-report"))
    try:
        result = run(*sources, output=output)
    except PaperProofError as error:
        if args.json:
            print(json.dumps(error.result()))
        else:
            print(f"PaperProof: {error}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result))
    else:
        print(f"{len(result['findings'])} findings, {len(result['warnings'])} review notes")
        if result["status"] == "no_coverage":
            print("No comparable numeric cells. Review the report's coverage notes.")
        print(output.expanduser().resolve() / "index.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
