"""Verify linked claims in pinned public PDFs against hand-checked locations."""

import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.request import urlretrieve


INPUTS = {
    "efficientnet": ("https://proceedings.mlr.press/v97/tan19a/tan19a.pdf",
                     "f82da3f7dfb827fe701fae2088f3653e17cb3216ef61111be1167f01dcc92137"),
    "efficientnetv2": ("https://proceedings.mlr.press/v139/tan21a/tan21a.pdf",
                       "2e6a1873cbd039dac943638c418a21f8a4a3e7ca25db9cdd0362be735c484b88"),
    "aacl-227": ("https://aclanthology.org/2026.aacl-long.227.pdf",
                 "cdaaa2a7d22370cbfcf507d5ea4bee7bda46704acec63c2a9be39fad1e4aa424"),
    "braid-journal": ("https://chentaolue.github.io/pub-papers/tse21_api.pdf",
                      "dbe413c6427ceb050312ef22340795b8cd3a4f09759d370bed64aaa89f6a4304"),
}


def anchor(page, before, after, within=None):
    found = {"page": page, "before": before, "after": after}
    if within:
        found["within"] = within
    return found


def table(number, row, column):
    return {"table": number, "row": row, "column": column}


def mention(role, target, **details):
    return {"role": role, "target": target, **details}


def pair(label, left, right, **options):
    return {"id": label, "left": left, "right": right, "confirmed": True, **options}


def samples():
    top1 = mention("abstract", anchor(1, "state-of-the-art", "top-1 /", [70, 410, 286, 451]))
    top5 = mention("abstract", anchor(1, "top-1 /", "top-5 accuracy"))
    caption = mention("figure_caption", anchor(1, "new state-of-the-art", "top-1 accuracy but"))
    score1 = mention("table", table("2", "EfficientNet-B7", "Top-1 Acc."))
    score5 = mention("table", table("2", "EfficientNet-B7", "Top-5 Acc."))
    top5_body = mention("body", anchor(7, "top1 /", "top-5 accuracy"))

    v2_abs = mention("abstract", anchor(1, "cientNetV2 achieves", "top-1 accuracy"))
    v2_body = mention("body", anchor(2, "EfficientNetV2 achieves", "top-1 accuracy"))
    v2_table = mention("table", {"page": 7, "bbox": [306, 497, 329, 506]})

    auc_abstract = mention("abstract", anchor(1, "pooled (gap", "AUC)"))
    auc_body = mention("body", anchor(5, "a gap of", "(Table 3)"))
    size_main = {"page": 2, "bbox": [513, 112.5, 526, 120.5]}
    size_supp = table("D2", "Qwen3-8B MBPP-test", "N")
    samples_left = mention("table", size_main, denominator=size_main)
    samples_right = mention("table", size_supp, denominator=size_supp)

    relative = mention("body", anchor(9, "baselines by", ", 1.68%"),
                       basis={"page": 9, "quote": "relative improvements", "within": [46, 652, 304, 667]})
    relative_table = mention("table", anchor(9, "Rel. Imp.", "1.68%"),
                             basis={"page": 9, "quote": "Rel. Imp.", "within": [369, 132, 411, 141]})
    absolute_table = mention("table", anchor(9, "Abs. Imp.", "1.11%"),
                             basis={"page": 9, "quote": "Abs. Imp.", "within": [369, 123, 411, 132]})

    return {
        "efficientnet": [
            (pair("B7 top-1 / abstract to caption", top1, caption), (1, "84.4"), (1, "84.4"), {}),
            (pair("B7 top-1 / abstract to table", top1, score1), (1, "84.4"), (6, "84.4"), {}),
            (pair("B7 top-5 / abstract to table", top5, score5), (1, "97.1"), (6, "97.1"), {}),
            (pair("B7 top-5 / body to table", top5_body, score5), (7, "97.1"), (6, "97.1"), {}),
            (pair("Control / top-1 linked to top-5", top1, score5), (1, "84.4"), (6, "97.1"), {"value": "mismatch"}),
            (pair("Unconfirmed / candidate top-1 link", top1, score1, confirmed=False), (1, "84.4"), (6, "84.4"),
             {"value": "needs_review", "unit": "needs_review"}),
        ],
        "efficientnetv2": [
            (pair("ImageNet21k top-1 / abstract to body", v2_abs, v2_body), (1, "87.3"), (2, "87.3"), {}),
            (pair("ImageNet21k top-1 / abstract to table", v2_abs, v2_table), (1, "87.3"), (7, "87.3"), {}),
        ],
        "aacl-227": [
            (pair("Pooled AUC gap / abstract to body", auc_abstract, auc_body), (1, "0.075"), (5, "0.075"), {}),
            (pair("MBPP-test size / main to appendix", samples_left, samples_right, compare=["denominator"]),
             (2, "257"), (17, "257"), {}),
            (pair("Control / wrong dataset denominator", samples_left,
                  {**samples_right, "denominator": table("D2", "Qwen3-8B MATH-500", "N")},
                  compare=["denominator"]), (2, "257"), (17, "257"), {"denominator": "mismatch"}),
        ],
        "braid-journal": [
            (pair("BIKER Hit@1 / relative improvement", relative, relative_table, compare=["value", "unit", "basis"]),
             (9, "4.02"), (9, "4.02"), {}),
            (pair("Control / relative linked to absolute", relative, absolute_table, compare=["value", "unit", "basis"]),
             (9, "4.02"), (9, "1.70"), {"value": "needs_review", "basis": "mismatch"}),
            (pair("Ambiguous / repeated relative cue", relative,
                  {**relative_table, "basis": {"page": 9, "quote": "Rel. Imp."}},
                  compare=["value", "unit", "basis"]), (9, "4.02"), (9, "4.02"),
             {"value": "needs_review", "basis": "needs_review"}),
        ],
    }


def run_case(work, name, gold):
    url, digest = INPUTS[name]
    pdf = work / f"{name}.pdf"
    if not pdf.is_file():
        urlretrieve(url, pdf)
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != digest:
        raise SystemExit(f"Input hash differs: {pdf}")
    rules = work / f"{name}.json"
    rules.write_text(json.dumps({"checks": [entry[0] for entry in gold]}, indent=2) + "\n", encoding="utf-8")
    result = json.loads(subprocess.check_output(
        ["paperproof", "check-consistency", str(pdf), str(rules), "--json", "-o", str(work / name)]))
    for claim, (rule, left, right, wanted) in zip(result["checks"], gold, strict=True):
        for side, (page, value) in (("left", left), ("right", right)):
            evidence = claim[side]["value"]
            assert evidence and evidence["page"] == page and Decimal(evidence["value"]) == Decimal(value), (rule, claim)
        states = {item["dimension"]: item["status"] for item in claim["comparisons"]}
        expected = {dim: wanted.get(dim, "match") for dim in rule.get("compare", ("value", "unit"))}
        assert states == expected, (rule, claim)
        if rule["id"] == "MBPP-test size / main to appendix":
            assert [(claim[s]["denominator"]["page"], claim[s]["denominator"]["value"]) for s in ("left", "right")] == [
                (2, "257"), (17, "257")]
        if rule["id"] == "Control / wrong dataset denominator":
            assert Decimal(claim["right"]["denominator"]["value"]) == 500
        if rule["id"] == "BIKER Hit@1 / relative improvement":
            assert [(claim[s]["basis"]["page"], claim[s]["basis"]["value"]) for s in ("left", "right")] == [
                (9, "relative_change"), (9, "relative_change")]
        if rule["id"] == "Control / relative linked to absolute":
            assert claim["right"]["basis"]["value"] == "percentage_points"
        if rule["id"] == "Ambiguous / repeated relative cue":
            assert claim["right"]["basis_issue"] == "ambiguous_anchor"
    print(name, result["metrics"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="directory for the downloaded PDFs, links and reports")
    work = parser.parse_args().work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    for name, cases in samples().items():
        run_case(work, name, cases)


if __name__ == "__main__":
    main()
