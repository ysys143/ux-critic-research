#!/usr/bin/env python3
"""사용 권한이 있는 로컬 .md·.txt 파일에서 단어를 찾는다.

색인이나 사본을 저장하지 않고, 네트워크에 접속하지 않는다.
종료 코드: 0 찾음, 1 찾지 못함, 2 입력 오류이거나 읽지 못한 파일이 있음.
"""
import argparse
import sys
from pathlib import Path

MAX_BYTES = 2_000_000


def files(paths):
    for path in paths:
        if path.is_symlink():
            yield path, "심볼릭 링크"
        elif path.is_dir():
            for child in sorted(path.iterdir()):
                if child.is_symlink() or child.is_dir() or child.suffix.lower() in {".md", ".txt"}:
                    yield from files([child])
        elif not path.is_file():
            yield path, "파일 없음"
        elif path.suffix.lower() not in {".md", ".txt"}:
            yield path, "지원하지 않는 형식"
        elif path.stat().st_size > MAX_BYTES:
            yield path, f"{MAX_BYTES}바이트 초과"
        else:
            yield path, None


def search(paths, words):
    """모든 단어가 들어 있는 줄과, 읽지 못한 파일을 돌려준다."""
    words = [w.casefold() for w in words]
    hits, skipped = [], []
    for path, reason in files(paths):
        if reason is None:
            try:
                rows = path.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeError) as error:
                reason = type(error).__name__
            else:
                hits += [(path, n, r.strip()) for n, r in enumerate(rows, 1) if all(w in r.casefold() for w in words)]
        if reason:
            skipped.append((path, reason))
    return hits, skipped


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("words", nargs="+")
    parser.add_argument("--path", type=Path, action="append", required=True)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--rights-confirmed", action="store_true", help="이 자료를 이용할 권한을 확인했음")
    args = parser.parse_args(argv)
    if not args.rights_confirmed:
        print("자료의 이용 권한을 확인한 뒤 --rights-confirmed를 지정하세요", file=sys.stderr)
        return 2
    if args.limit < 1:
        print("--limit은 1 이상이어야 합니다", file=sys.stderr)
        return 2
    hits, skipped = search(args.path, args.words)
    for path, number, text in hits[: args.limit]:
        print(f"{path}:{number}: {text[:200]}")
    print(f"일치 {len(hits)}줄 중 {min(len(hits), args.limit)}줄 표시, 읽지 못한 파일 {len(skipped)}개")
    for path, reason in skipped:
        print(f"건너뜀: {path} ({reason})", file=sys.stderr)
    return 2 if skipped else 0 if hits else 1


if __name__ == "__main__":
    raise SystemExit(main())
