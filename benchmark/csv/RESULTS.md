# Public CSV benchmark · 公开 CSV 数据实测

PaperProof v0.3.0 was run on three pairs of public CSV files. The files were compared as published. A separate verifier grouped the rows by the selected key, computed numeric changes with rational arithmetic, and checked every kind, value, and source line in the uncapped JSON output. Its counts and findings agreed with PaperProof in all four runs below.

使用三对公开 CSV 的原始文件实测。另用独立脚本按指定主键分组、按有理数计算差值，并逐项复核完整 JSON 的类型、数值与行号。下表四次运行的汇总和明细均一致。

| Pair / 数据 | Old → new rows | Matched keys | Added | Removed | Duplicate keys | Numeric changes | Within tolerance |
|---|---:|---:|---:|---:|---:|---:|---:|
| [NASA GISTEMP](#nasa-gistemp) | 133 → 136 | 133 | 3 | 0 | 0 | 205 | 40 |
| [OWID Energy](#owid-energy) | 21,812 → 23,195 | 21,671 | 1,524 | 141 | 0 | 1,769 | 898 |
| [Johns Hopkins CSSE](#johns-hopkins-csse) | 3,456 → 3,469 | 3,417 | 52 | 39 | 0 | 2,384 | 0 |
| CSSE with a country-only key / 仅用国家键 | 3,456 → 3,469 | 165 | 11 | 1 | 11 | 237 | 0 |

The comparison counts changes in the supplied values and keys. A removed key can also reflect a label change. For example, the CSSE exports use different county labels across some snapshots. The country-only run intentionally uses a coarser key on the same files to verify duplicate handling. OWID had 270 newly populated cells and 28,514 cells blank on both sides across the two selected metrics and matched rows.

这些计数反映所选字段在文件里的差异。旧键消失可能由改名引起。CSSE 另用较粗的国家字段作主键，验证遇到冲突时是否标明行号。OWID 在已对齐的行和所选两列中，另有 270 格由空白变为数值，28,514 格两侧均空白。

## NASA GISTEMP

Use the two CSV members from NASA's historical ZIP. For year 1880, the January estimate changes from `-.46` to `-.29`, both on line 2. Year 2013 is new at line 135. [NASA GISTEMP history](https://data.giss.nasa.gov/gistemp/history/) · [Download historical ZIP](https://data.giss.nasa.gov/gistemp/history/output/loti_used.zip)

```bash
paperproof compare-csv 2012_12_v3_GLB.Tsho2.csv 2015_11_v3_GLB.TsERSSTv4.csv \
  --key Year --metric Jan --metric J-D --tolerance Jan=0.02 --tolerance J-D=0.01 --json
```

## OWID Energy

Download the two revisions as `owid-old.csv` and `owid-new.csv`. For `ASEAN (Ember), 2015`, electricity generation changes from `902.990` to `906.970`, both on line 17. The key `Asia & Oceania (EIA), 1980` is present at old line 1330 and absent from the new file. [Dataset](https://github.com/owid/energy-data) · [Old revision](https://raw.githubusercontent.com/owid/energy-data/e329efb9c8d1a483010b568c422459d3c6a8182c/owid-energy-data.csv) · [New revision](https://raw.githubusercontent.com/owid/energy-data/7138c2f4f9315d564f8caceebe4a44c408439a5a/owid-energy-data.csv)

```bash
paperproof compare-csv owid-old.csv owid-new.csv --key country --key year \
  --metric electricity_generation --metric renewables_share_elec \
  --tolerance electricity_generation=0.05 --tolerance renewables_share_elec=0.1 --json
```

## Johns Hopkins CSSE

Download the dated reports as `jhu-03-22-2020.csv` and `jhu-03-28-2020.csv`. The New York City `Confirmed` values are `9654` at old line 2 and `29776` at new line 2068. Under the deliberate country-only test, the `US` key has 3,178 lines on each side and is excluded from numeric comparison. [Dataset](https://github.com/CSSEGISandData/COVID-19) · [March 22 report](https://raw.githubusercontent.com/CSSEGISandData/COVID-19/4360e50239b4eb6b22f3a1759323748f36752177/csse_covid_19_data/csse_covid_19_daily_reports/03-22-2020.csv) · [March 28 report](https://raw.githubusercontent.com/CSSEGISandData/COVID-19/4360e50239b4eb6b22f3a1759323748f36752177/csse_covid_19_data/csse_covid_19_daily_reports/03-28-2020.csv)

```bash
paperproof compare-csv jhu-03-22-2020.csv jhu-03-28-2020.csv \
  --key Combined_Key --metric Confirmed --metric Deaths --json
paperproof compare-csv jhu-03-22-2020.csv jhu-03-28-2020.csv \
  --key Country_Region --metric Confirmed --metric Deaths --json
```

## Input SHA-256 · 输入文件校验

```text
d6b568d5d0c4bb8ee3122e50fef54985a4a6253e784d7a788ce34e6f073967c2  2012_12_v3_GLB.Tsho2.csv
b0733ea13aaa714a17e3e90b843bdcbc5565495558b87c8f4470f1ac0753b931  2015_11_v3_GLB.TsERSSTv4.csv
28c0f004eca9058dd5475ede18181e5e800e25e3c20b43ef26822bd7d14ca9b6  owid-old.csv
dd2a16d4f2b7fc061d852d072104b61a1a819d5fb5b98cd268902e91510e8c30  owid-new.csv
ffda8de28815b407b58a0684ceb28ed7a6dfbc4addc91456834baabd8f56621a  jhu-03-22-2020.csv
740afe3d931cbfe819b9fa87ccc7a813849d6a7b47e2ecd6a4ab3b5d22edb0aa  jhu-03-28-2020.csv
```
