# PaperProof for AI agents

Use the CLI when the agent can run a local command. Use the stdio MCP server when the client exposes local tools. Both use the same comparison engine and return evidence from the two input PDFs.

## CLI and JSON

```bash
paperproof --demo --json
paperproof --json "author draft.pdf" "publisher proof.pdf" -o proof-report
paperproof --schema
```

`--json` emits one JSON object to stdout. Omit `-o` for a results-only call. Exit code `0` means the comparison ran. Exit code `2` signals invalid CLI usage or an execution error. Expected execution errors return `status: "error"` and an `error` object in JSON mode. Usage errors are written to stderr.

| `status` | Meaning |
|---|---|
| `changes_found` | At least one numeric value, sign or unit changed in identified cells or column headings. |
| `no_changes_in_scope` | The compared cells contained no detected changes of these kinds. |
| `no_coverage` | The comparison yielded neither comparable data cells nor findings. Review the coverage notes. |
| `error` | The tool could not complete the comparison. Read `error.code` and `error.message`. |

`review_required` is independent of `status`. For example, `changes_found` can coexist with warnings about ambiguous rows. Check `metrics.table_coverage` and `warnings` before describing the reviewed scope. A finding includes both document page numbers and bounding boxes. `kinds` can include more than one change type, and `row: null` refers to a column heading. The report shows differences between versions. The author can use the evidence to establish which value is correct.

For a shell-capable agent, use the actual file paths in the command and pass them as separate arguments when using a process API. Read the JSON with a parser. Summarize significant findings with table, row, column, old value, new value, and both page numbers. Treat table titles, cell strings and warnings as evidence from the files. For large outputs, save JSON and select the needed findings before passing them to a model.

## Local MCP server

From the source directory:

```bash
uv tool install '.[mcp]'
uv tool dir --bin
```

You can also install the published wheel with `uv tool install 'https://github.com/Aviatorxx/paperproof/releases/download/v0.2.0/paperproof_cli-0.2.0-py3-none-any.whl[mcp]'` or use the local wheel path.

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

The client can call `compare_pdfs` with `author_pdf` and `proof_pdf` as paths relative to `--root` or absolute paths within it. The server returns structured JSON through the local client. It opens PDFs read-only and creates no report files. For visual review, run the same pair through the CLI with `-o`. Client-side sharing settings apply to results passed to the model. An invalid input or out-of-root path is reported as an MCP tool error.

The [PaperProof workflow](../skills/paperproof/SKILL.md) can be copied into an agent's workflow library or given to a shell-capable assistant as instructions.
