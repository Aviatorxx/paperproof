"""Smoke-test an installed package from outside the source checkout."""

import asyncio
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import paperproof


DEMO = Path(paperproof.__file__).with_name("demo")


def blank_pdf(path):
    objects = (b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 500] /Resources << >> >>")
    document = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(document))
        document.extend(f"{number} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = len(document)
    document.extend(b"xref\n0 4\n0000000000 65535 f \n")
    for offset in offsets:
        document.extend(f"{offset:010d} 00000 n \n".encode())
    document.extend(f"trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(document)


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
            config = StdioServerParameters(command=sys.executable, args=["-m", "paperproof.mcp_server", "--root", str(self.root)])
            async with stdio_client(config) as (read, write), ClientSession(read, write) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                self.assertEqual([tool.name for tool in tools], ["compare_pdfs"])
                self.assertTrue(tools[0].annotations.readOnlyHint)
                actual = await session.call_tool("compare_pdfs", {"author_pdf": "author.pdf", "proof_pdf": "proof.pdf"})
                uncovered = await session.call_tool("compare_pdfs", {"author_pdf": "blank.pdf", "proof_pdf": "blank.pdf"})
                outside = await session.call_tool("compare_pdfs", {"author_pdf": str(DEMO / "author.pdf"), "proof_pdf": "proof.pdf"})
                missing = await session.call_tool("compare_pdfs", {"author_pdf": "missing.pdf", "proof_pdf": "proof.pdf"})
            self.assertFalse(actual.isError, actual.content)
            self.assertFalse(uncovered.isError, uncovered.content)
            self.assertTrue(outside.isError)
            self.assertTrue(missing.isError)
            self.assertIn("outside_root", outside.content[0].text)
            self.assertIn("input_not_found", missing.content[0].text)
            for item in (actual, uncovered):
                Draft202012Validator(schema).validate(item.structuredContent)
            expected = json.loads(self.cli("--json", "author.pdf", "proof.pdf").stdout)
            self.assertEqual(actual.structuredContent, expected)
            self.assertEqual(uncovered.structuredContent["status"], "no_coverage")
            self.assertEqual({file.name for file in self.root.iterdir()}, {"author.pdf", "proof.pdf", "blank.pdf"})

        asyncio.run(asyncio.wait_for(exchange(), timeout=30))
