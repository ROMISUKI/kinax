"""Offline integration checks. Use only synthetic data in temporary workspaces."""

import base64
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "kinax" / "scripts"


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="research test ")
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.topic = self.work / "合成课题"

    def run_cli(self, script, *args):
        return subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", SCRIPTS / script, *args],
            cwd=self.work, capture_output=True, encoding="utf-8", timeout=30,
        )

    def cli(self, script, *args, code=0):
        result = self.run_cli(script, *args)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        if code == 0:
            self.assertEqual(result.stderr, "")
        return result.stdout

    def test_review_handoff_and_resume(self):
        for mode in ("report", "review", "biomed", "biomed+review"):
            topic = self.work / mode
            args = ("init_topic.py", topic, "--title", "合成课题", "--mode", mode)
            self.cli(*args)
            status = topic / "STATUS.md"
            progress = status.read_text(encoding="utf-8")
            self.assertLess(progress.index("Stage 5 "), progress.index("Stage 5.5 "))
            self.assertLess(progress.index("Stage 5.5 "), progress.index("Stage 6 "))
            guide = (topic / "操作指南.md").read_text(encoding="utf-8")
            self.assertNotIn(str(self.work), guide)
            self.assertIn("writing-review.md", guide)
            self.assertIn("paper_check.py", guide)
            status.write_text("已确认大纲", encoding="utf-8")
            self.cli(*args)
            self.assertEqual(status.read_text(encoding="utf-8"), "已确认大纲")

    def test_isolated_analysis_and_resume(self):
        def init(mode):
            self.cli("init_topic.py", self.topic, "--title", "研究课题", "--mode", mode)

        init("bioinfo")
        self.assertEqual({p.name for p in self.topic.iterdir()}, {"08_bioinfo"})
        anchors = self.topic / "08_bioinfo/bio_anchors.md"
        self.assertTrue(anchors.is_file())
        anchors.write_bytes(b"Reviewed dataset")
        init("biomed+bioinfo")
        self.assertEqual(anchors.read_bytes(), b"Reviewed dataset")
        meta = self.topic / "meta.json"
        self.assertEqual(json.loads(meta.read_text("utf-8"))["mode"], "biomed+bioinfo")
        draft = self.topic / "06_draft/merged.md"
        draft.write_bytes(b"Untouched draft")
        original = meta.read_bytes()
        init("meta")
        protocol = self.topic / "09_meta/protocol.md"
        self.assertTrue(protocol.is_file())
        protocol.write_bytes(b"Registered protocol")
        init("meta")
        self.assertEqual(protocol.read_bytes(), b"Registered protocol")
        self.assertEqual((meta.read_bytes(), draft.read_bytes()), (original, b"Untouched draft"))
        for base in ("08_bioinfo", "09_meta"):
            self.assertTrue((self.topic / base / "audits").is_dir())
            self.assertIn("Gate 3", (self.topic / base / "STATUS.md").read_text("utf-8"))

    def test_skill_install_upgrade_and_conflicts(self):
        parent = self.work / "Agent Skills"
        target = parent / "kinax"
        cmd = ("setup_kinax.py", "--to", parent)
        self.cli(*cmd)
        self.cli(target / "scripts/setup_kinax.py", "--check")
        local = target / "local-notes.txt"
        local.write_bytes(b"Keep this local change")
        self.cli(*cmd, code=1)
        self.cli(*cmd, "--backup", parent / "other-copy", code=1)
        self.assertEqual(local.read_bytes(), b"Keep this local change")
        backup = self.work / "previous"
        self.cli(*cmd, "--backup", backup)
        self.assertEqual((backup / local.name).read_bytes(), b"Keep this local change")
        self.assertFalse(local.exists())
        self.cli(*cmd, "--backup", backup, code=1)
        (target / "references/review/en.md").unlink()
        self.cli(target / "scripts/setup_kinax.py", "--check", code=1)

    def test_compare_protected_facts_and_wording(self):
        a, b = self.work / "原稿.md", self.work / "改稿.md"
        for before, after, code in [
            ("浓度为 3 mg/L [7]。", "浓度为3mg/L [7]。", 0),
            ("3 mg/L", "3 g/L", 1),
            ("MD −2.5", "MD 2.5", 1),
            ("P < .05", "P > .05", 1),
            (r"\cite{Alpha}", r"\cite{Beta}", 1),
            ("观察值 [P001-s1]", "观察值 [P001-s2]", 1),
            ("No events occurred.", "Events occurred.", 3),
            ("X was associated with Y.", "X caused Y.", 3),
            ("干预组 2%，对照组 4%。", "对照组 2%，干预组 4%。", 3),
        ]:
            with self.subTest(before=before, after=after):
                a.write_text(before, encoding="utf-8-sig")
                b.write_text(after, encoding="utf-8")
                original = a.read_bytes(), b.read_bytes()
                self.cli("paper_check.py", "compare", a, b, code=code)
                self.assertEqual((a.read_bytes(), b.read_bytes()), original)
        self.cli("paper_check.py", "compare", a, a, code=2)

    def test_sources_to_citations(self):
        root = self.topic
        self.cli("init_topic.py", root, "--title", "Synthetic review", "--mode", "review")
        rows = root / "01_raw/exports/input.csv"
        rows.write_text("title,authors,year\nExample title one,Alpha,2025\n"
                        "Another synthetic study,Beta,2026\n", encoding="utf-8")
        self.cli("register_papers.py", root, "--from", rows)
        clean = root / "02_clean_md"
        first = clean / "P001.md"
        first.write_text("<!-- page: 3 -->\n\nAn original paragraph for the first source.\n", encoding="utf-8")
        xml = root / "01_raw/papers/P002.xml"
        xml.write_text("<article><body><p>A paragraph from another source.</p>"
                       "<fig><caption>Sample figure</caption></fig></body></article>", encoding="utf-8")
        self.cli("xml_to_md.py", "--in-dir", xml.parent, "--out-dir", clean)
        self.assertIn("Sample figure", (clean / "P002.md").read_text(encoding="utf-8"))
        self.cli("add_anchors.py", root, "--pad", "3")
        with first.open("a", encoding="utf-8") as f:
            f.write("\nNew content not present on the first pass.\n")
        self.cli("add_anchors.py", root, "--pad", "3")
        source = first.read_text(encoding="utf-8")
        self.assertEqual(source.count("[P001-p3-s1]"), 1)
        self.assertIn("[P001-p3-s2]", source)
        draft = root / "06_draft/merged.md"
        good = "示例 [P001-p3-s1; P002-s1]。\n\nRepeated [P001-p3-s2][P002-s1].\n"
        check = ("paper_check.py", "anchors", root)
        for extra in ("[P001-p3-s9]", "[P099-s1]", "[P001]", "[P001-p3-s1；P002-s1]",
                      "[MATERIAL GAP: 缺原文]", "[[EVIDENCE: 来源]]", "【P001-p3-s1】"):
            with self.subTest(extra=extra):
                draft.write_text(good + extra, encoding="utf-8")
                self.cli(*check, code=1)
        draft.write_text(good, encoding="utf-8")
        first.write_text(source + "\nDuplicate [P001-p3-s1]\n", encoding="utf-8")
        self.cli(*check, code=1)
        first.unlink()
        self.cli(*check, code=2)
        first.write_text(source, encoding="utf-8")
        meta = root / "meta.json"
        original = draft.read_bytes(), meta.read_bytes()
        self.cli(*check)
        self.assertEqual((draft.read_bytes(), meta.read_bytes()), original)
        for style, expected in [("numeric", "[1, 2]"), ("apa", "(Alpha, 2025; Beta, 2026)")]:
            out = root / "07_final" / f"{style}.md"
            self.cli("render_citations.py", root, "--input", draft, "--output", out, "--style", style)
            final = out.read_text(encoding="utf-8")
            self.assertEqual(final.count(expected), 2)
            self.assertNotIn("[P00", final)
        papers = json.loads(meta.read_text(encoding="utf-8"))["papers"]
        self.assertEqual([p["usage_status"] for p in papers.values()], ["cited", "cited"])
        self.assertTrue((root / "01_raw/参考文献总目录.html").is_file())

    def test_final_render_checks_latest_draft_and_reconciles_removed_citations(self):
        root = self.topic
        self.cli("init_topic.py", root, "--title", "两站调查", "--mode", "review")
        meta = root / "meta.json"
        catalog = root / "01_raw/参考文献总目录.html"
        draft = root / "06_draft/merged.md"
        final = root / "07_final/final.md"
        records = {
            "P001": {"title": "Weekdays"},
            "P002": {"title": "Weekends", "usage_note": "保留周末比较"},
            "P003": {"title": "Other cities", "usage_status": "appendix", "usage_note": "另表"},
        }
        meta.write_text(json.dumps({"papers": records}), encoding="utf-8")
        for pid in ("P001", "P002"):
            (root / f"02_clean_md/{pid}.md").write_text(f"Survey [{pid}-s1]\n", encoding="utf-8")
        main = "工作日 [P001-s1]。"
        draft.write_text(main + "周末 [P002-s1]。", encoding="utf-8")
        cmd = ("render_citations.py", root, "--input", draft, "--output", final)
        message = self.cli(*cmd)
        self.assertIn("writing_review.md", message)
        self.assertIn("Weekends", final.read_text("utf-8"))
        self.cli(*cmd)
        history = root / "06_draft/_history"
        self.assertFalse(history.exists())
        final.write_text(final.read_text("utf-8") + "仅在终稿加入的说明。", encoding="utf-8-sig")
        original = [p.read_bytes() for p in (final, meta, catalog)]
        for extra, code in (("[P001-s99]", 1), ("[P001]", 1), ("[待核实]", 1), ("[MATERIAL GAP]", 2)):
            with self.subTest(extra=extra):
                draft.write_text(main + extra, encoding="utf-8")
                self.cli(*cmd, "--allow-gap", code=code)
                self.assertEqual([p.read_bytes() for p in (final, meta, catalog)], original)
        preview = root / "06_draft/preview.md"
        self.cli("render_citations.py", root, "--input", draft, "--output", preview,
                 "--allow-gap", "--no-update-meta")
        self.assertIn("[MATERIAL GAP]", preview.read_text("utf-8"))
        self.assertEqual([p.read_bytes() for p in (final, meta, catalog)], original)

        (root / "02_clean_md/P004.md").write_text("Missing metadata.\n", encoding="utf-8")
        self.cli("add_anchors.py", root, "--pad", "3")
        draft.write_text(main + "[P004-s1]", encoding="utf-8")
        failure = self.run_cli(*cmd)
        self.assertEqual(failure.returncode, 2, failure.stdout + failure.stderr)
        self.assertIn("P004", failure.stderr)
        self.assertEqual(final.read_bytes(), original[0])
        self.assertFalse(history.exists())

        draft.write_text(main, encoding="utf-8")
        result = self.run_cli(*cmd)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("P002", result.stderr)
        self.assertNotIn("Weekends", final.read_text("utf-8"))
        self.assertEqual([p.read_bytes() for p in history.glob("*.bak")], [original[0]])
        updated = json.loads(meta.read_text("utf-8"))["papers"]
        self.assertEqual(updated["P001"]["usage_status"], "cited")
        self.assertEqual(updated["P002"], records["P002"])
        self.assertEqual(updated["P003"], records["P003"])
        self.assertEqual(catalog.read_text("utf-8").count('"usage_key": "cited"'), 1)

    def test_mineru_offline_figures_and_tables(self):
        archive = self.work / "P003_mineru.zip"
        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
                               "+A8AAQUBAScY42YAAAAASUVORK5CYII=")
        blocks = [
            {"type": "header", "text": "noise"},
            {"type": "text", "text": "Findings", "text_level": 2},
            {"type": "image", "image_caption": ["A caption"], "img_path": "images/p.png"},
            {"type": "table", "table_body": "<table><tr><th>Result</th></tr><tr><td>42</td></tr></table>"},
            {"type": "text", "text": "References"},
            {"type": "text", "text": "noise"},
        ]
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("test/content_list.json", json.dumps(blocks))
            zf.writestr("test/images/p.png", png)
        cmd = ("mineru_to_md.py", "--from-zip", archive, "--out-dir", self.topic)
        self.cli(*cmd)
        md = self.topic / "P003.md"
        text = md.read_text(encoding="utf-8")
        self.assertIn("## Findings", text)
        self.assertIn("| 42 |", text)
        self.assertNotIn("noise", text)
        self.assertIn("![A caption](images/P003/fig_01.png)", text)
        self.assertEqual((self.topic / "images/P003/fig_01.png").read_bytes(), png)
        md.write_text("Reviewed", encoding="utf-8")
        self.cli(*cmd)
        self.assertEqual(md.read_text(encoding="utf-8"), "Reviewed")


if __name__ == "__main__":
    unittest.main()
