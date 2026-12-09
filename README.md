<h1 align="center"><img src="docs/assets/paperproof-cover.webp" width="1180" alt="PaperProof"></h1>

<p align="center"><strong>Check the numbers before you publish.</strong></p>

<p align="center">Compare PDF proofs, trace numbers across a paper, and check experimental data on your own machine. Every finding points back to a PDF page or CSV row.</p>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a> · <a href="#quick-start">Quick start</a> · <a href="#ai-and-agents">AI &amp; agents</a> · <a href="#benchmark">Benchmarks</a> · <a href="https://github.com/Aviatorxx/paperproof/releases/latest">Release</a>
</p>

## Quick start

Install the wheel with [uv](https://docs.astral.sh/uv/getting-started/installation/) and try the built-in PDFs.

```bash
uv tool install https://github.com/Aviatorxx/paperproof/releases/download/v0.12.0/paperproof_cli-0.12.0-py3-none-any.whl
paperproof --demo -o proof-report
```

Open **`proof-report/index.html`**. The demo finds a changed number, a dropped minus sign, and a unit change. To compare your files, pass the author draft first and the publisher proof second.

```bash
paperproof "author draft.pdf" "publisher proof.pdf" -o proof-report
```

[![PaperProof's demo report highlights 18 mW on draft page 1 and 18 MW on proof page 2](docs/assets/proof-comparison.png)](docs/assets/proof-comparison.png)

*Actual demo report. The table moved to page 2 and its rows and columns were reordered. The highlighted cells and original-page links show exactly where the unit changed.*

<details>
<summary>Install with pip or from source</summary>

In a Python 3.11+ virtual environment, run `python -m pip install /path/to/paperproof_cli-0.12.0-py3-none-any.whl`. From the source checkout use `uv tool install .` or `python -m pip install .`.

Checks and reports run offline after installation. Keep reports and source PDFs in their original relative locations so the page links keep working.

</details>

## Choose a workflow

| Your inputs | What PaperProof checks |
| --- | --- |
| **Two PDF versions** | Numeric values, units, and minus signs in aligned tables, with the old and new locations. [PDF comparison results](benchmark/real/RESULTS.md) |
| **One paper** | Likely references to the same result in the abstract, body, captions, and tables. [Discovery guide](docs/discovery.md) |
| **Two CSV snapshots** | Added or removed rows, duplicate keys, and numeric changes beyond per-metric tolerances. [CSV guide](docs/csv-comparison.md) |
| **One paper and its source data** | Recompute percentages and gains, or compare selected PDF cells with expected values from a CSV. [Statistical rules](docs/stats-check.md) · [PDF-to-CSV checks](docs/data-check.md) |

### Check consistency within a paper

```bash
paperproof discover-links paper.pdf -o proof-report/links
```

Open **`proof-report/links/index.html`**. Review the matching evidence and both original locations, then export the candidates you confirm. When the report lists multiple model, pretraining, or evaluation settings, select one per group if the paper establishes the scope.

```bash
paperproof check-candidates paper.pdf paperproof-selection.json -o proof-report/confirmed
```

The confirmed check compares values and available unit, denominator, and improvement evidence. [Discovery and review guide](docs/discovery.md)

<details>
<summary>Compare experiment runs or recompute a percentage</summary>

Use the same key columns for both runs. Repeat `--key` for a composite key and set each tolerance in the metric's own units.

```bash
paperproof compare-csv before.csv after.csv --key dataset --key model \
  --metric accuracy --metric latency_ms --tolerance latency_ms=0.1 -o proof-report/csv
```

For a statistical claim, define the numerator, denominator, baseline and rounding in the rules file. A change from 60% to 66% is **6 percentage points** or a **10% relative increase**.

```bash
paperproof check-stats paper.pdf results.csv rules.json -o proof-report/stats
```

[CSV input examples](docs/csv-comparison.md) · [Worked statistical example](docs/stats-check.md)

</details>

## AI and agents

**CLI.** Use `--json` for structured output and `--schema` to inspect the format. The results include original page and bounding-box references for PDF findings and line numbers for CSV findings.

```bash
paperproof discover-links paper.pdf --json --limit 50
```

**MCP.** Install the optional `mcp` extra and point `paperproof-mcp --root` at the manuscript directory. Present candidates and scope groups with both locations, then pass the user's confirmed IDs to `check_candidates`. Check coverage and omitted-item counts before summarizing. [CLI and MCP setup](docs/agent.md) · [Copyable agent workflow](skills/paperproof/SKILL.md)

## Benchmark

| Sample | Observed result |
| --- | --- |
| **Four public arXiv version pairs** | PaperProof and PDF_Diff both found **14/14** verified numeric changes. PaperProof had **0** incorrect numeric alerts in the 53 reviewed cells. [PDF audit](benchmark/real/RESULTS.md) |
| **Six synthetic proof pairs** | Located **12/12** planted changes to numbers, units, and signs. [Fixtures and scoring](benchmark/fixtures/ground_truth.json) |
| **Automatic discovery** | v0.12.0 recovered **15/18** on the previous five-paper blind set, up from **4/18**. On five fresh papers, both versions found **8/16**. [Discovery audit](benchmark/discovery/RESULTS.md) |
| **Public data and manual checks** | Three CSV datasets agreed with an independent exact-arithmetic check. The audits also cover **117** statistical claims and **9** confirmed cross-section pairs. [CSV](benchmark/csv/RESULTS.md) · [Statistics](benchmark/stats/RESULTS.md) · [Consistency](benchmark/consistency/RESULTS.md) |

**Check coverage before trusting an empty report.** PaperProof works with text-based PDFs and supported numbered tables, including some unruled and continued tables. Scans, unreadable cells, complex merged headers, and ambiguous labels may need a manual pass. [Discovery coverage](docs/discovery.md#how-to-interpret-candidates--怎样读候选) · [PDF audit methodology](benchmark/real/RESULTS.md)

## Contribute a case

Share a small PDF or CSV example, the expected result, and the original page or line. For a private manuscript, a synthetic example with the same layout works too. [Open an issue](https://github.com/Aviatorxx/paperproof/issues/new) · [Existing fixtures](benchmark/fixtures/ground_truth.json)

[MIT License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
