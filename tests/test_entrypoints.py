"""Smoke-test an installed package from outside the source checkout."""

import asyncio
import importlib.util
from importlib.metadata import distribution
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

DEMO = Path(distribution("paperproof-cli").locate_file("paperproof/demo"))
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def blank_pdf(path):
    objects = (b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 500] /Resources << >> >>")
    write_pdf(path, objects)


def write_pdf(path, objects):
    document = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(document))
        document.extend(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = len(document)
    document.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        document.extend(f"{offset:010d} 00000 n \n".encode())
    document.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(document)


def claims_fixture(path, pages=None):
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [4 0 R 6 0 R] /Count 2 >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    standard = (
        ["Abstract", "Accuracy was 66% on the test set.", "Power was 18 mW at steady state.",
         "Sample included 100 cases before exclusion.", "Absolute improvement was 6% over baseline.",
         "Ambiguous score was 66% on the test."],
        ["Figure 1 caption", "Accuracy was 65% on the test set.", "Power was 18 MW at steady state.",
         "Sample included 90 cases before exclusion.", "Relative improvement was 6% over baseline.",
         "Ambiguous score was 65% on the test.", "Ambiguous score was 66% on the test.",
         "Accuracy was about 65% on a second set."],
    )
    for page in pages or standard:
        content_number = len(objects) + 2
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 500] /Contents {content_number} 0 R "
                       "/Resources << /Font << /F1 3 0 R >> >> >>".encode())
        stream = "\n".join(["BT /F1 12 Tf 16 TL 36 460 Td", *[f"({line}) Tj T*" for line in page], "ET"]).encode()
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    write_pdf(path, objects)


def discovery_fixture(path):
    claims_fixture(path, (
        ["Abstract", "Model-X7 top-1 accuracy was 66.1% on ImageNet.", "Model-X8 top-1 accuracy was 65.1% on ImageNet."],
        ["1. Introduction", "Model-X7 top-1 accuracy was 65.1% on ImageNet.",
         "Figure 1. Model-X7 top-1 accuracy was 66.1% on ImageNet."],
    ))


def positioned_fixture(path, stream):
    stream = stream.encode()
    write_pdf(path, (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 500] /Contents 5 0 R /Resources << /Font << /F1 3 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream",
    ))


def count_discovery_fixture(path):
    positioned_fixture(path, """0.8 w
42 287 m 352 287 l S
42 261 m 352 261 l S
42 221 m 352 221 l S
BT /F1 10 Tf
1 0 0 1 44 430 Tm (1. Introduction) Tj
1 0 0 1 44 407 Tm (The GSM8K training set contains 7,474 examples.) Tj
1 0 0 1 44 391 Tm (GSM8K has 1319 test examples.) Tj
1 0 0 1 44 375 Tm (We randomly sample 500 training examples from GSM8K.) Tj
1 0 0 1 44 359 Tm (GSM8K Cluster 5 test, benefits, and other words.) Tj
1 0 0 1 44 337 Tm (Table 1. Dataset splits and example counts.) Tj
1 0 0 1 48 273 Tm (Dataset) Tj
1 0 0 1 203 273 Tm (Train) Tj
1 0 0 1 294 273 Tm (Test) Tj
1 0 0 1 48 246 Tm (GSM8K) Tj
1 0 0 1 203 246 Tm (7473) Tj
1 0 0 1 294 246 Tm (7474) Tj
1 0 0 1 48 230 Tm (DemoQA) Tj
1 0 0 1 203 230 Tm (1000) Tj
1 0 0 1 294 230 Tm (200) Tj
ET
""")


def claim_pairs():
    def at(page, before, after):
        return {"page": page, "before": before, "after": after}

    def side(page, before, after, **details):
        return {"role": "abstract" if page == 1 else "figure_caption", "target": at(page, before, after), **details}

    accuracy_a = side(1, "Accuracy was", "on the test set")
    accuracy_b = side(2, "Accuracy was", "on the test set")
    return [
        {"id": "numeric", "confirmed": True, "left": accuracy_a, "right": accuracy_b},
        {"id": "unit", "confirmed": True, "left": side(1, "Power was", "at steady state"),
         "right": side(2, "Power was", "at steady state")},
        {"id": "denominator", "confirmed": True, "compare": ["value", "denominator"],
         "left": {**accuracy_a, "denominator": at(1, "Sample included", "cases")},
         "right": {**accuracy_b, "denominator": at(2, "Sample included", "cases")}},
        {"id": "basis", "confirmed": True, "compare": ["value", "unit", "basis"],
         "left": side(1, "Absolute improvement was", "over baseline", basis={"page": 1, "quote": "Absolute improvement"}),
         "right": side(2, "Relative improvement was", "over baseline", basis={"page": 2, "quote": "Relative improvement"})},
        {"id": "ambiguous", "confirmed": True, "left": accuracy_a,
         "right": side(2, "Ambiguous score was", "on the test")},
        {"id": "unconfirmed", "left": accuracy_a, "right": accuracy_b},
        {"id": "approximate", "confirmed": True, "left": accuracy_a, "right": side(2, "Accuracy was about", "on a second set")},
    ]


class InstalledCLI(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "paperproof", *map(str, args)],
                              cwd=self.root, capture_output=True, text=True, check=False, timeout=30)

    def test_demo_writes_only_std_out_in_json_mode(self):
        result = self.cli("--demo", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        evidence = json.loads(result.stdout)
        self.assertEqual(evidence["status"], "changes_found")
        self.assertFalse(evidence["review_required"])
        self.assertEqual({tuple(item["kinds"]) for item in evidence["findings"]},
                         {("number",), ("unit",), ("sign",)})
        self.assertTrue(all((item["old"]["page"], item["new"]["page"]) == (1, 2)
                            for item in evidence["findings"]))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_report_opens_relative_originals_with_spaces_and_symbols(self):
        author, proof = (self.root / name for name in ("a #.pdf", "校样 #.pdf"))
        shutil.copyfile(DEMO / "author.pdf", author)
        shutil.copyfile(DEMO / "proof.pdf", proof)
        output = self.root / "sample report"
        done = self.cli("--json", author, proof, "-o", output)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), json.loads((output / "findings.json").read_text(encoding="utf-8")))
        report = (output / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="../a%20%23.pdf#page=1"', report)
        self.assertIn('href="../%E6%A0%A1%E6%A0%B7%20%23.pdf#page=2"', report)
        self.assertTrue((output / "pages" / "new-2.png").is_file())

    def test_no_coverage_and_invalid_pdf_do_not_mean_no_change(self):
        blank = self.root / "blank.pdf"
        blank_pdf(blank)
        same = DEMO / "author.pdf"
        clean = self.cli("--json", same, same)
        uncovered = self.cli("--json", blank, blank)
        bad_pdf = self.root / "broken.pdf"
        bad_pdf.write_bytes(b"This is not a PDF.")
        failed = self.cli("--json", bad_pdf, same)
        missing = self.cli("--json", "missing.pdf", same)
        self.assertEqual([item.returncode for item in (clean, uncovered, failed, missing)], [0, 0, 2, 2])
        self.assertEqual(json.loads(clean.stdout)["status"], "no_changes_in_scope")
        self.assertEqual(json.loads(uncovered.stdout)["status"], "no_coverage")
        self.assertTrue(json.loads(uncovered.stdout)["review_required"])
        self.assertEqual(json.loads(failed.stdout)["error"]["code"], "invalid_pdf")
        self.assertEqual(json.loads(missing.stdout)["error"]["code"], "input_not_found")

    def test_check_data_reports_coordinates_kinds_and_unchecked_cells(self):
        evidence = self.root / "results.csv"
        evidence.write_text("table,row,column,value,unit,tolerance\n"
                            "S1,East,Rate,0.00120,,\n"
                            "S1,West,Offset,-0.6,,2\n"
                            "S1,North,Power,18,mW,\n"
                            "S1,South,Rate,0.0026599,,0.000001\n"
                            "S1,Central,Rate,0.00100,,\n", encoding="utf-8-sig")
        output = self.root / "audit report"
        done = self.cli("check-data", DEMO / "proof.pdf", evidence, "--json", "-o", output)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(result["mode"], "pdf_vs_csv")
        self.assertEqual(result["status"], "mismatches_found")
        self.assertTrue(result["review_required"])
        self.assertEqual(result["metrics"], {"requested": 5, "matched": 1, "mismatched": 3, "unchecked": 1})
        self.assertEqual([row["kinds"] for row in result["checks"]], [["number"], ["sign"], ["unit"], [], []])
        self.assertEqual([row["csv"]["line"] for row in result["checks"]], [2, 3, 4, 5, 6])
        self.assertEqual(result["checks"][0]["pdf"]["page"], 2)
        self.assertIsNone(result["checks"][-1]["pdf"])
        report = (output / "index.html").read_text(encoding="utf-8")
        self.assertIn("proof.pdf#page=2", report)
        self.assertIn("CSV · 第 2 行", report)

    def test_data_template_left_blank_yields_no_coverage_and_duplicate_is_error(self):
        source = DEMO / "proof.pdf"
        template = self.cli("data-template", source, "--table", "S1")
        self.assertEqual(template.returncode, 0, template.stderr)
        lines = template.stdout.splitlines()
        self.assertEqual(len(lines), 13)
        self.assertTrue(all(line.endswith(",,,") for line in lines[1:]))
        evidence = self.root / "template.csv"
        evidence.write_text(template.stdout, encoding="utf-8")
        unknown = self.cli("check-data", source, evidence, "--json")
        self.assertEqual(unknown.returncode, 0, unknown.stderr)
        self.assertEqual(json.loads(unknown.stdout)["status"], "no_coverage")
        evidence.write_text(template.stdout + lines[1] + "\n", encoding="utf-8")
        invalid = self.cli("check-data", source, evidence, "--json")
        self.assertEqual(invalid.returncode, 2, invalid.stderr)
        self.assertEqual(json.loads(invalid.stdout)["error"]["code"], "invalid_csv")

    def test_keyed_csv_diff_keeps_source_lines_and_isolates_ambiguous_keys(self):
        old, new = self.root / "old.csv", self.root / "new.csv"
        old.write_text(
            'group,id,score,weight\nx,01,0.3,100000000000000000000000000001\n'
            'x,1,3,3\nx,"a\nb",1,2\nx,repeat,1,2\nx,repeat,2,3\n'
            'x,removed,4,5\nx,,6,7\nx,blank,,2\n', encoding="utf-8-sig")
        new.write_text(
            'id,weight,score,group\n1,3,3,x\n01,100000000000000000000000000002,0.4,x\n'
            '"a\nb",2,2,x\nnew,8,9,x\nblank,typo,5,x\n', encoding="utf-8")
        args = ("compare-csv", old, new, "--key", "group", "--key", "id",
                "--metric", "score", "--metric", "weight", "--tolerance", "score=0.1", "--json")
        output = self.root / "report"
        done = self.cli(*args, "-o", output)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertTrue(result["review_required"])
        self.assertEqual(result["status"], "changes_found")
        self.assertEqual(result["metrics"], {
            "old_rows": 8, "new_rows": 5, "matched_keys": 4, "row_added": 1, "row_removed": 1,
            "duplicate_key": 1, "missing_key": 1, "numeric_changed": 2, "value_added": 1,
            "value_removed": 0, "unreadable_metric": 1, "both_missing": 0, "within_tolerance": 1,
            "equal": 3, "numeric_compared": 6,
        })
        findings = {(entry["kind"], entry["key"]["id"]): entry for entry in result["findings"]}
        self.assertEqual(findings["duplicate_key", "repeat"]["old_lines"], [6, 7])
        self.assertEqual(findings["numeric_changed", "a\nb"]["old_lines"], [4])
        self.assertEqual(findings["numeric_changed", "01"]["new_lines"], [3])
        self.assertEqual(findings["numeric_changed", "01"]["delta"], "1")
        self.assertEqual(result, json.loads((output / "findings.json").read_text(encoding="utf-8")))
        self.assertIn("旧文件行号 6, 7", (output / "index.html").read_text(encoding="utf-8"))
        capped = json.loads(self.cli(*args, "--limit", "2").stdout)
        self.assertEqual(capped["metrics"], result["metrics"])
        self.assertEqual(capped["findings_total"], 8)
        self.assertEqual(capped["findings_omitted"], 6)

    def test_keyed_csv_diff_distinguishes_reordering_errors_and_no_coverage(self):
        old, new = self.root / "old.csv", self.root / "new.csv"
        old.write_text("id,value\na,1\nb,2\n", encoding="utf-8")
        new.write_text("value,id\n2.0,b\n1.0,a\n", encoding="utf-8")
        args = ("compare-csv", old, new, "--key", "id", "--metric", "value", "--json")
        clean = json.loads(self.cli(*args).stdout)
        self.assertEqual((clean["status"], clean["review_required"]), ("no_changes_in_scope", False))
        new.write_text("id,value\n", encoding="utf-8")
        removed = json.loads(self.cli(*args).stdout)
        self.assertEqual(removed["metrics"]["row_removed"], 2)
        self.assertTrue(removed["review_required"])
        self.assertEqual(json.loads(self.cli(*args, "--tolerance", "value=-0.1").stdout)["error"]["code"],
                         "invalid_config")
        new.write_text("id,missing\na,1\n", encoding="utf-8")
        invalid = self.cli(*args)
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(json.loads(invalid.stdout)["error"]["code"], "missing_columns")
        old.write_text("id,value\na,\n", encoding="utf-8")
        new.write_text("id,value\na,\n", encoding="utf-8")
        uncovered = json.loads(self.cli(*args).stdout)
        self.assertEqual((uncovered["status"], uncovered["review_required"]), ("no_coverage", True))

    def test_stats_check_separates_percent_points_and_relative_change(self):
        output = self.root / "stats"
        proof = self.root / "paper #.pdf"
        shutil.copyfile(DEMO / "proof.pdf", proof)
        finish = self.cli("check-stats", proof, EXAMPLES / "stats-data.csv", EXAMPLES / "stats-rules.json",
                          "--json", "-o", output)
        self.assertEqual(finish.returncode, 0, finish.stderr)
        result = json.loads(finish.stdout)
        self.assertEqual(result["metrics"], {"requested": 3, "matched": 2, "mismatched": 1, "unchecked": 0})
        items = result["checks"]
        self.assertEqual([(c["calculation"]["rounded"], c["calculation"]["unit"], c["status"]) for c in items],
                         [("0.6", "%", "match"), ("0.1", "pp", "match"), ("0.2", "%", "mismatch")])
        self.assertEqual([c["pdf"]["page"] for c in items], [2, 2, 2])
        self.assertEqual([[s["lines"] for s in c["sources"]] for c in items], [[[4]], [[3], [2]], [[3], [2]]])
        report = (output / "index.html").read_text(encoding="utf-8")
        self.assertIn("paper%20%23.pdf#page=2", report)
        self.assertIn("stats-data.csv · 行 3", report)
        self.assertIn("基线 · stats-data.csv · 行 2", report)

    def test_stats_check_half_up_and_unresolved_sources(self):
        def ref(row):
            return {"key": [row], "numerator": "hits", "denominator": "total"}

        def check(row, current, baseline, operation="percentage_points"):
            return {"target": {"table": "S1", "row": row, "column": "Offset"}, "operation": operation,
                    "current": ref(current), "baseline": ref(baseline), "decimals": 1}

        data, rules = self.root / "data.csv", self.root / "rules.json"
        data.write_text("run,hits,total\nbase,1000,10000\ncurrent,965,10000\n"
                        "zero,0,100\ninvalid,2,0\nrepeated,2,10\nrepeated,2,10\n", encoding="utf-8")
        entries = [check("East", "current", "base"),
                   check("North", "current", "zero", "relative_change"),
                   check("West", "invalid", "base"), check("South", "repeated", "base")]
        config = {"key_columns": ["run"], "checks": entries}
        rules.write_text(json.dumps(config), encoding="utf-8")
        args = ("check-stats", DEMO / "proof.pdf", data, rules, "--json")
        done = self.cli(*args)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertTrue(result["review_required"])
        self.assertEqual(result["status"], "partial_coverage")
        self.assertEqual(result["checks"][0]["calculation"]["rounded"], "-0.4")
        self.assertEqual([item["issues"] for item in result["checks"]],
                         [[], ["zero_baseline"], ["invalid_ratio"], ["duplicate_source_key"]])
        self.assertEqual(result["checks"][-1]["sources"][0]["lines"], [6, 7])
        entries[0]["target"]["column"] = "Power"
        rules.write_text(json.dumps(config), encoding="utf-8")
        unit = json.loads(self.cli(*args).stdout)
        self.assertEqual(unit["checks"][0]["kinds"], ["unit"])
        entries[0]["decimals"] = True
        rules.write_text(json.dumps(config), encoding="utf-8")
        invalid = self.cli(*args)
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(json.loads(invalid.stdout)["error"]["code"], "invalid_rules")

    def test_consistency_checks_each_dimension_and_withholds_ambiguous_results(self):
        pdf, links = self.root / "claims #.pdf", self.root / "links.json"
        claims_fixture(pdf)
        links.write_text(json.dumps({"checks": claim_pairs()}), encoding="utf-8")
        output = self.root / "report"
        done = self.cli("check-consistency", pdf, links, "--json", "-o", output)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(result["metrics"], {"requested": 7, "matched": 0, "mismatched": 4, "unchecked": 3})
        self.assertTrue(result["review_required"])
        indexed = {pair["id"]: pair for pair in result["checks"]}
        for dimension in ("unit", "denominator", "basis"):
            states = {item["dimension"]: item["status"] for item in indexed[dimension]["comparisons"]}
            self.assertEqual(states[dimension], "mismatch")
            self.assertEqual(states["value"], "needs_review")
        self.assertEqual(indexed["denominator"]["right"]["denominator"]["value"], "90")
        self.assertEqual(indexed["basis"]["right"]["basis"]["value"], "relative_change")
        self.assertEqual(indexed["ambiguous"]["right"]["value_issue"], "ambiguous_anchor")
        self.assertEqual(indexed["unconfirmed"]["comparisons"][0]["reason"], "association_unconfirmed")
        self.assertEqual(indexed["approximate"]["right"]["value_issue"], "qualified_value")
        for name in ("numeric", "unit", "denominator", "basis", "unconfirmed"):
            self.assertEqual([indexed[name][side]["value"]["page"] for side in ("left", "right")], [1, 2])
        report = (output / "index.html").read_text(encoding="utf-8")
        self.assertIn("claims%20%23.pdf#page=1", report)
        self.assertIn("claims%20%23.pdf#page=2", report)
        found = json.loads(self.cli("find-mentions", pdf, "Ambiguous score", "--page", "2", "--limit", "1", "--json").stdout)
        self.assertEqual((found["matches_total"], found["matches_omitted"]), (2, 1))

    def test_discovery_links_different_values_and_checks_only_selected_ids(self):
        source = self.root / "discovery #.pdf"
        discovery_fixture(source)
        report = self.root / "candidates"
        done = self.cli("discover-links", source, "--json", "-o", report)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertTrue(result["review_required"])
        self.assertEqual(result["candidates_total"], 3)
        self.assertTrue(all(item["evidence"]["shared_model"] == "model-x7" for item in result["candidates"]))
        hit = next(item for item in result["candidates"] if (item["left"]["role"], item["right"]["role"]) ==
                   ("abstract", "body"))
        self.assertEqual([hit[s]["value"]["value"] for s in ("left", "right")], ["66.1", "65.1"])
        self.assertEqual([hit[s]["value"]["page"] for s in ("left", "right")], [1, 2])
        html = (report / "index.html").read_text(encoding="utf-8")
        self.assertIn("discovery%20%23.pdf#page=1", html)
        self.assertIn("discovery%20%23.pdf#page=2", html)
        selected = self.root / "paperproof-selection.json"
        review = {"mode": "paperproof_candidate_review", "schema_version": 1, "pdf_sha256": result["pdf_sha256"],
                  "candidate_ids": [hit["id"]]}
        selected.write_text(json.dumps(review), encoding="utf-8")
        checked = self.cli("check-candidates", source, selected, "--json")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        evidence = json.loads(checked.stdout)
        self.assertEqual(evidence["candidate_ids"], [hit["id"]])
        self.assertEqual(evidence["metrics"], {"requested": 1, "matched": 0, "mismatched": 1, "unchecked": 0})
        unknown = self.cli("check-candidates", source, "--id", "0" * 20, "--json")
        self.assertEqual(json.loads(unknown.stdout)["error"]["code"], "unknown_candidate")
        with source.open("ab") as stream:
            stream.write(b"\n")
        changed = self.cli("check-candidates", source, selected, "--json")
        self.assertEqual(json.loads(changed.stdout)["error"]["code"], "pdf_changed")

    def test_discovery_keeps_variant_options_exclusive_and_excludes_other_training(self):
        source = self.root / "pretraining.pdf"
        claims_fixture(source, (
            ["Abstract", "Pretrained on ImageNet21k, NetV2 achieved 81.1% top-1 on ImageNet."],
            ["1. Introduction",
             "Pretrained on ImageNet21k, NetV2-S achieved 80.1% top-1 on ImageNet.",
             "Pretrained on ImageNet21k, NetV2-XL achieved 81.2% top-1 on ImageNet.",
             "Pretrained on ImageNet1k, NetV2-L achieved 81.1% top-1 on ImageNet."],
        ))
        done = self.cli("discover-links", source, "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(result["candidates"], [])
        self.assertEqual(result["scope_groups_total"], 1)
        options = result["scope_groups"][0]["options"]
        self.assertEqual({option["right"]["model"] for option in options}, {"netv2-s", "netv2-xl"})
        self.assertEqual({option["right"]["pretraining"] for option in options}, {"imagenet21k"})
        args = [argument for option in options for argument in ("--id", option["id"])]
        rejected = self.cli("check-candidates", source, *args, "--json")
        self.assertEqual(json.loads(rejected.stdout)["error"]["code"], "conflicting_scope_selection")
        checked = self.cli("check-candidates", source, *args[:2], "--json")
        self.assertEqual(json.loads(checked.stdout)["metrics"]["mismatched"], 1)

    def test_discovery_uses_explicit_split_for_prose_sample_counts(self):
        source = self.root / "split-counts.pdf"
        count_discovery_fixture(source)
        done = self.cli("discover-links", source, "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        candidates = json.loads(done.stdout)["candidates"]
        self.assertEqual(len(candidates), 2)
        train = next(c for c in candidates if c["evidence"]["shared_terms"] == ["train"])
        self.assertEqual([train[side]["value"]["value"] for side in ("left", "right")], ["7474", "7473"])
        self.assertEqual(train["compare"], ["denominator"])
        self.assertEqual(train["status"], "needs_review")
        result = self.cli("check-candidates", source, "--id", train["id"], "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        check = json.loads(result.stdout)["checks"][0]
        self.assertEqual(check["comparisons"][0]["status"], "mismatch")
        self.assertNotEqual(check["left"]["denominator"]["bbox"], check["right"]["denominator"]["bbox"])

    def test_caption_count_selects_constructed_split_even_when_test_value_matches(self):
        source = self.root / "caption-split.pdf"
        positioned_fixture(source, """0.8 w
42 317 m 352 317 l S
42 291 m 352 291 l S
42 215 m 352 215 l S
BT /F1 9 Tf
1 0 0 1 46 305 Tm (Dataset) Tj
1 0 0 1 202 305 Tm (Split) Tj
1 0 0 1 291 305 Tm (# Data) Tj
1 0 0 1 46 280 Tm (DemoQA) Tj
1 0 0 1 202 280 Tm (Train) Tj
1 0 0 1 301 280 Tm (1000) Tj
1 0 0 1 202 264 Tm (Validation) Tj
1 0 0 1 301 264 Tm (399) Tj
1 0 0 1 202 248 Tm (Test) Tj
1 0 0 1 301 248 Tm (400) Tj
1 0 0 1 46 231 Tm (OtherQA) Tj
1 0 0 1 202 231 Tm (Validation) Tj
1 0 0 1 301 231 Tm (400) Tj
1 0 0 1 45 203 Tm (Table 1. Statistics for the datasets.) Tj
1 0 0 1 45 191 Tm (In DemoQA we randomly select 400 training examples) Tj
1 0 0 1 45 179 Tm (to construct the validation set.) Tj
ET
""")
        result = self.cli("discover-links", source, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        hit, = json.loads(result.stdout)["candidates"]
        self.assertEqual(hit["left"]["role"], "table_caption")
        self.assertEqual(hit["right"]["split"], "validation")
        self.assertEqual(hit["right"]["value"]["value"], "399")
        checked = self.cli("check-candidates", source, "--id", hit["id"], "--json")
        self.assertEqual(json.loads(checked.stdout)["checks"][0]["comparisons"][0]["status"], "mismatch")

    def test_discovery_does_not_pair_multiscale_claim_with_same_single_scale_number(self):
        source = self.root / "scales.pdf"
        layout = """0.8 w
42 323 m 352 323 l S
42 288 m 352 288 l S
42 244 m 352 244 l S
BT /F1 9 Tf
1 0 0 1 46 430 Tm (1. Introduction) Tj
1 0 0 1 46 407 Tm (Model-X7 achieves a multi-scale mIoU of 62.5 on ADE20K.) Tj
1 0 0 1 46 344 Tm (Table 1. Semantic segmentation on ADE20K.) Tj
1 0 0 1 49 306 Tm (Model) Tj
1 0 0 1 145 306 Tm (Params) Tj
1 0 0 1 211 310 Tm (mIoU) Tj
1 0 0 1 294 310 Tm (mIoU) Tj
1 0 0 1 214 299 Tm (SS) Tj
1 0 0 1 297 299 Tm (MS) Tj
1 0 0 1 49 269 Tm (Model-X7) Tj
1 0 0 1 145 269 Tm (29M) Tj
1 0 0 1 213 269 Tm (62.5) Tj
1 0 0 1 296 269 Tm (62.9) Tj
ET
"""
        standalone = layout.replace("294 310 Tm (mIoU)", "294 310 Tm (+MS)").replace(
            "1 0 0 1 214 299 Tm (SS) Tj\n1 0 0 1 297 299 Tm (MS) Tj\n", "")
        for name, contents in (("stacked", layout), ("standalone scale", standalone)):
            with self.subTest(name=name):
                positioned_fixture(source, contents)
                discovered = self.cli("discover-links", source, "--json")
                self.assertEqual(discovered.returncode, 0, discovered.stderr)
                result = json.loads(discovered.stdout)
                hit, = result["candidates"]
                self.assertEqual(result["scope_groups"], [])
                self.assertEqual(hit["evidence"]["shared_evaluation_scale"], "multi-scale")
                self.assertEqual(hit["right"]["value"]["value"], "62.9")
                checked = self.cli("check-candidates", source, "--id", hit["id"], "--json")
                self.assertEqual(json.loads(checked.stdout)["metrics"]["mismatched"], 1)

    def test_discovery_uses_class_order_instead_of_equal_numeric_scores(self):
        source = self.root / "classes.pdf"
        positioned_fixture(source, """0.8 w
42 328 m 352 328 l S
42 288 m 352 288 l S
42 243 m 352 243 l S
BT /F1 9 Tf
1 0 0 1 46 452 Tm (1. Introduction) Tj
1 0 0 1 46 426 Tm (On PASCAL-Context we evaluate 59 classes and 60 classes.) Tj
1 0 0 1 46 412 Tm (Model-X7 reaches mIoU 59.3% and 58.6% respectively.) Tj
1 0 0 1 46 354 Tm (Table 1. Semantic segmentation on PASCAL-Context.) Tj
1 0 0 1 49 307 Tm (Model) Tj
1 0 0 1 145 307 Tm (Params) Tj
1 0 0 1 202 307 Tm (mIoU59) Tj
1 0 0 1 292 307 Tm (mIoU60) Tj
1 0 0 1 49 266 Tm (Model-X7) Tj
1 0 0 1 145 266 Tm (29M) Tj
1 0 0 1 207 266 Tm (65.3) Tj
1 0 0 1 297 266 Tm (59.3) Tj
ET
""")
        discovered = self.cli("discover-links", source, "--json")
        self.assertEqual(discovered.returncode, 0, discovered.stderr)
        result = json.loads(discovered.stdout)
        self.assertEqual(result["scope_groups"], [])
        self.assertEqual({(c["evidence"]["shared_class_count"], c["left"]["value"]["value"], c["right"]["value"]["value"])
                          for c in result["candidates"]}, {(59, "59.3", "65.3"), (60, "58.6", "59.3")})

    def test_discovery_keeps_steps_and_scales_separate(self):
        source = self.root / "steps.pdf"
        positioned_fixture(source, """0.8 w
42 328 m 352 328 l S
42 288 m 352 288 l S
42 234 m 352 234 l S
BT /F1 9 Tf
1 0 0 1 46 452 Tm (1. Introduction) Tj
1 0 0 1 46 426 Tm (Masker with Model-X7 achieves 61.5 mIoU (step 3) on ADE20K.) Tj
1 0 0 1 46 410 Tm (Masker with Model-X7 yields a multi-scale mIoU of 61.5 (step 3) on ADE20K.) Tj
1 0 0 1 46 354 Tm (Table 1. Semantic segmentation on ADE20K.) Tj
1 0 0 1 49 307 Tm (Method) Tj
1 0 0 1 145 307 Tm (Backbone) Tj
1 0 0 1 211 307 Tm (mIoU) Tj
1 0 0 1 294 307 Tm (+MS) Tj
1 0 0 1 49 267 Tm (Masker (step 1)) Tj
1 0 0 1 145 267 Tm (Model-X7) Tj
1 0 0 1 213 267 Tm (60.2) Tj
1 0 0 1 296 267 Tm (61.5) Tj
1 0 0 1 49 250 Tm (Masker (step 3)) Tj
1 0 0 1 145 250 Tm (Model-X7) Tj
1 0 0 1 213 250 Tm (61.5) Tj
1 0 0 1 296 250 Tm (62.7) Tj
ET
""")
        done = self.cli("discover-links", source, "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        candidate, = result["candidates"]
        self.assertEqual(candidate["right"]["value"]["value"], "62.7")
        self.assertEqual(candidate["evidence"]["shared_inference_steps"], 3)
        group, = result["scope_groups"]
        self.assertEqual({p["right"]["evaluation_scale"] for p in group["options"]}, {"single-scale", "multi-scale"})
        self.assertEqual({p["right"]["inference_steps"] for p in group["options"]}, {3})

    def test_discovery_excludes_gain_lists_from_absolute_miou(self):
        source = self.root / "gains.pdf"
        positioned_fixture(source, """0.8 w
42 320 m 352 320 l S
42 285 m 352 285 l S
42 240 m 352 240 l S
BT /F1 9 Tf
1 0 0 1 46 452 Tm (1. Introduction) Tj
1 0 0 1 46 426 Tm (Model-X7 achieves 38.02% (mIoU59) on PASCAL-Context.) Tj
1 0 0 1 46 412 Tm (On PASCAL-Context it outperforms Model-X8 by 6.29%) Tj
1 0 0 1 46 398 Tm ((mIoU59) and 4.34% (mIoU60).) Tj
1 0 0 1 46 354 Tm (Table 1. Semantic segmentation on PASCAL-Context.) Tj
1 0 0 1 49 303 Tm (Method) Tj
1 0 0 1 145 303 Tm (Params) Tj
1 0 0 1 211 303 Tm (mIoU59) Tj
1 0 0 1 294 303 Tm (mIoU60) Tj
1 0 0 1 49 266 Tm (Model-X7) Tj
1 0 0 1 145 266 Tm (29M) Tj
1 0 0 1 215 266 Tm (38.02) Tj
1 0 0 1 298 266 Tm (35.05) Tj
1 0 0 1 49 250 Tm (Model-X8) Tj
1 0 0 1 145 250 Tm (29M) Tj
1 0 0 1 215 250 Tm (31.73) Tj
1 0 0 1 298 250 Tm (30.71) Tj
ET
""")
        done = self.cli("discover-links", source, "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(result["scope_groups"], [])
        candidate, = result["candidates"]
        self.assertEqual(candidate["left"]["value"]["value"], "38.02")
        self.assertEqual(candidate["evidence"]["shared_class_count"], 59)

    def test_discovery_reads_open_header_and_uses_backbone_order(self):
        source = self.root / "parallel.pdf"
        positioned_fixture(source, """0.8 w
42 316 m 352 316 l S
42 236 m 352 236 l S
BT /F1 8 Tf
1 0 0 1 46 458 Tm (1. Introduction) Tj
1 0 0 1 46 430 Tm (On ADE20K, Model-X7 achieves 62.5% and 50.1% mIoU for single-scale inference) Tj
1 0 0 1 46 418 Tm (on R50 and Swin-T backbones, respectively.) Tj
1 0 0 1 46 375 Tm (Table 1. Semantic segmentation on ADE20K.) Tj
1 0 0 1 49 338 Tm (Method) Tj
1 0 0 1 144 338 Tm (Backbone) Tj
1 0 0 1 211 338 Tm (mIoU) Tj
1 0 0 1 293 338 Tm (mIoU) Tj
1 0 0 1 214 327 Tm (s.s.) Tj
1 0 0 1 295 327 Tm (m.s.) Tj
1 0 0 1 48 295 Tm (Model-X7 (ours)) Tj
1 0 0 1 144 295 Tm (R50) Tj
1 0 0 1 212 295 Tm (50.1) Tj
1 0 0 1 294 295 Tm (62.5) Tj
1 0 0 1 48 273 Tm (Model-X7 (ours)) Tj
1 0 0 1 144 273 Tm (Swin-T) Tj
1 0 0 1 212 273 Tm (62.5) Tj
1 0 0 1 294 273 Tm (64.0) Tj
ET
""")
        done = self.cli("discover-links", source, "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(result["scope_groups"], [])
        self.assertEqual({(c["evidence"]["shared_backbone"], c["evidence"]["shared_evaluation_scale"],
                           c["left"]["value"]["value"], c["right"]["value"]["value"])
                          for c in result["candidates"]},
                         {("r50", "single-scale", "62.5", "50.1"), ("swin-t", "single-scale", "50.1", "62.5")})

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "install the MCP extra")
    def test_mcp_stdio_compare_and_root(self):
        from jsonschema import Draft202012Validator
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def exchange():
            schema = json.loads(self.cli("--schema").stdout)
            Draft202012Validator.check_schema(schema)
            shutil.copyfile(DEMO / "author.pdf", self.root / "author.pdf")
            shutil.copyfile(DEMO / "proof.pdf", self.root / "proof.pdf")
            blank_pdf(self.root / "blank.pdf")
            config = StdioServerParameters(command=sys.executable, cwd=self.root,
                                           args=["-m", "paperproof.mcp_server", "--root", str(self.root)])
            async with stdio_client(config) as (read, write), ClientSession(read, write) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                self.assertEqual({tool.name for tool in tools}, {"compare_pdfs", "check_pdf_data", "compare_csv", "check_stats",
                                                                "find_mentions", "check_consistency",
                                                                "discover_links", "check_candidates"})
                self.assertTrue(all(tool.annotations.readOnlyHint for tool in tools))
                actual = await session.call_tool("compare_pdfs", {"author_pdf": "author.pdf", "proof_pdf": "proof.pdf"})
                uncovered = await session.call_tool("compare_pdfs", {"author_pdf": "blank.pdf", "proof_pdf": "blank.pdf"})
                outside = await session.call_tool("compare_pdfs", {"author_pdf": str(DEMO / "author.pdf"), "proof_pdf": "proof.pdf"})
                missing = await session.call_tool("compare_pdfs", {"author_pdf": "missing.pdf", "proof_pdf": "proof.pdf"})
                evidence = self.root / "results.csv"
                evidence.write_text("table,row,column,value\nS1,East,Rate,0.00120\n", encoding="utf-8")
                data_args = {"paper_pdf": "proof.pdf", "evidence_csv": "results.csv"}
                data = await session.call_tool("check_pdf_data", data_args)
                data_outside = await session.call_tool("check_pdf_data", {**data_args, "evidence_csv": "../results.csv"})
                revised = self.root / "revised.csv"
                revised.write_text("table,row,column,value\nS1,East,Rate,0.00121\nS1,West,Rate,0.00119\n",
                                   encoding="utf-8")
                csv_args = {"old_csv": "results.csv", "new_csv": "revised.csv", "key_columns": ["table", "row", "column"],
                            "metric_columns": ["value"], "tolerances": {"value": "0.00001"}, "limit": 5}
                csv_diff = await session.call_tool("compare_csv", csv_args)
                csv_outside = await session.call_tool("compare_csv", {**csv_args, "old_csv": "../results.csv"})
                for name in ("stats-data.csv", "stats-rules.json"):
                    shutil.copyfile(EXAMPLES / name, self.root / name)
                stats_args = {"paper_pdf": "proof.pdf", "data_csv": "stats-data.csv", "rules_json": "stats-rules.json"}
                stats = await session.call_tool("check_stats", stats_args)
                stats_outside = await session.call_tool("check_stats", {**stats_args, "rules_json": "../stats-rules.json"})
                claims_fixture(self.root / "claims.pdf")
                (self.root / "links.json").write_text(json.dumps({"checks": claim_pairs()}), encoding="utf-8")
                linked_args = {"paper_pdf": "claims.pdf", "links_json": "links.json"}
                linked = await session.call_tool("check_consistency", linked_args)
                links_outside = await session.call_tool("check_consistency", {**linked_args, "links_json": "../links.json"})
                found = await session.call_tool("find_mentions", {"paper_pdf": "claims.pdf", "phrase": "Ambiguous score",
                                                                  "page": 2, "limit": 1})
                discovery_fixture(self.root / "discovery.pdf")
                discovered = await session.call_tool("discover_links", {"paper_pdf": "discovery.pdf"})
                self.assertFalse(discovered.isError, discovered.content)
                selected_id = discovered.structuredContent["candidates"][0]["id"]
                approved = await session.call_tool("check_candidates", {"paper_pdf": "discovery.pdf",
                                                                        "confirmed_ids": [selected_id]})
            self.assertFalse(actual.isError, actual.content)
            self.assertFalse(uncovered.isError, uncovered.content)
            self.assertTrue(outside.isError)
            self.assertTrue(missing.isError)
            self.assertIn("outside_root", outside.content[0].text)
            self.assertIn("input_not_found", missing.content[0].text)
            self.assertTrue(data_outside.isError)
            self.assertFalse(data.isError, data.content)
            for item in (actual, uncovered):
                Draft202012Validator(schema).validate(item.structuredContent)
            expected = json.loads(self.cli("--json", "author.pdf", "proof.pdf").stdout)
            self.assertEqual(actual.structuredContent, expected)
            self.assertEqual(uncovered.structuredContent["status"], "no_coverage")
            data_schema = json.loads(self.cli("check-data", "--schema").stdout)
            Draft202012Validator(data_schema).validate(data.structuredContent)
            actual_data = self.cli("check-data", "proof.pdf", "results.csv", "--json")
            self.assertEqual(data.structuredContent, json.loads(actual_data.stdout))
            self.assertFalse(csv_diff.isError, csv_diff.content)
            self.assertTrue(csv_outside.isError)
            self.assertIn("outside_root", csv_outside.content[0].text)
            csv_schema = json.loads(self.cli("compare-csv", "--schema").stdout)
            Draft202012Validator.check_schema(csv_schema)
            Draft202012Validator(csv_schema).validate(csv_diff.structuredContent)
            cli_csv = self.cli("compare-csv", "results.csv", "revised.csv", "--key", "table", "--key", "row", "--key", "column",
                               "--metric", "value", "--tolerance", "value=0.00001", "--limit", "5", "--json")
            self.assertEqual(csv_diff.structuredContent, json.loads(cli_csv.stdout))
            self.assertEqual(csv_diff.structuredContent["metrics"]["within_tolerance"], 1)
            self.assertFalse(stats.isError, stats.content)
            self.assertTrue(stats_outside.isError)
            self.assertIn("outside_root", stats_outside.content[0].text)
            stats_schema = json.loads(self.cli("check-stats", "--schema").stdout)
            Draft202012Validator.check_schema(stats_schema)
            Draft202012Validator(stats_schema).validate(stats.structuredContent)
            rules_schema = json.loads(self.cli("check-stats", "--rules-schema").stdout)
            Draft202012Validator.check_schema(rules_schema)
            Draft202012Validator(rules_schema).validate(json.loads((self.root / "stats-rules.json").read_text()))
            stats_cli = self.cli("check-stats", "proof.pdf", "stats-data.csv", "stats-rules.json", "--json")
            self.assertEqual(stats.structuredContent, json.loads(stats_cli.stdout))
            self.assertFalse(linked.isError, linked.content)
            self.assertTrue(links_outside.isError)
            self.assertIn("outside_root", links_outside.content[0].text)
            consistency_schema = json.loads(self.cli("check-consistency", "--schema").stdout)
            Draft202012Validator(consistency_schema).validate(linked.structuredContent)
            links_schema = json.loads(self.cli("check-consistency", "--links-schema").stdout)
            Draft202012Validator(links_schema).validate(json.loads((self.root / "links.json").read_text()))
            linked_cli = self.cli("check-consistency", "claims.pdf", "links.json", "--json")
            self.assertEqual(linked.structuredContent, json.loads(linked_cli.stdout))
            found_cli = self.cli("find-mentions", "claims.pdf", "Ambiguous score", "--page", "2", "--limit", "1", "--json")
            self.assertEqual(found.structuredContent, json.loads(found_cli.stdout))
            discover_schema = json.loads(self.cli("discover-links", "--schema").stdout)
            Draft202012Validator(discover_schema).validate(discovered.structuredContent)
            self.assertEqual(discovered.structuredContent, json.loads(self.cli("discover-links", "discovery.pdf", "--json").stdout))
            self.assertFalse(approved.isError, approved.content)
            self.assertEqual(approved.structuredContent, json.loads(
                self.cli("check-candidates", "discovery.pdf", "--id", selected_id, "--json").stdout))
            self.assertEqual({file.name for file in self.root.iterdir()},
                             {"author.pdf", "proof.pdf", "blank.pdf", "results.csv", "revised.csv",
                              "stats-data.csv", "stats-rules.json", "claims.pdf", "links.json", "discovery.pdf"})

        asyncio.run(asyncio.wait_for(exchange(), timeout=30))
