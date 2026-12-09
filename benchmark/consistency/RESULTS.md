# Public paper consistency checks · 公开论文内部一致性实测

We checked nine confirmed associations across four unchanged public PDFs. For each association, the verifier checks the value and physical page on both sides against a hand-checked reference. The three intentional mislinks and two review cases use the same PDFs with different rule inputs.

在四篇未改动的公开 PDF 中核对了九组已确认关联。复现脚本逐项核验两侧原值与物理页码。三个错误关联和两个待确认样例保持 PDF 不变，用于检验规则判定。

| Paper / 论文 | Consistent pairs | Detected controls | Left for review |
|---|---:|---:|---:|
| [EfficientNet](https://proceedings.mlr.press/v97/tan19a/tan19a.pdf) | 4 | 1 | 1 |
| [EfficientNetV2](https://proceedings.mlr.press/v139/tan21a/tan21a.pdf) | 2 | 0 | 0 |
| [Do Correctness Probes Transfer?](https://aclanthology.org/2026.aacl-long.227.pdf) | 2 | 1 | 0 |
| [BRAID](https://chentaolue.github.io/pub-papers/tse21_api.pdf) | 1 | 1 | 1 |

- **EfficientNet.** The B7 ImageNet top-1 result `84.4%` is in the page 1 abstract and Figure 1 caption, and in Table 2 on page 6. The top-5 result `97.1%` agrees across the abstract, Table 2 and the body on page 7. Linking top-1 to top-5 deliberately triggers a numeric discrepancy. Leaving a valid top-1 link unconfirmed keeps it in review. [Abstract and figure caption](https://proceedings.mlr.press/v97/tan19a/tan19a.pdf#page=1) · [Table 2](https://proceedings.mlr.press/v97/tan19a/tan19a.pdf#page=6)
- **EfficientNetV2.** The `87.3%` ImageNet21k top-1 value agrees in the abstract on page 1, the body on page 2, and the results table on page 7. [Abstract](https://proceedings.mlr.press/v139/tan21a/tan21a.pdf#page=1) · [Results table](https://proceedings.mlr.press/v139/tan21a/tan21a.pdf#page=7)
- **Correctness probes.** The pooled AUC gap `0.075` agrees between pages 1 and 5. The MBPP-test denominator `257` agrees between pages 2 and 17. Linking the second denominator to a different dataset with `500` triggers a denominator discrepancy. [Appendix table](https://aclanthology.org/2026.aacl-long.227.pdf#page=17)
- **BRAID.** On physical page 9, the body and Table 4 agree on relative improvement of `4.02%` for BIKER (Method) Hit@1. Linking the body to the absolute improvement row triggers a basis discrepancy and leaves the numerical comparison for review. An unrestricted `Rel. Imp.` cue matches multiple rows and also stays in review. [Table 4 and surrounding text](https://chentaolue.github.io/pub-papers/tse21_api.pdf#page=9)

The installed-package tests separately use a two-page synthetic fixture with a changed value, `mW` versus `MW`, a changed denominator, and absolute versus relative improvement with the same printed number. These controls verify detection while the public cases verify rendering, exact locations, and section-to-section associations.

安装版测试另用一份两页合成 PDF，覆盖改漏数值、`mW` 和 `MW`、不同分母，以及印刷值相同但提升口径不同。公开论文样例验证原值与跨章节定位。

## Reproduce · 复现

Run the following from the source checkout after installing PaperProof. It retrieves the four PDFs, checks their SHA-256 hashes, writes the linked rules, and verifies the JSON results. HTML reports include original-page links on both sides.

```bash
python3 benchmark/consistency/run.py proof-report/public-consistency
```
