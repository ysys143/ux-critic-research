#!/usr/bin/env python3
"""문헌 링크 카탈로그를 찾아본다. 네트워크에 접속하지 않는다."""
import argparse
import json
import sys
from pathlib import Path

REFERENCES = Path(__file__).resolve().parent.parent / "references"
CATALOG = REFERENCES / "catalog.json"
NAVIGATION = REFERENCES / "navigation.json"


def load(path=CATALOG):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def problems(data, navigation):
    """카탈로그와 구간 안내의 구조 문제를 문장 목록으로 돌려준다."""
    found = []
    entries = data["entries"]
    ids = [e["id"] for e in entries]
    if set(navigation) != set(ids):
        found.append("구간 안내와 카탈로그의 글 목록이 다름")
    for slug, nav in navigation.items():
        if [s["section"] for s in nav["sections"]] != list(range(1, len(nav["sections"]) + 1)):
            found.append(f"{slug}: 구간 번호가 이어지지 않음")
        if set(nav["inbound"]) != {other for other, n in navigation.items() if slug in n["outbound"]}:
            found.append(f"{slug}: 들어오는 링크가 나가는 링크와 맞지 않음")
    if data["count"] != len(entries):
        found.append(f"count는 {data['count']}인데 항목은 {len(entries)}개")
    if len(set(ids)) != len(ids):
        found.append("중복된 id가 있음")
    for e in entries:
        for field in ("title", "authors", "url", "question", "tags", "related"):
            if not e.get(field):
                found.append(f"{e['id']}: {field} 비어 있음")
        if e.get("url") != f"{data['url_prefix']}{e['id']}/":
            found.append(f"{e['id']}: 공식 URL 형식이 아님")
        for other in e.get("related", []):
            if other not in ids or other == e["id"]:
                found.append(f"{e['id']}: 잘못된 관련 링크 {other}")
    return found


def search(entries, navigation, words=(), tag=None):
    """모든 단어를 포함하는 항목을 고른다. 구간 키워드도 본다. 태그는 정확히 일치해야 한다."""
    words = [w.casefold() for w in words]
    hits = []
    for e in entries:
        text = " ".join([e["id"], e["title"], e["question"], *e["authors"], *e["tags"]])
        text = " ".join([text, *(k for s in navigation[e["id"]]["sections"] for k in s["keywords"])]).casefold()
        if (tag is None or tag in e["tags"]) and all(w in text for w in words):
            hits.append(e)
    return hits


def line(e):
    return f"{e['id']}\n  {e['title']} / {', '.join(e['authors'])}\n  {e['url']}\n  질문: {e['question']}"


def matching_sections(nav, words):
    """찾는 단어가 키워드에 들어 있는 구간."""
    words = [w.casefold() for w in words]
    return [s for s in nav["sections"] if any(w in " ".join(s["keywords"]).casefold() for w in words)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("find", help="단어나 태그로 후보 찾기(생략하면 전체)")
    find.add_argument("words", nargs="*")
    find.add_argument("--tag")
    find.add_argument("--json", action="store_true")
    show = sub.add_parser("show", help="한 항목과 관련 링크 보기")
    show.add_argument("id")
    sub.add_parser("tags", help="태그별 항목 수")
    sub.add_parser("check", help="카탈로그 구조 검사")
    args = parser.parse_args(argv)
    data = load()
    entries = data["entries"]
    navigation = load(NAVIGATION)

    if args.command == "find":
        hits = search(entries, navigation, args.words, args.tag)
        if args.json:
            print(json.dumps(hits, ensure_ascii=False, indent=2))
        else:
            for e in hits:
                print(line(e))
                for s in matching_sections(navigation[e["id"]], args.words)[:3]:
                    print(f"  구간 {s['section']}: {', '.join(s['keywords'])}")
            print(f"후보 {len(hits)}건. 원문을 직접 확인하기 전에는 근거로 인용하지 마세요.")
        return 0 if hits else 1
    if args.command == "show":
        by_id = {e["id"]: e for e in entries}
        if args.id not in by_id:
            print(f"없는 id: {args.id}", file=sys.stderr)
            return 2
        e = by_id[args.id]
        print(line(e))
        print(f"  태그: {', '.join(e['tags'])}\n관련 후보:")
        for other in e["related"]:
            print(f"- {other}: {by_id[other]['title']} ({by_id[other]['url']})")
        nav = navigation[args.id]
        outside = [s for s in nav["outbound"] if s not in by_id]
        print(f"원문이 연결한 목록 안의 글: {', '.join(s for s in nav['outbound'] if s in by_id) or '없음'}")
        print(f"이 글을 연결한 목록 안의 글: {', '.join(nav['inbound']) or '없음'}")
        print(f"원문이 연결한 목록 밖의 글({data['url_prefix']}<이름>/): {', '.join(outside) or '없음'}")
        print("구간별 키워드:")
        for s in nav["sections"]:
            print(f"{'  ' * s['level']}- {s['section']}: {', '.join(s['keywords'])}")
        return 0
    if args.command == "tags":
        counts = {}
        for e in entries:
            for tag in e["tags"]:
                counts[tag] = counts.get(tag, 0) + 1
        for tag, n in sorted(counts.items()):
            print(f"{tag}\t{n}")
        return 0
    found = problems(data, navigation)
    for item in found:
        print(item, file=sys.stderr)
    print(f"항목 {len(entries)}개, 문제 {len(found)}개")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
