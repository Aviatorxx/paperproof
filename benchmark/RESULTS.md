# PaperProof 与 PDF_Diff 对照实测

2026 年 12 月 8 日，在同一台 Mac 上逐对运行两款工具。测试集有 **6 对、13 页可分享的合成 PDF**，其中 5 对在 PaperProof 原型的版式支持范围内，1 对是无横线表格压力样例。所有变化均有预先写入的答案和双侧位置。

| 样例 | 预设变化 | PaperProof 准确识别并定位 | PDF_Diff 双侧命中 | PDF_Diff 文本差异条数 |
|---|---:|---:|---:|---:|
| [01 全边框表格](results/01-grid-edits/paperproof/index.html) | 4 | 4 | 4 | 4 |
| [02 三线表，列标题和专用单位列](results/02-booktabs-units/paperproof/index.html) | 2 | 2 | 2 | 2 |
| [03 换页、改三线表、重排行列](results/03-repage-reorder/paperproof/index.html) | 3 | 3 | 3 | 3 |
| [04 排版及正文改变，表格数值等价](results/04-format-control/paperproof/index.html) | 0 | 0 | 0 | 6 |
| [05 数字顺序相同，归属行互换](results/05-swap/paperproof/index.html) | 2 | 2 | 0 | 2 |
| [06 无横线表格，超出版式范围](results/06-unruled-stress/paperproof/index.html) | 1 | 0，提示人工核对 | 1 | 1 |
| **范围内合计** | **11** | **11** | **9** | **17** |
| **全部样例合计** | **12** | **11** | **10** | **18** |

**这批样例里，PaperProof 在支持范围内命中 5 处数值、2 处负号和 4 处单位变化，0 条额外告警。** 每条命中均核对了表号、行名、列名、变化类别、旧值与新值，以及两份 PDF 的页码和位置。换页样例中的 `North / Power` 从作者稿第 1 页的 `18 mW` 变为校样第 2 页的 `18 MW`。Chrome 实际打开了两侧原页链接。 [换页报告](results/03-repage-reorder/paperproof/index.html)

样例 05 中，PDF_Diff 标出了 `North`、`South` 两个标签的变化。两个数字在 PDF 的文本顺序中保持不变，所以两个数值区域没有被标出。PaperProof 按站名对齐，报告 `North` 从 `5.1` 变成 `9.2`，`South` 从 `9.2` 变成 `5.1`。在样例 06 中，PDF_Diff 直接标到了 `−4.0 → 4.0`，PaperProof 无法读取表格结构，提示人工核对。 [PDF_Diff 的标签变化](results/05-swap/pdf-diff/author_vs_proof.diff.html) · [PDF_Diff 的无横线表格结果](results/06-unruled-stress/pdf-diff/author_vs_proof.diff.html)

## 评分口径

- PaperProof 采用逐格评分。同一表格位置的旧值、新值和类别必须与答案相同，两侧的页码和框选区域也必须命中原单元格。表头单位按列标题计一处。
- PDF_Diff 是文本差异工具。「双侧命中」指两份 PDF 中都存在文本差异框，覆盖预设单元格的相关文字，单独框住单位也算。本次这些命中均能在同一个差异块中找到双侧位置。一个较宽的差异块也可能覆盖多处变化。原始文本差异条数单独列出，其中包含正常的正文和排版文本变化。样例 03 另有 1 条整页插入记录。
- 两种口径反映两款工具各自能提供的证据。这几对文档用来验证具体能力，无法估计真实期刊校样上的总体准确率。

实际运行的 PDF_Diff 为 `0.1.0`，提交 `6ffbc0462e7cc5180c91426bf64d9c9a8f53c56b`，使用单进程及默认匹配选项，输出 JSON 和 HTML。 [运行记录与输入哈希](results/summary.json) · [样例答案及坐标](fixtures/ground_truth.json) · [PDF_Diff 对照版本](https://github.com/robertklee/PDF_Diff/tree/6ffbc0462e7cc5180c91426bf64d9c9a8f53c56b)
