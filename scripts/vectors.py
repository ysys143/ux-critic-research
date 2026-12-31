#!/usr/bin/env python3
"""함께 제공하는 문헌 벡터를 검증하고 탐색한다. 모델은 이 패키지에 없다.

check와 similar는 표준 라이브러리만 쓴다. search는 이미 설치된 고정 모델로 질의만
임베딩한다. 어느 명령도 파일을 내려받거나 저장하지 않는다.
종료 코드: 0 성공, 2 벡터·모델·입력 오류.
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys
from array import array
from pathlib import Path

import catalog

VECTORS = Path(__file__).resolve().parent.parent / "vectors"
MODEL = "nvidia/Nemotron-3.5-Embed-1B-BF16"
REVISION = "ab4d88adee8bd90a9435da5cc3c44088d9e9faa1"
DIMENSION = 2048
PREFIXES = {"query": "query: ", "passage": "passage: "}
MAX_TOKENS = 32768
WEAK = 0.4  # similar에만 쓰는 참고 기준. 근거는 references/vectors.md
SPEC = {
    "format": "ux-critic-vectors/1",
    "model": MODEL,
    "revision": REVISION,
    "dimension": DIMENSION,
    "dtype": "float32-le",
    "pooling": "mean",
    "normalization": "l2",
    "similarity": "inner-product",
    "prefixes": PREFIXES,
    "url_prefix": "https://www.nngroup.com/articles/",
    "row_fields": ["id", "section", "paragraph"],
}
# 고정 리비전에서 임베딩 결과를 좌우하는 파일의 SHA-256
MODEL_FILES = {
    "1_Pooling/config.json": "6dcf44c2f7e7878ac0ee2e992c8e7d1f6812e12724b00d1d0cb0fa3336f07f0d",
    "chat_template.jinja": "7fb10981445a4370aa951758f066ddbd1846fe26da85110f940b1433440d6c55",
    "config.json": "93649248de2170a6921dabf5500a02ec7125f17adf16eca8da7faa4fed24f5ff",
    "config_sentence_transformers.json": "f38c4712d0f1d622942eb62421e85b3a67a399ce439f219af90c4ae405ad1e85",
    "model-00001-of-00001.safetensors": "ad3e1b8bbda04bbd8c969f19df0b66ea672f915f624800ba0b982c5c01bf92af",
    "model.safetensors.index.json": "602eb69930934b8f0a839b3522ae0a2a5cc081be972ed0cdc39dad3edc8fb3af",
    "modules.json": "21ddb3037a55ebf4549eb5c1dc44c3f28f10b56ec7f1335c92fd90e5b30d88ac",
    "processor_config.json": "a06f54b1cdc97ba9f114b9fa304c554ebfd2385ddbc3ffe5247d8e3782642c34",
    "sentence_bert_config.json": "4be9f1206a84977b5aba5ec02aeb9159e48df30e53296ab82419b1e438d94b8a",
    "tokenizer.json": "b78fc125e4896d169ab6683914ba1e9515eed36a65faffa2421d4cdb3061de02",
    "tokenizer_config.json": "384291712b80958e8c039a8c8afc318a11b0a7d7231f082381050f9a0ea6cad0",
}


class Problem(Exception):
    """사용자가 고칠 수 있는 벡터·모델·입력 오류."""


def dot(a, b):
    return math.fsum(x * y for x, y in zip(a, b))


def load(folder):
    """검증을 모두 통과한 (행 목록, 벡터 목록)만 돌려준다."""
    folder = Path(folder)
    names = {p.name for p in folder.iterdir()} if folder.is_dir() else set()
    if names - {"LICENSE"} != {"manifest.json", "vectors.f32"}:
        raise Problem(f"벡터 디렉터리에는 manifest.json과 vectors.f32가 있어야 하고, 그 밖에는 LICENSE만 둘 수 있습니다: {sorted(names)}")
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except ValueError as error:
        raise Problem(f"manifest.json을 읽지 못했습니다: {error}") from error
    if not isinstance(manifest, dict) or set(manifest) != {*SPEC, "count", "sha256", "rows"}:
        raise Problem("manifest.json의 항목이 명세와 다릅니다")
    for key, expected in SPEC.items():
        if manifest[key] != expected:
            raise Problem(f"{key} 불일치: 다른 모델이나 설정의 벡터는 별도 색인이 필요합니다")
    rows = manifest["rows"]
    known = {e["id"] for e in catalog.load()["entries"]}
    for row in rows if isinstance(rows, list) else [None]:
        valid = isinstance(row, list) and len(row) == 3 and isinstance(row[0], str) and row[0] in known
        if not valid or type(row[1]) is not int or type(row[2]) is not int or row[1] < 1 or row[2] < 0:
            raise Problem("rows에 잘못된 문헌 id나 위치가 있습니다")
    places = {tuple(row) for row in rows}
    if not rows or manifest["count"] != len(rows) or len(places) != len(rows):
        raise Problem("행 수가 맞지 않거나 위치가 중복됩니다")
    if any((slug, section, 0) not in places for slug, section, _ in places):
        raise Problem("구간 벡터가 없는 문단이 있습니다")
    data = (folder / "vectors.f32").read_bytes()
    if len(data) != len(rows) * DIMENSION * 4 or hashlib.sha256(data).hexdigest() != manifest["sha256"]:
        raise Problem("vectors.f32의 크기나 SHA-256이 다릅니다")
    values = array("f")
    values.frombytes(data)
    if sys.byteorder == "big":
        values.byteswap()
    vectors = [values[i : i + DIMENSION] for i in range(0, len(values), DIMENSION)]
    for vector in vectors:
        if not abs(math.sqrt(dot(vector, vector)) - 1) < 1e-4:  # NaN도 여기서 걸린다
            raise Problem("유한하고 L2 정규화된 벡터가 아닙니다")
    return rows, vectors


def rank(rows, vectors, query, exclude=None):
    """문헌마다 내적이 가장 큰 위치 하나를 골라 점수순으로 돌려준다."""
    best = {}
    for row, vector in zip(rows, vectors):
        if row[0] != exclude:
            score = dot(query, vector)
            if row[0] not in best or score > best[row[0]][0]:
                best[row[0]] = (score, row)
    return sorted(best.values(), key=lambda item: (-item[0], item[1]))


def similar(rows, vectors, slug, section=None):
    """구간 벡터끼리 비교해 다른 문헌으로 이동한다. 모델이 필요 없다."""
    pairs = [(r, v) for r, v in zip(rows, vectors) if r[2] == 0]
    anchors = [v for r, v in pairs if r[0] == slug and section in (None, r[1])]
    if not anchors:
        raise Problem(f"벡터에 없는 문헌이나 구간입니다: {slug}. catalog.py show로 관련 링크를 보세요")
    best = {}
    for anchor in anchors:
        for score, row in rank(*zip(*pairs), anchor, exclude=slug):
            if row[0] not in best or score > best[row[0]][0]:
                best[row[0]] = (score, row)
    return sorted(best.values(), key=lambda item: (-item[0], item[1]))


def check_model(folder):
    for name, expected in MODEL_FILES.items():
        path = Path(folder) / name
        if not path.is_file():
            raise Problem(f"모델 파일이 없습니다: {name}. references/vectors.md의 설치 안내를 보세요")
        value = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1 << 20), b""):
                value.update(block)
        if value.hexdigest() != expected:
            raise Problem(f"고정한 모델 리비전의 파일이 아닙니다: {name}")


def embed_query(folder, text):
    if not text.strip() or re.match(r"\s*(query|passage)\s*:", text, re.I):
        raise Problem("질의가 비었거나 접두어가 이미 있습니다. 접두어는 자동으로 붙입니다")
    check_model(folder)
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        import torch
        from sentence_transformers import SentenceTransformer
    except ImportError as error:
        raise Problem(f"실행 환경에 필요한 패키지가 없습니다: {error.name}") from error
    device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
    model = SentenceTransformer(
        str(folder),
        device=device,
        local_files_only=True,
        trust_remote_code=False,
        model_kwargs={"dtype": torch.float32 if device == "cpu" else torch.bfloat16},
    )
    if len(model.tokenizer(PREFIXES["query"] + text, truncation=False)["input_ids"]) > MAX_TOKENS:
        raise Problem(f"질의가 {MAX_TOKENS}토큰을 넘습니다")
    vector = model.encode([text], prompt=PREFIXES["query"], convert_to_tensor=True, show_progress_bar=False)
    values = [float(x) for x in vector[0].float().cpu()]
    length = math.sqrt(dot(values, values))
    if len(values) != DIMENSION or not math.isfinite(length) or length == 0:
        raise Problem("질의 벡터의 차원이나 값이 잘못되었습니다")
    return [x / length for x in values]


def show(results, limit, weak=None):
    entries = {e["id"]: e for e in catalog.load()["entries"]}
    for score, (slug, section, paragraph) in results[:limit]:
        entry = entries[slug]
        place = f"구간 {section}" + (f", 문단 {paragraph}" if paragraph else "")
        note = "  관련이 약할 수 있음" if weak is not None and score < weak else ""
        print(f"{score:.4f}  {slug}  ({place}){note}\n  {entry['title']}\n  {entry['url']}")
    print("유사도는 탐색 단서입니다. 원문을 열어 확인하기 전에는 인용하지 마세요.")


def positive(text):
    if int(text) < 1:
        raise ValueError
    return int(text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("check", help="벡터 검증")
    two = sub.add_parser("similar", help="비슷한 문헌 찾기(모델 불필요)")
    three = sub.add_parser("search", help="질의로 찾기(고정 모델 필요)")
    four = sub.add_parser("check-model", help="모델 파일 검증")
    for command in (one, two, three):
        command.add_argument("--vectors", type=Path, default=VECTORS, help="다른 벡터 디렉터리")
    two.add_argument("id")
    two.add_argument("--section", type=positive)
    three.add_argument("query")
    three.add_argument("--model-dir", type=Path, required=True)
    four.add_argument("model_dir", type=Path)
    for command in (two, three):
        command.add_argument("--limit", type=positive, default=5)
    args = parser.parse_args(argv)
    try:
        if args.command == "check-model":
            check_model(args.model_dir)
            print(f"일치: {MODEL}@{REVISION}")
            return 0
        rows, vectors = load(args.vectors)
        if args.command == "check":
            sections = sum(row[2] == 0 for row in rows)
            print(f"벡터 {len(rows)}개(구간 {sections}, 문단 {len(rows) - sections}), 문헌 {len({r[0] for r in rows})}편, 문제 없음")
        elif args.command == "similar":
            show(similar(rows, vectors, args.id, args.section), args.limit, WEAK)
        else:
            show(rank(rows, vectors, embed_query(args.model_dir, args.query)), args.limit)
    except (Problem, OSError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
