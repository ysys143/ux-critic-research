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
            ("### D-001", "### D-002", "진단 번호가"),
            ("### D-001 처리했다고", "### 처리했다고", "진단 제목 형식"),
            ("- 묶은 발견: F-001, F-002", "- 묶은 발견: F-001", "두 개보다 적음"),
            ("- 묶은 발견: F-001, F-002", "- 묶은 발견: F-001, F-009", "없는 발견을 묶음 F-009"),
            ("- 전제: 구독자는", "- 메모: 구독자는", "'전제' 항목 없음"),
            ("있습니다 [S2]", "있습니다", "원문 미확인"),
            ("- 틀린 경우:", "- 메모:", "'틀린 경우' 항목 없음"),
            ("- 나온 곳: 양쪽", "- 나온 곳: 문헌", "알 수 없는 나온 곳"),
            ("일부 지지됨. 코드", "맞음. 코드", "확인 결과는"),
        ]
        for old, new, expected in cases:
            with self.subTest(expected):
                self.assertIn(expected, self.issues(old, new))

    def test_diagnosis_is_optional(self):
        text = EXAMPLE.read_text(encoding="utf-8")
        start, end = text.index("## 진단"), text.index("## 발견")
        self.assertEqual(self.issues(text[start:end], ""), "인용하지 않은 확인 출처: S2")
        self.assertIn("형식의 항목이 없음", self.issues(text[start:end], "## 진단\n\n없음\n\n"))

    def test_unread_principle_must_say_so(self):
        text = EXAMPLE.read_text(encoding="utf-8")
        principle = re.search(r"^- 원리: .*$", text, re.M)[0]
        source = re.search(r"^- \[S2\].*$", text, re.M)[0]
        with tempfile.TemporaryDirectory() as folder:
            for name in ("screen.html", "walk.md"):
                (Path(folder) / name).write_text("", encoding="utf-8")
            path = Path(folder) / "report.md"
            path.write_text(text.replace(source, "").replace(principle, "- 원리: 원문 미확인. 상태를 알아야 다음 일을 정함"),
                            encoding="utf-8")
            self.assertEqual(check_report.check(path)[0], [])

    def test_premise_candidates_are_in_the_catalog(self):
        text = (ROOT / "references" / "premises.md").read_text(encoding="utf-8")
        table = text.split("## 원리로 묻는 질문")[1].split("## 총평")[0]
        named = {n for row in table.splitlines() if row.startswith("|") for n in re.findall(r"`([a-z0-9-]+)`", row)}
        entries = {e["id"]: e for e in catalog.load()["entries"]}
        self.assertEqual(named - set(entries), set())
        self.assertEqual(len(named), 48)
        for name in set(entries) - named:  # 빠진 글은 평가와 조사 방법을 다룬 것이어야 한다
            self.assertTrue({"평가-방법", "사용자-조사", "보고"} & set(entries[name]["tags"]), name)
        self.assertEqual(re.findall(r"^\| (P\d{2}) \|", table, re.M), check_report.QUESTIONS)

    def test_principle_sweep_must_be_complete(self):
        cases = [("P03(오래", "P01(오래", "P03는 정확히 한 번"), ("P26(표가 없음), ", "", "P26는 정확히 한 번"),
                 ("P01(D-001)", "P01(D-009)", "없는 항목을 가리킴 D-009"), ("P11(유보)", "P11(아마도)", "이어지지 않음"),
                 ("P07(모드가 없음)", "P07", "P07에 이유나"), ("P30(화면", "P31(화면", "없는 질문 P31"),
                 ("- 못 봄: P02", "- 모름: P02", "알 수 없는 판정"), ("## 원리 점검", "## 점검", "'## 원리 점검' 절이")]
        for old, new, expected in cases:
            with self.subTest(expected):
                self.assertIn(expected, self.issues(old, new))

    FLOOR = """## 범위
## 요약
발견 6건: 차단 0, 높음 1, 보통 5, 낮음 0

하한: 충족(다른 세션 판정 2026-01-02)
## 진단
{diagnoses}
## 발견
{findings}
## 원리 점검
- 걸림: P01(D-001, S1), P02(D-002, S2)
- 해당 없음: {rest}
## 유보
## 출처
- [S1] 확인 2026-01-01 | 가 | 나 | https://example.com/1
- [S2] 확인 2026-01-01 | 다 | 라 | https://example.com/2
"""

    def floor_text(self):
        finding = ("### F-{0:03d} 제목\n- 심각도: {1}\n- 확인 방법: 정적\n- 위치: 화면 {0}\n- 관찰: 가\n- 영향: 나\n"
                   "- 제안: 다\n- 근거: 직접 관찰\n")
        diagnosis = ("### D-{0:03d} 제목\n- 전제: 가\n- 원리: 나 [S1], 다 [S2]\n- 원인: 라\n- 묶은 발견: F-{1:03d}, F-{2:03d}\n"
                     "- 나온 곳: 양쪽\n- 다른 설명: 마\n- 틀린 경우: 바\n- 확인 결과: 지지됨. 사{0}\n- 제안: 아\n")
        return self.FLOOR.format(
            findings="".join(finding.format(n, "높음" if n == 1 else "보통") for n in range(1, 7)),
            diagnoses="".join(diagnosis.format(n, 2 * n - 1, 2 * n) for n in range(1, 4)),
            rest=", ".join(f"P{n:02d}(없음)" for n in range(3, 31)))

    def floor(self, old="", new=""):
        text = self.floor_text()
        self.assertIn(old, text)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.md"
            path.write_text(text.replace(old, new) if old else text, encoding="utf-8")
            return check_report.check(path)[0], check_report.shortfalls(path), run(check_report.main, path, "--floor")[0]

    def test_floor(self):
        self.assertEqual(self.floor(), ([], [], 0))
        many = ", ".join(f"P{n:02d}(없음)" for n in range(3, 10))
        cases = [("- 해당 없음: " + many + ", ", f"- 못 봄: {many}\n- 해당 없음: ", "못 봄 7개"),
                 ("P30(없음)", "", "판정이 없는 질문 P30"),
                 ("P02(D-002, S2)", "P02(D-002)", "걸린 질문 P02"),
                 ("[S2] 확인 2026-01-01", "[S2] 후보", "걸린 질문 P02"),
                 ("### D-", "### ", "진단의 수: 0개"),
                 ("- 위치: 화면 2", "- 위치: 화면 1", "D-001가 서로 다른 위치"),
                 ("나 [S1], 다 [S2]", "원문 미확인. 나", "D-001의 원리에 확인한 원문이 없음"),
                 ("지지됨. 사", "미확인. 사", "지지된 것이 0개"),
                 ("F-001, F-002", "F-003, F-002", "이유도 없는 차단·높음 F-001"),
                 ("F-005, F-006\n", "F-001, F-002\n", None)]
        for old, new, expected in cases:
            with self.subTest(expected):
                issues, low, code = self.floor(old, new)
                if expected is None:  # 보통인 발견은 묶이지 않아도 된다
                    self.assertEqual((issues, low, code), ([], [], 0))
                    continue
                self.assertIn(expected, " ".join(low))
                self.assertIn("충족했다고 적었으나", " ".join(issues))
                self.assertEqual(code, 1)

    def test_unlinked_severe_finding_needs_a_reason(self):
        loose, severe = "- 묶은 발견: F-001, F-002", "- 심각도: 높음\n"
        for reason, expected in (("", 1), ("- 묶지 않은 이유: 의심한 전제가 반박됨\n", 0)):
            text = self.floor_text().replace(loose, "- 묶은 발견: F-003, F-002").replace(severe, severe + reason)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "report.md"
                path.write_text(text, encoding="utf-8")
                self.assertEqual(len(check_report.shortfalls(path)), expected)

    def test_self_judgement_is_not_enough(self):
        said = "하한: 충족(다른 세션 판정 2026-01-02)"
        self.assertIn("'자기 판정만'으로", " ".join(self.floor(said, "하한: 충족")[0]))
        self.assertIn("'자기 판정만'으로", " ".join(self.floor(said, "하한: 충족(스스로 답함)")[0]))
        self.assertEqual(self.floor(said, "하한: 자기 판정만(새 세션을 쓸 수 없음)")[0], [])

    def test_floor_result_must_be_stated(self):
        line = "하한: 적용 안 함(화면이 하나뿐인 연습용 예제)"
        self.assertIn("중 한 줄이 있어야", self.issues(line, ""))
        self.assertIn("이유가 없음", self.issues(line, "하한: 미달"))
        self.assertEqual(self.issues(line, "하한: 미달(진단의 수. 화면이 하나뿐임)"), "")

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

    def test_weak_neighbours_are_marked(self):
        _, out, _ = run(vectors.main, "similar", "keyboard-accessibility", "--limit", "1")
        self.assertIn("관련이 약할 수 있음", out)
        _, out, _ = run(vectors.main, "similar", "slips", "--limit", "1")
        self.assertNotIn("관련이 약할 수 있음", out)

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
        self.assertLessEqual(kinds, {".md", ".json", ".py", ".js", ".html", ".f32"})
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

    def test_measure_script_is_offline_and_read_only(self):
        code = (ROOT / "scripts" / "measure.js").read_text(encoding="utf-8")
        for word in ("fetch(", "XMLHttpRequest", "sendBeacon", "import", "eval(", ".click(", ".focus(",
                     "setAttribute", "innerHTML", "localStorage", "document.cookie"):
            self.assertNotIn(word, code)

    def test_relative_links_exist(self):
        for path in ROOT.rglob("*.md"):
            for target in re.findall(r"\]\(([^)\s]+)\)", path.read_text(encoding="utf-8")):
                if not re.match(r"[a-z]+:|#", target):
                    self.assertTrue((path.parent / target.split("#")[0]).exists(), f"{path.name}: {target}")


if __name__ == "__main__":
    unittest.main()
