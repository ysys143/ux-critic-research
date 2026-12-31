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
DIAGNOSIS = ("전제", "원리", "원인", "묶은 발견", "나온 곳", "다른 설명", "틀린 경우", "확인 결과", "제안")
VERDICTS = ("걸림", "맞음", "해당 없음", "못 봄")
QUESTIONS = [f"P{n:02d}" for n in range(1, 31)]  # references/premises.md의 질문 번호
MAX_UNSEEN, MIN_DIAGNOSES = 6, 1  # references/floor.md의 하한
ORIGIN = {"걷기", "구조", "양쪽"}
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


def items(body, kind, required, issues):
    """'### X-001 제목' 항목을 (번호, 값 사전)으로 돌려주고 제목, 번호, 빠진 값을 검사한다."""
    label = {"F": "발견", "D": "진단"}[kind]
    found = []
    chunks = re.split(r"^### (.+?)\s*$", body, flags=re.M)
    for title, content in zip(chunks[1::2], chunks[2::2]):
        match = re.fullmatch(rf"({kind}-\d{{3}}) \S.*", title)
        if not match:
            issues.append(f"{label} 제목 형식 오류: {title}")
            continue
        code, fields = match[1], {}
        for key, value in re.findall(r"^- ([^:\n]+):[ \t]*(.*)$", content, re.M):
            if key in fields:
                issues.append(f"{code}: '{key}' 항목 중복")
            fields[key] = value.strip()
        for name in required:
            if not fields.get(name):
                issues.append(f"{code}: '{name}' 항목 없음")
        found.append((code, fields))
    ids = [code for code, _ in found]
    if ids != [f"{kind}-{n:03d}" for n in range(1, len(ids) + 1)]:
        issues.append(f"{label} 번호가 {kind}-001부터 이어지지 않음: {', '.join(ids)}")
    return found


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

    tally = dict.fromkeys(("차단", "높음", "보통", "낮음"), 0)
    findings = items(body.get("발견", ""), "F", FIELDS, issues)
    ids = [code for code, _ in findings]
    for code, fields in findings:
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

    if names.count("진단") > 1:
        issues.append("'## 진단' 절은 한 번만 있어야 함")
    diagnoses = items(body.get("진단", ""), "D", DIAGNOSIS, issues)
    if "진단" in body and not diagnoses:
        issues.append("'## 진단' 절에 D-001 형식의 항목이 없음")
    for code, fields in diagnoses:
        linked = set(re.findall(r"F-\d{3}", fields.get("묶은 발견", "")))
        if fields.get("묶은 발견") and len(linked) < 2:
            issues.append(f"{code}: 묶은 발견이 두 개보다 적음")
        for missing in sorted(linked - set(ids)):
            issues.append(f"{code}: 없는 발견을 묶음 {missing}")
        principle = fields.get("원리", "")
        if principle and not principle.startswith("원문 미확인") and not re.search(r"\[S\d+\]", principle):
            issues.append(f"{code}: 원리에 [S번호]가 없으면 '원문 미확인'으로 시작해야 함")
        if fields.get("나온 곳") and fields["나온 곳"] not in ORIGIN:
            issues.append(f"{code}: 알 수 없는 나온 곳 {fields['나온 곳']}")
        result = fields.get("확인 결과", "")
        if result and not re.match(r"(지지됨|일부 지지됨|미확인)(?!\w)", result):
            issues.append(f"{code}: 확인 결과는 지지됨, 일부 지지됨, 미확인 중 하나로 시작해야 함")

    if "진단" in body:
        stated = re.findall(r"^하한: (충족|자기 판정만|미달|적용 안 함)(?:\((.+)\))?\s*$", body.get("요약", ""), re.M)
        if len(stated) != 1:
            issues.append("진단이 있으면 요약에 '하한: 충족(다른 세션 판정 날짜)', '하한: 자기 판정만(이유)', '하한: 미달(이유)', '하한: 적용 안 함(이유)' 중 한 줄이 있어야 함")
        elif stated[0][0] in ("충족", "자기 판정만") and shortfalls(path):
            issues.append("하한을 충족했다고 적었으나 모자란 기준이 있음(--floor로 확인)")
        elif stated[0][0] == "충족" and not re.fullmatch(rf"다른 세션 판정 {DATE}", stated[0][1]):
            issues.append("다른 세션이 판정하지 않았으면 '충족'이 아니라 '자기 판정만'으로 적어야 함")
        elif stated[0][0] != "충족" and not stated[0][1].strip():
            issues.append("하한을 충족하지 않았거나 적용하지 않은 이유가 없음")
        if names.count("원리 점검") != 1:
            issues.append("진단이 있으면 '## 원리 점검' 절이 정확히 한 번 있어야 함")
        seen, known = [], set(ids) | {code for code, _ in diagnoses}
        for verdict, value in re.findall(r"^- ([^:\n]+):[ \t]*(.*)$", body.get("원리 점검", ""), re.M):
            if verdict not in VERDICTS:
                issues.append(f"원리 점검: 알 수 없는 판정 {verdict}")
                continue
            for code, note in re.findall(r"(P\d{2})(?:\(([^)]*)\))?", value):
                seen.append(code)
                if not (note or "").strip():
                    issues.append(f"원리 점검: {code}에 이유나 번호가 없음")
                elif verdict == "걸림":
                    links = re.findall(r"[DF]-\d{3}", note)
                    if not links and "유보" not in note:
                        issues.append(f"원리 점검: 걸린 {code}에 진단, 발견, 유보가 이어지지 않음")
                    issues += [f"원리 점검: {code}가 없는 항목을 가리킴 {x}" for x in links if x not in known]
        for code in QUESTIONS:
            if seen.count(code) != 1:
                issues.append(f"원리 점검: {code}는 정확히 한 번 있어야 함(현재 {seen.count(code)}번)")
        for code in sorted(set(seen) - set(QUESTIONS)):
            issues.append(f"원리 점검: 없는 질문 {code}")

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


def shortfalls(path):
    """references/floor.md의 기준 가운데 셀 수 있는 것을 재고 모자란 것을 돌려준다."""
    text, _ = without_code(path.read_text(encoding="utf-8"))
    body, low = dict(sections(text)), []
    findings = dict(items(body.get("발견", ""), "F", (), []))
    diagnoses = items(body.get("진단", ""), "D", (), [])
    read = set(re.findall(rf"^- \[(S\d+)\] 확인 {DATE} \|", body.get("출처", ""), re.M))
    marks = {code: (verdict, note) for verdict, value in
             re.findall(r"^- ([^:\n]+):[ \t]*(.*)$", body.get("원리 점검", ""), re.M)
             for code, note in re.findall(r"(P\d{2})(?:\(([^)]*)\))?", value)}

    missing = [code for code in QUESTIONS if code not in marks]
    if missing:
        low.append("훑은 폭: 판정이 없는 질문 " + ", ".join(missing))
    unseen = [code for code, (verdict, _) in marks.items() if verdict == "못 봄"]
    if len(unseen) > MAX_UNSEEN:
        low.append(f"훑은 폭: 못 봄 {len(unseen)}개(하한은 {MAX_UNSEEN}개 이하) " + ", ".join(unseen))
    unread = [code for code, (verdict, note) in marks.items()
              if verdict == "걸림" and not read & set(re.findall(r"S\d+", note))]
    if unread:
        low.append("읽은 깊이: 확인한 원문이 없는 걸린 질문 " + ", ".join(unread))
    if len(diagnoses) < MIN_DIAGNOSES:
        low.append(f"진단의 수: {len(diagnoses)}개(하한은 {MIN_DIAGNOSES}개)")

    covered, supported = set(), 0
    for code, fields in diagnoses:
        linked = set(re.findall(r"F-\d{3}", fields.get("묶은 발견", ""))) & set(findings)
        covered |= linked
        supported += fields.get("확인 결과", "").startswith(("지지됨", "일부 지지됨"))
        if len(read & set(re.findall(r"\[(S\d+)\]", fields.get("원리", "")))) < 1:
            low.append(f"진단의 원리: {code}의 원리에 확인한 원문이 없음")
        if len({findings[x].get("위치") for x in linked}) < 2:
            low.append(f"증상의 폭: {code}가 서로 다른 위치의 발견을 두 개 이상 묶지 않음")
    if supported * 2 < len(diagnoses):
        low.append(f"확인: 진단 {len(diagnoses)}개 중 지지되거나 일부 지지된 것이 {supported}개")
    loose = [code for code, fields in findings.items()
             if fields.get("심각도") in ("차단", "높음") and code not in covered
             and not fields.get("묶지 않은 이유")]
    if loose:
        low.append("큰 문제의 설명: 진단에 묶이지 않고 이유도 없는 차단·높음 " + ", ".join(loose))
    return low


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", type=Path)
    parser.add_argument("--floor", action="store_true", help="품질 하한에 모자란 기준도 보여 준다")
    args = parser.parse_args(argv)
    try:
        issues, count = check(args.report)
        low = shortfalls(args.report) if args.floor else []
    except (OSError, UnicodeError) as error:
        print(f"보고서를 읽지 못함: {error}", file=sys.stderr)
        return 2
    for issue in issues:
        print(f"- {issue}", file=sys.stderr)
    for shortfall in low:
        print(f"- 하한 미달 | {shortfall}", file=sys.stderr)
    print(f"발견 {count}건 검사, 문제 {len(issues)}개" + (f", 모자란 기준 {len(low)}개" if args.floor else ""))
    if args.floor and not low:
        print("셀 수 있는 기준은 채움. references/floor.md의 읽어서 판정하는 기준이 남음")
    return 1 if issues or low else 0


if __name__ == "__main__":
    raise SystemExit(main())
