import ast
import contextlib
import hashlib
import io
import json
import re
import sys
import tempfile
import unittest
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import catalog  # noqa: E402
import check_report  # noqa: E402
import contrast  # noqa: E402
import local_search  # noqa: E402
import vectors  # noqa: E402

EXAMPLE = ROOT / "examples" / "report.md"


def run(main, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.navigation = catalog.load(catalog.NAVIGATION)

    def test_has_62_valid_entries(self):
        data = catalog.load()
        self.assertEqual(len(data["entries"]), 62)
        self.assertEqual(catalog.problems(data, self.navigation), [])

    def test_entries_hold_only_bibliography_and_own_notes(self):
        for entry in catalog.load()["entries"]:
            self.assertEqual(set(entry), {"id", "title", "authors", "url", "question", "tags", "related"})
            self.assertTrue(entry["question"].endswith("?"))
            self.assertLess(len(entry["question"]), 120)

    def test_problems_are_detected(self):
        for change in ({"url": "https://example.com/"}, {"authors": []}, {"related": ["없는-글"]}):
            data = catalog.load()
            data["entries"][0].update(change)
            self.assertTrue(catalog.problems(data, self.navigation), change)
        data = catalog.load()
        data["entries"].pop()
        self.assertTrue(catalog.problems(data, self.navigation))
        self.navigation["slips"]["inbound"].append("modes-x")
        self.assertTrue(catalog.problems(catalog.load(), self.navigation))

    def test_find_and_show(self):
        code, out, _ = run(catalog.main, "find", "--tag", "오류-예방")
        self.assertEqual(code, 0)
        self.assertIn("/articles/slips/", out)
        code, out, _ = run(catalog.main, "find", "단축키")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"구간 \d+: .*단축키")
        self.assertEqual(run(catalog.main, "find", "절대없는단어")[0], 1)
        self.assertEqual(run(catalog.main, "show", "없는-글")[0], 2)
        self.assertIn("관련 후보", run(catalog.main, "show", "slips")[1])


class ContrastTest(unittest.TestCase):
    def test_known_values(self):
        self.assertAlmostEqual(contrast.contrast("#000", "#fff"), 21)
        self.assertAlmostEqual(contrast.contrast("#abc", "#aabbcc"), 1)
        self.assertAlmostEqual(contrast.contrast("#f00", "#fff"), 1.05 / 0.2626)

    def test_unrounded_boundary(self):
        self.assertEqual(run(contrast.main, "#767676", "#fff")[0], 0)
        self.assertEqual(run(contrast.main, "#777777", "#fff")[0], 1)
        self.assertEqual(run(contrast.main, "#777777", "#fff", "--kind", "large-text")[0], 0)

    def test_transparency(self):
        half = contrast.contrast("rgb(0 0 0 / 50%)", "#fff")
        self.assertAlmostEqual(half, contrast.contrast("rgb(127.5, 127.5, 127.5)", "#fff"))
        layered = contrast.contrast("#000", "rgba(255, 255, 255, 0.5)", "#000")
        self.assertAlmostEqual(layered, contrast.contrast("#000", "rgb(127.5, 127.5, 127.5)"))

    def test_bad_input(self):
        for pair in (("red", "#fff"), ("#12", "#fff"), ("rgb(256,0,0)", "#fff"), ("#000", "#ffffff80")):
            self.assertEqual(run(contrast.main, *pair)[0], 2, pair)


class ReportTest(unittest.TestCase):
    def issues(self, old, new):
        text = EXAMPLE.read_text(encoding="utf-8")
        self.assertIn(old, text)
        with tempfile.TemporaryDirectory() as folder:
            for name in ("screen.html", "walk.md"):
                (Path(folder) / name).write_text("", encoding="utf-8")
            path = Path(folder) / "report.md"
            path.write_text(text.replace(old, new), encoding="utf-8")
            return " ".join(check_report.check(path)[0])

    def test_example_passes(self):
        self.assertEqual(check_report.check(EXAMPLE), ([], 3))

    def test_defects_are_detected(self):
        cases = [
            ("차단 0, 높음 2", "차단 1, 높음 1", "집계"),
            ("### F-002", "### F-004", "이어지지"),
            ("- 심각도: 높음", "- 심각도: 매우높음", "알 수 없는 심각도"),
            ("- 영향: 건너뛰기", "- 메모: 건너뛰기", "'영향' 항목 없음"),
            ("확인 2026-12-30 |", "후보 |", "확인하지 않은 후보"),
            ("요구합니다 [S1]", "요구합니다 [S9]", "정의되지 않은 출처"),
            ("(screen.html)", "(missing.html)", "깨진 상대 링크"),
            ("## 유보", "## 기타", "유보"),
            ("([기록](walk.md))", "", "증거 파일"),
            ("- 근거: 직접 관찰", "- 근거: 일반적인 상식", "근거는"),
        ]
        for old, new, expected in cases:
            with self.subTest(expected):
                self.assertIn(expected, self.issues(old, new))

    def test_example_line_references(self):
        rows = (ROOT / "examples" / "screen.html").read_text(encoding="utf-8").splitlines()
        self.assertIn("처리되었습니다", rows[24 - 1])
        self.assertIn("건너뜁니다", rows[23 - 1])
        self.assertIn("#9a9a9a", rows[10 - 1])

    def test_missing_file(self):
        self.assertEqual(run(check_report.main, ROOT / "없는파일.md")[0], 2)


class LocalSearchTest(unittest.TestCase):
    def test_search_reports_skips_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "a.md").write_text("첫 줄\n삭제 전에 확인\n", encoding="utf-8")
            (root / "b.txt").write_bytes(b"\xff\xfe\xff")
            (root / "link.md").symlink_to(root / "a.md")
            before = sorted(root.iterdir())
            self.assertEqual(run(local_search.main, "삭제", "--path", root)[0], 2)
            code, out, err = run(local_search.main, "삭제", "확인", "--path", root, "--rights-confirmed")
            self.assertEqual(code, 2)
            self.assertIn("a.md:2:", out)
            self.assertIn("b.txt", err)
            self.assertIn("link.md", err)
            self.assertEqual(sorted(root.iterdir()), before)
            self.assertEqual(
                run(local_search.main, "삭제", "--path", root / "a.md", "--rights-confirmed")[0], 0
            )


class VectorTest(unittest.TestCase):
    """가상의 단위 벡터만 쓴다. 실제 문헌 벡터나 모델은 필요 없다."""

    def write(self, folder, axes=None, **changes):
        axes = axes or [("slips", 1, 0, {0: 1.0}), ("slips", 1, 1, {1: 1.0}),
                        ("modes", 1, 0, {0: 0.6, 2: 0.8}), ("chunking", 1, 0, {0: 0.8, 3: 0.6})]
        values = array("f")
        for *_, axis in axes:
            values.extend(axis.get(i, 0.0) for i in range(vectors.DIMENSION))
        if sys.byteorder == "big":
            values.byteswap()
        data = values.tobytes()
        manifest = {**vectors.SPEC, "count": len(axes), "sha256": hashlib.sha256(data).hexdigest(),
                    "rows": [list(a[:3]) for a in axes], **changes}
        Path(folder, "vectors.f32").write_bytes(data)
        Path(folder, "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def test_similar_moves_to_other_articles(self):
        with tempfile.TemporaryDirectory() as folder:
            self.write(folder)
            Path(folder, "LICENSE").write_text("x", encoding="utf-8")
            rows, data = vectors.load(folder)
            results = vectors.similar(rows, data, "slips")
            self.assertEqual([row[0] for _, row in results], ["chunking", "modes"])
            self.assertAlmostEqual(results[0][0], 0.8, places=6)
            self.assertEqual(run(vectors.main, "check", "--vectors", folder)[0], 0)
            self.assertEqual(run(vectors.main, "similar", "wizards", "--vectors", folder)[0], 2)

    def test_bundled_vectors_cover_the_catalog(self):
        rows, data = vectors.load(vectors.VECTORS)
        self.assertEqual({row[0] for row in rows}, {e["id"] for e in catalog.load()["entries"]})
        places = {(slug, s["section"]) for slug, nav in catalog.load(catalog.NAVIGATION).items() for s in nav["sections"]}
        self.assertEqual({(row[0], row[1]) for row in rows if row[2] == 0}, places)
        self.assertEqual(len(vectors.similar(rows, data, "slips")), 61)

    def test_query_ranking_uses_paragraphs(self):
        with tempfile.TemporaryDirectory() as folder:
            self.write(folder)
            rows, data = vectors.load(folder)
            query = [0.0] * vectors.DIMENSION
            query[1] = 1.0
            self.assertEqual(vectors.rank(rows, data, query)[0][1], ["slips", 1, 1])

    def test_incompatible_or_unsafe_candidates_are_rejected(self):
        cases = [{"model": "다른/모델"}, {"revision": "main"}, {"prefixes": {}}, {"pooling": "cls"},
                 {"dimension": 1024}, {"sha256": "0" * 64}, {"count": 3}, {"preview": "본문"}, {"rows": []},
                 {"rows": [["slips", 1, 0]] * 4}, {"rows": [["없는-글", n, 0] for n in range(1, 5)]}]
        for change in cases:
            with self.subTest(change), tempfile.TemporaryDirectory() as folder:
                self.write(folder, **change)
                with self.assertRaises(vectors.Problem):
                    vectors.load(folder)
        for value in (2.0, float("nan"), float("inf")):
            with self.subTest(value), tempfile.TemporaryDirectory() as folder:
                self.write(folder, [("slips", 1, 0, {0: value})])
                with self.assertRaises(vectors.Problem):
                    vectors.load(folder)
        with tempfile.TemporaryDirectory() as folder:
            self.write(folder)
            Path(folder, "extra.txt").write_text("x", encoding="utf-8")
            self.assertEqual(run(vectors.main, "check", "--vectors", folder)[0], 2)

    def test_model_must_match_and_query_has_no_prefix(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(run(vectors.main, "check-model", folder)[0], 2)
            for name in vectors.MODEL_FILES:
                path = Path(folder, name)
                path.parent.mkdir(exist_ok=True)
                path.write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(vectors.Problem, "리비전"):
                vectors.check_model(folder)
            for text in ("", " query: 삭제"):
                with self.assertRaisesRegex(vectors.Problem, "접두어"):
                    vectors.embed_query(folder, text)


class PackageTest(unittest.TestCase):
    def test_contains_only_expected_file_types(self):
        # 숨김 파일과 폴더는 사용자의 도구가 만들 수 있으므로 보지 않는다
        files = [p.relative_to(ROOT) for p in ROOT.rglob("*") if p.is_file()]
        files = [p for p in files if not any(x.startswith(".") or x == "__pycache__" for x in p.parts)]
        kinds = {p.suffix for p in files if p != Path("LICENSE")}
        self.assertLessEqual(kinds, {".md", ".json", ".py", ".html", ".f32"})
        names = {p.name for p in files if p.suffix == ".json"}
        self.assertEqual(names, {"catalog.json", "navigation.json", "manifest.json"})
        self.assertEqual({p.name for p in (ROOT / "vectors").iterdir()}, {"manifest.json", "vectors.f32"})

    def test_scripts_import_only_offline_standard_modules(self):
        allowed = {"argparse", "array", "catalog", "hashlib", "json", "math", "os", "pathlib", "re", "sys"}
        optional = {"torch", "sentence_transformers"}  # vectors.py의 질의 임베딩에서만 늦게 불러온다
        for path in (ROOT / "scripts").glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                extra = optional if path.name == "vectors.py" and node not in tree.body else set()
                if isinstance(node, ast.Import):
                    self.assertLessEqual({a.name for a in node.names}, allowed | extra, path.name)
                elif isinstance(node, ast.ImportFrom):
                    self.assertIn(node.module, allowed | extra, path.name)

    def test_relative_links_exist(self):
        for path in ROOT.rglob("*.md"):
            for target in re.findall(r"\]\(([^)\s]+)\)", path.read_text(encoding="utf-8")):
                if not re.match(r"[a-z]+:|#", target):
                    self.assertTrue((path.parent / target.split("#")[0]).exists(), f"{path.name}: {target}")


if __name__ == "__main__":
    unittest.main()
