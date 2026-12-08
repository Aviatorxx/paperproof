# PaperProof

**See what changed in a paper’s tables, and exactly where.**

PaperProof checks numeric tables in an author draft and a publisher proof. It matches cells by table, row, and column, then highlights changes in numbers, units, and minus signs on both original PDF pages. The comparison runs locally and needs no model or API key.

**English** · [简体中文](README.zh-CN.md) · [Quick start](#quick-start) · [AI and agents](#ai-and-agents) · [Benchmark](#benchmark) · [Releases](https://github.com/Aviatorxx/paperproof/releases)

![PaperProof highlights a unit change, 18 mW to 18 MW, on page 1 of the draft and page 2 of the proof](docs/assets/proof-comparison.png)

*Built-in demo. The table moves to page 2 and its rows and columns are reordered. PaperProof still finds `North / Power` and highlights `18 mW → 18 MW`.*

## Quick start

Install the release wheel with [uv](https://docs.astral.sh/uv/getting-started/installation/) and run the bundled demo.

```bash
uv tool install https://github.com/Aviatorxx/paperproof/releases/download/v0.2.0/paperproof_cli-0.2.0-py3-none-any.whl
paperproof --demo
```

The demo ships with two sample PDFs and reports three changes. To check your own files, pass their paths in this order.

```bash
paperproof "author draft.pdf" "publisher proof.pdf" -o proof-report
```

Open `proof-report/index.html` in your browser. Each finding has before and after values, highlighted page previews, and links to both original pages. Keep the report and PDFs in the same relative locations so the links keep working.

<details>
<summary>Install from source or with pip</summary>

From a source checkout, run `uv tool install .`. In a Python 3.11+ virtual environment, you can also use `python -m pip install .` or pass the wheel path in place of `.`. Installation fetches Python dependencies. Comparisons and reports work offline.

</details>

## AI and agents

Shell-capable agents and scripts can read the JSON output.

```bash
paperproof --json "author draft.pdf" "publisher proof.pdf"
```

Each finding includes the row and column, both values, both physical page numbers, and bounding boxes. `status` distinguishes changes, zero changes in compared cells, zero coverage, and execution errors. Check `review_required` and the per-table coverage when summarizing results. Use `paperproof --schema` for the result format.

For a client with local MCP support, install `uv tool install '.[mcp]'` and add `paperproof-mcp --root /path/to/manuscripts`. Its read-only `compare_pdfs` tool returns the same evidence. [MCP and CLI setup](docs/agent.md) · [Copyable agent workflow](skills/paperproof/SKILL.md)

## Benchmark

| Evaluation | PaperProof result |
|---|---|
| Four original arXiv version pairs, 53 manually examined cells | Located **14/14** verified numeric changes on both pages, with **0** incorrect numeric alerts in the examined cells. PDF_Diff also located all 14 changes. |
| Six synthetic pairs with known edits | Located **12/12** changes covering numbers, units, and minus signs. |

The arXiv sample also covers a three-page continued table. The fully unruled comparison used a separate control derived from the LiveBench PDFs. These are measured results on the listed samples. [Method and results](benchmark/real/RESULTS.md) · [Recorded audit](benchmark/real/audit.json)

## What it can check

- Text-based PDFs with numbered table captions, including supported grid, three-rule, and unruled layouts.
- Tables that move between pages or reorder rows and columns. Some continued tables can be joined when labels and headers align reliably.
- Numeric values, negative signs, and supported units, including units in column headers.

Check the report’s coverage before relying on an empty result. Scans, ambiguous labels, complex merged cells, and unreadable or unmatched tables may require manual review. PaperProof reports what changed between versions so the author can decide which value is correct.

## Contribute a case

A useful test case has two shareable PDFs, a table and cell label, both page numbers, and the expected change. For a manuscript you cannot share, a small synthetic example with the same layout is enough. [Existing synthetic cases](benchmark/fixtures/ground_truth.json)

PaperProof is distributed under the [MIT License](LICENSE). [Third-party notices](THIRD_PARTY_NOTICES.md)
