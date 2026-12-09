# Automatic discovery audit · 自动关联实测

PaperProof v0.8.0 recovered **12/12** previously missed references on four papers and retained **9/9** links from the original five-paper regression. In the final independent three-paper blind batch, the frozen candidate recovered **3/6**, compared with **0/6** in v0.7.0. The final header correction retained all three links and reduced that batch's scope options from 42 to nine.

上轮四篇盲测转入回归后，12 组原漏报全部找回。更早一批五篇论文仍找回 9/9。第三批独立盲测在发布候选冻结后运行，找回 3/6，旧版为 0/6。发布前最后一次修正保留了这三组，把该批的范围选项从 42 个减到 9 个。

## Release results · 发布版结果

| Suite | v0.7.0 found | v0.8.0 found | v0.8.0 missed | Flat false alarms | Flagged flat candidates | Scope groups / options / other-scope options |
|---|---:|---:|---:|---:|---:|---:|
| Earlier regression, five PDFs | 9/9 | 9/9 | 0 | 0 | 58 | 4 / 17 / 13 |
| Previous release’s blind set, four PDFs | 0/12 | 12/12 | 0 | 0 | 7 | 11 / 46 / 35 |
| First new batch, replay after fixes | 0/17 | 12/17 | 5 | 0 | 23 | 3 / 9 / 6 |
| Second new batch, replay after fixes | 0/12 | 9/12 | 3 | 0 | 9 | 0 / 0 / 0 |
| Third new batch, replay after a header correction | 0/6 | 3/6 | 3 | 0 | 3 | 3 / 9 / 6 |

Every emitted flat candidate and every scope option was reviewed at a 500-result limit. A reference counts as found when both PDF locations and the claim scope agree, including a valid option pending user confirmation. A flat false alarm is a proposed pair for different claims. Scope options for other model, dataset, or experiment settings are counted separately. A flagged candidate can be a verified association that still requires a human decision. This audit measures the selected claims on the pinned files.

逐条检查了所有普通候选和范围选项。两处原页定位及统计口径都对上才计为找回，正确的范围选项仍需要人选定。普通候选中的错配计为误报，范围组里不同口径的选项单列。漏报分母是预先标注的参考关联。

### Previous blind set · 上轮盲测回归

- **ConvNeXt and Swin Transformer.** Recovery uses title, model, column header and training block evidence. ConvNeXt's 87.8 is on p. 7 in Table 1. Swin's 53.5 mIoU is on p. 7 in Table 3. The previously pinned coordinates were correct and two table numbers in the original gold labels were transcribed incorrectly. The original benchmark data is preserved. [Pinned locations](holdout-gold.json)
- **Active-Prompt.** Finds the original GSM8K training count `7,473` in the discussion and `7473` in Table 6 on PDF p. 14. It keeps the 1,000-item subsample outside that link. [Original PDF](https://aclanthology.org/2024.acl-long.73.pdf#page=14)
- **Lluna.** Links `4.26%` on PDF pp. 1, 2, and 7 to the mean relative gain row in Table 1 on p. 7. Confirmation checked value, unit and relative basis. [Original PDF](https://arxiv.org/pdf/2610.20526v1)

### New blind batches · 新盲测

| First run of each frozen candidate | Located | Missed | Flat false alarms | Flagged flat candidates | Scope groups / options |
|---|---:|---:|---:|---:|---:|
| [First batch](blind-v0.8.0-gold.json), [initial candidate](https://github.com/Aviatorxx/paperproof/commit/8d3dd28) | 8/17 | 9 | 5 | 20 | 10 / 35 |
| [Second batch](confirmation-v0.8.0-gold.json), [ownership and scope fix](https://github.com/Aviatorxx/paperproof/commit/753c89e) | 0/12 | 12 | 2 | 2 | 0 / 0 |
| [Third batch](transfer-v0.8.0-gold.json), [open-bottom and nested-header support](https://github.com/Aviatorxx/paperproof/commit/8b5b426) | 3/6 | 3 | 0 | 0 | 7 / 42 |

- **First batch.** The preliminary coordinate-only tally was 9/17. One MCE pair had the right physical cell under an incorrect table label and was excluded from the strict tally. We fixed competing dataset names and caption ownership. The release replay recovered 8/8 ThinkSLM split counts and 4/6 MCE averages. It missed DeiT's three references and two MCE averages.
- **Second batch.** Zero references were found on the first pass. The same two legacy false alarms linked training-budget percentages to accuracy. The release replay fixed the six nested split counts in AACL 2026 long.202, two defined gain-symbol pairs in VIP-MTL, and PVTv2's top-1 accuracy. Its abstract's identically printed top-1 error was excluded. Three Mask DINO links remain missing.
- **Third batch.** All three TransNeXt references were located on the first run and in the release replay. The additional dataset header correction excluded clearly different robustness columns and moved two pairs into ordinary review. InternImage's TTA results and the ACL paper's validation count in a table caption remain missing.

首轮曾按坐标初算 9/17。人工复核发现其中一条 MCE 的数字框在正确物理位置，报告却写错了表号，因此严格计分为 8/17。第二批初测 0/12，修复后复跑为 9/12。第三批初测和发布版复跑均为 3/6，另有 3 组漏报。三批 PDF 哈希、人工定位和各候选的分类记录均已保留。

## Reproduce · 复现

Install v0.8.0, then run the audit with a separate v0.7.0 executable if you want the comparison. The script downloads the pinned sources, verifies hashes, checks the old regression, and reproduces candidate IDs and located references in every suite. [Release audit labels](audit-v0.8.0.json) · [v0.7.0 audit](https://github.com/Aviatorxx/paperproof/blob/v0.7.0/benchmark/discovery/RESULTS.md)

```bash
python3 benchmark/discovery/run.py proof-report/discovery-audit --baseline /path/to/v0.7.0/paperproof
```
