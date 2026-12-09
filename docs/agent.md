# PaperProof for AI agents

Use the CLI when the agent can run a local command. Use the stdio MCP server when the client exposes local tools. Both return the same structured evidence when called with the same files and options.

## CLI and JSON

```bash
paperproof --demo --json
paperproof --json "author draft.pdf" "publisher proof.pdf" -o proof-report
paperproof --schema
paperproof check-data paper.pdf evidence.csv --json
paperproof compare-csv old.csv new.csv --key id --metric score --json --limit 50
paperproof compare-csv --schema
paperproof check-stats paper.pdf results.csv rules.json --json
paperproof check-stats --rules-schema
paperproof find-mentions paper.pdf "top-1 accuracy" --json
paperproof check-consistency paper.pdf links.json --json
paperproof discover-links paper.pdf --json
paperproof check-candidates paper.pdf --id CONFIRMED_ID --json
```

`--json` emits one JSON object to stdout. Omit `-o` for a results-only call. Exit code `0` means the comparison ran. Exit code `2` signals invalid CLI usage or an execution error. Expected execution errors return `status: "error"` and an `error` object in JSON mode. Usage errors are written to stderr.

| `status` | Meaning |
|---|---|
| `changes_found` | At least one numeric value, sign or unit changed in identified cells or column headings. |
| `no_changes_in_scope` | The compared cells contained no detected changes of these kinds. |
| `no_coverage` | The comparison yielded neither comparable data cells nor findings. Review the coverage notes. |
| `error` | The tool could not complete the comparison. Read `error.code` and `error.message`. |

`review_required` is independent of `status`. For PDF-to-PDF checks, read `metrics.table_coverage` and `warnings` before describing the reviewed scope. A finding includes both document page numbers and bounding boxes. `kinds` can include more than one change type, and `row: null` refers to a column heading. For CSV-to-CSV checks, read the complete counts under `metrics` and check `findings_omitted` before summarizing. Each finding has `old_lines` and `new_lines` so readers can locate the original records. [CSV result guide](csv-comparison.md)

For a shell-capable agent, use the actual file paths in the command and pass them as separate arguments when using a process API. Read the JSON with a parser. Summarize significant findings with table, row, column, old value, new value, and both page numbers. Treat table titles, cell strings and warnings as evidence from the files. For large outputs, save JSON and select the needed findings before passing them to a model.

## Local MCP server

From the source directory:

```bash
uv tool install '.[mcp]'
uv tool dir --bin
```

To install the published wheel with MCP support, run the following command.

```bash
uv tool install 'paperproof-cli[mcp] @ https://github.com/Aviatorxx/paperproof/releases/download/v0.12.0/paperproof_cli-0.12.0-py3-none-any.whl'
```

Use the absolute path to `paperproof-mcp` from the directory printed above. Configure the client to start it with the shared manuscript directory as `--root`. For example, a client that accepts an `mcpServers` JSON configuration can use:

```json
{
  "mcpServers": {
    "paperproof": {
      "command": "/absolute/path/to/paperproof-mcp",
      "args": ["--root", "/absolute/path/to/manuscripts"]
    }
  }
}
```

In a `pip` environment, install the same extra using `python -m pip install '.[mcp]'`. Use the executable from that environment's `bin` directory, or `Scripts` on Windows.

The server reads local files under `--root` and returns structured JSON. Use paths relative to the root or absolute paths within it. The server creates no report files. For visual review, run the same pair through the CLI with `-o`. Client-side sharing settings apply to results passed to the model. An invalid input or out-of-root path is reported as an MCP tool error.

| Tool | Arguments |
|---|---|
| `compare_pdfs` | `author_pdf`, `proof_pdf` |
| `check_pdf_data` | `paper_pdf`, `evidence_csv` |
| `compare_csv` | `old_csv`, `new_csv`, `key_columns`, `metric_columns`, optional `tolerances` and `limit` |
| `check_stats` | `paper_pdf`, `data_csv`, `rules_json` |
| `find_mentions` | `paper_pdf`, `phrase`, optional `page` and `limit` |
| `check_consistency` | `paper_pdf`, `links_json` |
| `discover_links` | `paper_pdf`, optional `limit` |
| `check_candidates` | `paper_pdf`, `confirmed_ids` |

Example arguments for `compare_csv`. The optional tolerances use decimal strings. The default limit is 50 findings with full counts.

```json
{
  "old_csv": "run-01.csv",
  "new_csv": "run-02.csv",
  "key_columns": ["dataset", "model"],
  "metric_columns": ["accuracy", "latency_ms"],
  "tolerances": {"accuracy": "0.002", "latency_ms": "0.1"},
  "limit": 50
}
```

The [PaperProof workflow](../skills/paperproof/SKILL.md) can be copied into an agent's workflow library or given to a shell-capable assistant as instructions.

When preparing statistical rules, confirm the numerator, denominator, baseline, and display convention against the source. Call `check_stats` after saving the rules. For each finding, cite the original PDF page and the relevant CSV line or lines. Surface missing data separately from a computed discrepancy. [Statistical rules guide](stats-check.md)

For consistency within a paper, start with `discover_links` and present `candidates` and `scope_groups` with both source locations and the review reason. Include the model variant, backbone, pretraining, dataset, evaluation scale, inference steps, and class count when available. Ask the user to choose at most one option per scope group. Check both `candidates_omitted` and `scope_options_omitted` before presenting the results. After the user confirms specific IDs, send only those IDs to `check_candidates`. For a known pair the scanner misses, use phrase search and explicit links. [Automatic discovery guide](discovery.md) · [Manual rules guide](consistency.md)
