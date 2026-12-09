# PaperProof

**Find what changed in a paper or dataset, down to the page or row.**

PaperProof checks that a number agrees across a paper's abstract, body, figure captions, and tables. It also compares PDF versions and CSV snapshots, and recomputes percentages from source data. All checks run locally and cite the original page or data line.

**English** · [简体中文](README.zh-CN.md) · [Quick start](#quick-start) · [Check within a paper](#check-consistency-within-a-paper) · [AI and agents](#ai-and-agents) · [Benchmarks](#benchmark) · [Releases](https://github.com/Aviatorxx/paperproof/releases)

![PaperProof highlights a unit change, 18 mW to 18 MW, on page 1 of the draft and page 2 of the proof](docs/assets/proof-comparison.png)

*Built-in demo. The table moves to page 2 and its rows and columns are reordered. PaperProof still finds `North / Power` and highlights `18 mW → 18 MW`.*

## Quick start

Install the release wheel with [uv](https://docs.astral.sh/uv/getting-started/installation/) and run the bundled demo.

```bash
uv tool install https://github.com/Aviatorxx/paperproof/releases/download/v0.12.0/paperproof_cli-0.12.0-py3-none-any.whl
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

## Check consistency within a paper

Start from one PDF. PaperProof suggests links across the abstract, body, figure captions, and tables, using metric labels, named entities, and surrounding text. Open the HTML report to inspect both original locations, select the links you confirm, and export the selection.

```bash
paperproof discover-links paper.pdf -o proof-report/links
paperproof check-candidates paper.pdf paperproof-selection.json -o proof-report/confirmed
```

Run the second command with the downloaded file. It checks the confirmed pairs for differences in values and available unit, denominator, and improvement evidence. The report groups ambiguous model variants and pretraining settings for you to select. It distinguishes single- and multi-scale mIoU columns and named class protocols such as PASCAL-Context with 59 or 60 classes and links dataset split sizes from prose and table captions. For supported benchmarks, the report distinguishes stated inference steps and avoids comparing a gain as an absolute score. Ordered gain lists and single average relative gains are also supported. Supported table layouts let it map score lists to their stated backbone order and distinguish FGVC mean accuracy from individual dataset scores. [Discovery and review guide](docs/discovery.md) · [Public paper audit](benchmark/discovery/RESULTS.md)

## Recompute statistical claims

Use source numerators and denominators to check a printed percentage. Add a baseline to compare two rates. For example, a move from 60% to 66% is an increase of **6 percentage points** or **10% relative to baseline**. The rules name the intended calculation and the number of decimal places.

```bash
paperproof check-stats paper.pdf results.csv rules.json -o proof-report/stats
```

The report links to the original PDF page and shows the CSV lines and operands used in each calculation. It covers numbered table cells and explicitly selected PDF regions. [Rules and worked example](docs/stats-check.md) · [Public benchmarks](benchmark/stats/RESULTS.md)

## Compare two CSV snapshots

Use a single key such as `id`, or repeat `--key` for a composite key. Run the repository example from the checkout, or substitute your own files.

```bash
paperproof compare-csv examples/metrics-before.csv examples/metrics-after.csv \
  --key dataset --key model --metric accuracy --metric latency_ms \
  --tolerance accuracy=0.002 --tolerance latency_ms=0.1 -o proof-report/csv
```

Open `proof-report/csv/index.html` for added and removed rows, duplicate keys, and changed numeric values with original line numbers. The example reports one added row, one removed row, and two numeric changes. A latency change of 0.1 ms falls within the selected tolerance.

The comparator uses exact decimal arithmetic and ignores row and column order. It flags each duplicate key with all of its source lines and excludes it from value comparison. [CLI and input format](docs/csv-comparison.md) · [Public data tests](benchmark/csv/RESULTS.md)

## Check a PDF against its results

Export table, row, and column labels with `paperproof data-template paper.pdf`. Fill in expected values from your analysis and run `paperproof check-data paper.pdf evidence.csv`. Add `-o` for an HTML report with highlighted PDF pages and CSV line numbers. [PDF-to-CSV guide](docs/data-check.md)

## AI and agents

Shell-capable agents and scripts can read the JSON output.

```bash
paperproof --json "author draft.pdf" "publisher proof.pdf"
paperproof compare-csv old.csv new.csv --key id --metric score --json --limit 50
paperproof check-stats paper.pdf results.csv rules.json --json
paperproof check-consistency paper.pdf links.json --json
paperproof discover-links paper.pdf --json
```

PDF findings include both physical page numbers and bounding boxes. Check `status`, `review_required`, and the coverage before summarizing. Use `paperproof --schema` or `paperproof compare-csv --schema` for the result formats.

For a client with local MCP support, install the `mcp` extra and configure `paperproof-mcp --root /path/to/input-files`. Use `discover_links` to present candidates and scope options, then `check_candidates` with the IDs the user approved. The server also exposes the PDF, CSV and statistical checks. [MCP and CLI setup](docs/agent.md) · [Copyable agent workflow](skills/paperproof/SKILL.md)

## Benchmark

| Evaluation | PaperProof result |
|---|---|
| Four original arXiv version pairs, 53 manually examined cells | Located **14/14** verified numeric changes on both pages, with **0** incorrect numeric alerts in the examined cells. PDF_Diff also located all 14 changes. |
| Six synthetic pairs with known edits | Located **12/12** changes covering numbers, units, and minus signs. |
| Three public CSV datasets | A separate exact-arithmetic check agreed with all reported findings for NASA GISTEMP, OWID Energy, and Johns Hopkins CSSE. The CSSE files also exposed **11** collisions under a deliberately coarse country key. [CSV test details](benchmark/csv/RESULTS.md) |
| Four public PDF and data cases, 117 statistical claims | Verified original PDF locations and independently checked recomputations. The sample includes 95 matches, 18 input discrepancies, four unchecked values, and three additional controlled errors that were all detected. [Statistical benchmark](benchmark/stats/RESULTS.md) |
| Four public papers, nine confirmed cross-section pairs | Verified both original locations for all nine consistent pairs. Three intentional mislinks were detected and two review cases stayed unresolved. [Consistency benchmark](benchmark/consistency/RESULTS.md) |
| Automatic association in public papers | On the previous five-paper blind set, recovered **15/18** references, up from **4/18**, and removed both HRViT false alarms. All previously found links survived the 32-paper replay. Both versions found **8/16** on five fresh PDFs. [Discovery audit](benchmark/discovery/RESULTS.md) |

The arXiv sample also covers a three-page continued table. The fully unruled comparison used a separate control derived from the LiveBench PDFs. These are measured results on the listed samples. [Method and results](benchmark/real/RESULTS.md) · [Recorded audit](benchmark/real/audit.json)

## What it can check

- Text-based PDFs with numbered table captions, including supported grid, three-rule, and unruled layouts.
- Tables that move between pages or reorder rows and columns. Some continued tables can be joined when labels and headers align reliably.
- Numeric values, negative signs, and supported units, including units in column headers.

Check the report’s coverage before relying on an empty result. Scans, ambiguous labels, complex merged cells, and unreadable or unmatched tables may require manual review. PaperProof reports what changed between versions so the author can decide which value is correct.

## Contribute a case

A useful test case includes two shareable files, the expected change, and its page or line number. For CSVs, include the key and metric columns. A small synthetic example is enough if the originals are private. [Existing PDF cases](benchmark/fixtures/ground_truth.json)

PaperProof is distributed under the [MIT License](LICENSE). [Third-party notices](THIRD_PARTY_NOTICES.md)
