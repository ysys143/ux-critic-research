#!/usr/bin/env python3
"""감사 보고서의 형식과 근거 연결을 검사한다. 내용의 진위는 판정하지 않는다.

종료 코드: 0 통과, 1 문제 발견, 2 파일을 읽지 못함.
"""
import argparse
import re
import sys
from pathlib import Path

SECTIONS = ("범위", "요약", "발견", "유보", "출처")
FIELDS = ("심각도", "확인 방법", "위치", "관찰", "영향", "제안", "근거")
SEVERITY = {"차단", "높음", "보통", "낮음"}
METHOD = {"정적", "실화면", "정적+실화면"}
DATE = r"\d{4}-\d{2}-\d{2}"


def without_code(text):
    """코드 예시 안의 링크와 표지를 검사 대상에서 뺀다."""
    kept, fence = [], None
    for row in text.splitlines():
        mark = re.match(r" {0,3}(`{3,}|~{3,})", row)
        if mark and fence is None:
            fence = mark[1]
        elif mark and mark[1].startswith(fence) and not row.strip().strip(fence[0]):
            fence = None
        elif fence is None:
            kept.append(re.sub(r"`[^`]*`", "`코드`", row))
    return "\n".join(kept), fence is not None


def sections(text):
    parts = re.split(r"^## (.+?)\s*$", text, flags=re.M)
    return [(parts[i], parts[i + 1]) for i in range(1, len(parts), 2)]


def check(path):
    text, unclosed = without_code(path.read_text(encoding="utf-8"))
    issues = ["닫히지 않은 코드 블록이 있음"] if unclosed else []
    parts = sections(text)
    names = [name for name, _ in parts]
    for name in SECTIONS:
        if names.count(name) != 1:
            issues.append(f"'## {name}' 절은 정확히 한 번 있어야 함(현재 {names.count(name)}번)")
    body = dict(parts)

    # 출처: - [S1] 확인 2026-01-02 | 제목 | 저자 | URL
    sources = {}
    for row in body.get("출처", "").splitlines():
        if not row.startswith("- "):
            continue
        match = re.fullmatch(
            rf"- \[(S\d+)\] (?:(확인) ({DATE})|(후보)) \| ([^|]+) \| ([^|]+) \| (https?://\S+)", row.strip()
        )
        if not match:
            issues.append(f"출처 형식 오류: {row}")
        elif match[1] in sources:
            issues.append(f"중복된 출처 번호: {match[1]}")
        else:
            sources[match[1]] = match[2] or match[4]

    chunks = re.split(r"^### (.+?)\s*$", body.get("발견", ""), flags=re.M)
    ids, tally = [], dict.fromkeys(("차단", "높음", "보통", "낮음"), 0)
    for title, content in zip(chunks[1::2], chunks[2::2]):
        match = re.fullmatch(r"(F-\d{3}) \S.*", title)
        if not match:
            issues.append(f"발견 제목 형식 오류: {title}")
            continue
        code = match[1]
        ids.append(code)
        fields = {}
        for key, value in re.findall(r"^- ([^:\n]+):[ \t]*(.*)$", content, re.M):
            if key in fields:
                issues.append(f"{code}: '{key}' 항목 중복")
            fields[key] = value.strip()
        for name in FIELDS:
            if not fields.get(name):
                issues.append(f"{code}: '{name}' 항목 없음")
        if fields.get("심각도") in SEVERITY:
            tally[fields["심각도"]] += 1
        elif fields.get("심각도"):
            issues.append(f"{code}: 알 수 없는 심각도 {fields['심각도']}")
        method = fields.get("확인 방법")
        if method and method not in METHOD:
            issues.append(f"{code}: 알 수 없는 확인 방법 {method}")
        if method and "실화면" in method and not re.search(r"\]\([^)]+\)", fields.get("관찰", "")):
            issues.append(f"{code}: 실화면 발견의 관찰 항목에 증거 파일 링크가 없음")
        basis = fields.get("근거", "")
        if basis and basis != "직접 관찰" and not re.search(r"\[S\d+\]", basis):
            issues.append(f"{code}: 근거는 [S번호] 또는 '직접 관찰'이어야 함")
    if ids != [f"F-{n:03d}" for n in range(1, len(ids) + 1)]:
        issues.append(f"발견 번호가 F-001부터 이어지지 않음: {', '.join(ids)}")

    expected = "발견 {}건: ".format(len(ids)) + ", ".join(f"{k} {v}" for k, v in tally.items())
    if expected not in [row.strip() for row in body.get("요약", "").splitlines()]:
        issues.append(f"요약에 실제 집계와 같은 줄이 없음: {expected}")

    outside = "\n".join(content for name, content in parts if name != "출처")
    cited = set(re.findall(r"\[(S\d+)\]", outside))
    for code in sorted(cited):
        if code not in sources:
            issues.append(f"정의되지 않은 출처 인용: {code}")
        elif sources[code] == "후보":
            issues.append(f"직접 확인하지 않은 후보를 근거로 인용: {code}")
    for code, state in sources.items():
        if state == "확인" and code not in cited:
            issues.append(f"인용하지 않은 확인 출처: {code}")

    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"[a-z][a-z0-9+.-]*:|#", target, re.I):
            continue
        if not (path.parent / target.split("#")[0]).exists():
            issues.append(f"깨진 상대 링크: {target}")
    return issues, len(ids)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", type=Path)
    args = parser.parse_args(argv)
    try:
        issues, count = check(args.report)
    except (OSError, UnicodeError) as error:
        print(f"보고서를 읽지 못함: {error}", file=sys.stderr)
        return 2
    for issue in issues:
        print(f"- {issue}", file=sys.stderr)
    print(f"발견 {count}건 검사, 문제 {len(issues)}개")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
