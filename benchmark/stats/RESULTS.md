# Public statistical claim checks · 公开统计口径实测

PaperProof v0.4.0 checked 117 values across three papers and one official report. The benchmark asserts the printed value and physical page against a hand-checked reference, checks the CSV line numbers, and recomputes the rounded result independently with high-precision decimal arithmetic.

四组公开样例共核对 117 个值，覆盖三篇论文和一份官方报告。逐项用人工核对的原值与物理页码验证 PDF 定位，再检查数据行号及用独立的高精度十进制计算得到的复算值。

| Source / 样例 | Claims | Match | Differs from inputs | Unchecked |
|---|---:|---:|---:|---:|
| [Do Correctness Probes Transfer?, Table D2](https://aclanthology.org/2026.aacl-long.227.pdf#page=17) | 21 | 21 | 0 | 0 |
| [FEC official results, national percentages](https://www.fec.gov/resources/cms-content/documents/2024presgeresults.pdf#page=2) | 26 | 26 | 0 | 0 |
| [BRAID, Table 4 absolute and relative improvement](https://chentaolue.github.io/pub-papers/tse21_api.pdf#page=9) | 40 | 23 | 17 | 0 |
| [LiveBench v1, Table 1 Coding and Data Analysis](https://arxiv.org/pdf/2406.19314v1#page=7) | 30 | 25 | 1 | 4 |

- **AACL accuracy.** CSV counts were transcribed from the paper's `Correct` and `N` columns. Qwen3-8B on MBPP-test has 199 correct out of 257, which rounds to `0.774` at three decimal places. This checks consistency between published fields.
- **FEC vote shares.** The generator extracts integer numerators and one shared denominator from row 53 of the official XLSX, then verifies the 26 percentages in physical PDF pages 2–6. For example, the value `49.80%` on page 5 recomputes from `77302580 / 155238302`. [Official workbook](https://www.fec.gov/resources/cms-content/documents/2024presgeresults.xlsx)
- **BRAID.** The two operands come from the paper's four-decimal before and after scores. All 17 strict differences fall within what those rounded inputs could produce. For example, the visible RACK Hit@1 values `0.3267` and `0.3853` recompute to `17.94%` relative improvement, while the paper shows `17.96%`. The interval check confirms both could be consistent at the published precision.
- **LiveBench.** The source score CSV and category map are an official repository snapshot. The generator sums subtask scores and divides by 100 times the number of subtasks. It saves the raw CSV line and task columns in `livebench-provenance.json`. On page 7 the PDF lists `42.4` for Llama 3 70B Instruct on Data Analysis, while the snapshot's line 36 yields `131.24 / 300 × 100 → 43.7`. This is a cross-source discrepancy. Two model IDs are absent from the source snapshot, so four checks retain PDF locations and are marked unchecked. [Pinned scores](https://raw.githubusercontent.com/LiveBench/LiveBench.github.io/19e766a5de4de07d672ed5bf9f0a69ceed1d39bf/public/table_2024_06_24.csv) · [Category map](https://raw.githubusercontent.com/LiveBench/LiveBench.github.io/19e766a5de4de07d672ed5bf9f0a69ceed1d39bf/public/categories_2024_06_24.json)

BRAID 的 17 项差异均与输入已舍入到四位小数的精度相容。LiveBench 的一项差异是论文与公开成绩快照之间的差异，另有两个模型未出现在该快照中。AACL 校验使用同一张表公布的计数列，FEC 使用单独发布的工作簿原始票数。

## Controlled errors · 受控错误

The public PDFs remain unchanged. A denominator changed from 257 to 256 in the AACL input produced a mismatch at the same paper cell. Swapping the percentage-point and relative-change formulas on the BRAID BIKER (Method) Hit@1 cells produced two mismatches at their original locations. All three controls were detected.

保持公开 PDF 不变。把 AACL 样例的分母从 257 改为 256，工具在原格报告差异。交换 BRAID 的百分点和相对提升公式，在两处原格均触发差异。三项对照全部命中。

## Reproduce · 复现

With PaperProof installed, run the script from the repository root. It downloads public inputs, verifies the pinned SHA-256 values, builds the CSV and rules files, and writes the reports in the chosen directory.

```bash
python3 benchmark/stats/run.py proof-report/public-stats
```
