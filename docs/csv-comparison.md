# Compare CSV snapshots · 对比 CSV 快照

```bash
paperproof compare-csv old.csv new.csv \
  --key dataset --key model --metric accuracy --metric latency_ms \
  --tolerance accuracy=0.002 --tolerance latency_ms=0.1 \
  -o proof-report/csv
```

Pass the older file first. Pick at least one key column and one numeric metric column. Name each key and metric as a separate option. Both files must have those column names. Extra columns are ignored. The report files are `index.html` and `findings.json`.

旧文件放在前面。至少指定一列主键和一列数值指标，多列时重复传入相应选项。两份文件必须包含指定列，其它列会跳过。报告包含 `index.html` 和 `findings.json`。

| Rule | Behavior / 行为 |
|---|---|
| Input | Comma-separated CSV with a unique header row and UTF-8 encoding, with or without a BOM. Quoted fields may span multiple lines. 使用 UTF-8 逗号分隔文件，支持 BOM 和带引号的跨行字段。表头不可重名。 |
| Keys | Key values are exact, case-sensitive text. `01` and `1` are distinct. Empty or whitespace-only key fields require review. 主键按原始文本对齐，区分大小写并保留前导零和空格。空白主键需核对。 |
| Duplicate keys | If either file repeats a key, report it once with all observed line numbers on each side. Skip row and value changes for that key until it is resolved. 任一侧主键重复时，报告两侧所有命中行号，该键暂停判断新增、删除和数值变化。 |
| Metrics | Use plain signed decimals or scientific notation. Compare in the same unit. Each tolerance is an absolute, inclusive bound and defaults to zero. Use `0.002` for a 0–1 metric where 0.2 percentage points are acceptable. 数值支持正负号、小数和科学计数法。容差是同单位下的绝对值上限，边界包含在内，默认是零。 |
| Missing values | Blank metric cells on both sides count as missing. Filling or clearing a numeric cell is reported separately. Non-numeric text such as `NA` requires review. 两侧均空计为缺失。填入或清空数值单独报告。`NA` 等不可读数值标记为待核对。 |
| Line numbers | Physical, 1-based line numbers include the header. For a quoted multiline record, use its starting line. 行号从 1 开始并包含表头。跨行记录定位到起始行。 |

## JSON and automation · JSON 与自动化

```bash
paperproof compare-csv old.csv new.csv --key id --metric score --json --limit 50
paperproof compare-csv --schema
```

Use `status`, `review_required`, `metrics`, and `findings_omitted` together. `--limit` caps detailed findings and leaves the counts intact. Leave it out to get all details, or use `--limit 0` for counts only. Exit code `0` means the comparison ran and `2` signals an error.

一起读取 `status`、`review_required`、`metrics` 和 `findings_omitted`。`--limit` 只限制详情条数，汇总仍计算所有记录。省略该参数可读取完整明细，设为 `0` 只看汇总。退出码 `0` 表示核对执行成功，`2` 表示错误。

`no_changes_in_scope` covers the selected metrics of uniquely aligned rows. `no_coverage` means there were no comparable numeric pairs or confirmed changes. Confirmed row changes can coexist with `review_required` when there are no comparable numeric pairs or unresolved inputs.

`no_changes_in_scope` 表示已核对范围内无变化。`no_coverage` 表示没有可比数值或已确认的变化。有确定的新增或删除时仍可能需要复核，例如没有重合的主键或存在待核对记录。

[MCP setup · MCP 接入](agent.md) · [Public data tests · 公开数据实测](../benchmark/csv/RESULTS.md)
