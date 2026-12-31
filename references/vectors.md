# 문헌 벡터 탐색

`vectors/`에는 카탈로그의 62편을 임베딩한 수치가 들어 있다. 카탈로그의 태그, 질문, 관련 링크와 웹 검색에 더해 쓰는 보조 수단이며, 없어도 나머지 기능은 동작한다.

모델은 들어 있지 않다. 벡터를 다시 배포하기 전에 [NOTICE.md](../NOTICE.md)의 권리 안내를 읽는다.

## 무엇을 쓸 수 있는지 고르기

| 가진 것 | 할 수 있는 일 |
| --- | --- |
| 이 패키지만 | `catalog.py`와 웹으로 탐색하고, 한 문헌에서 비슷한 문헌으로 이동 |
| 고정 모델도 있음 | 위의 방법과 함께, 질문을 임베딩해 의미로 검색 |

```sh
python3 scripts/vectors.py check
python3 scripts/vectors.py similar slips
python3 scripts/vectors.py search "되돌릴 수 없는 작업의 실수 막기" --model-dir ./model
```

결과가 약하거나 한쪽으로 치우치면 질의를 바꾸고, `similar`와 카탈로그의 관련 링크로 옮겨 가며 다시 찾는다. 문헌을 다시 임베딩할 필요는 없다. 벡터는 이 62편만 다루므로 웹 탐색을 함께 쓴다.

출력되는 구간과 문단 번호는 벡터를 만들 때의 본문 분할 순서이다. 현재 웹 페이지의 문단 번호와 다를 수 있으므로 위치의 단서로만 쓴다. 점수는 정답일 확률이 아니다.

`similar`의 점수가 0.4보다 낮으면 관련이 약할 수 있다는 표시가 붙는다. 62편 각각의 상위 5개를 원문 링크나 카탈로그의 관련 링크와 대조했을 때, 연결된 글의 비율은 0.4 미만에서 7%(14개 중 1개), 0.4~0.5에서 40%, 0.5 이상에서 77%였다. 아무 두 글이나 고르면 11.5%이다. 링크가 없어도 관련될 수 있으므로 참고용이며, 질의로 찾는 `search`의 점수에는 이 기준을 쓰지 않는다.

반드시 원문을 열어 확인한 뒤 인용한다.

## 고정 명세

| 항목 | 값 |
| --- | --- |
| 모델 | `nvidia/Nemotron-3.5-Embed-1B-BF16` |
| 리비전 | `ab4d88adee8bd90a9435da5cc3c44088d9e9faa1` |
| 차원과 형식 | 2048, little-endian float32 |
| 접두어 | 질의 `query: `, 문헌 `passage: ` |
| 풀링 | mean pooling |
| 정규화와 비교 | L2 정규화 후 내적 |
| 최대 입력 | 32768토큰 |

모델 이름, 리비전, 설정 중 하나라도 다르면 로더가 거부한다. 차원이 같더라도 다른 모델의 벡터와 섞을 수 없다. 다른 모델을 쓰려면 이용 권한이 있는 문헌으로 별도의 색인을 만들어야 하며, 이 패키지는 그 기능을 제공하지 않는다.

`vectors/`에는 아래 두 파일과, 있으면 `LICENSE`만 둔다. `vectors.f32`는 행 순서대로 이어 붙인 수치이고, `manifest.json`은 위 명세와 행 수, SHA-256, `[문헌 id, 구간, 문단]` 목록을 담는다. 문단이 0이면 구간 전체의 벡터이다. 문헌 URL은 `url_prefix`와 id와 `/`를 이어 만든다. 다른 파일이나 항목이 있으면 거부한다. 같은 형식의 다른 디렉터리는 `--vectors`로 지정한다.

## 모델 설치

의미 검색이 도움이 되며 사용자의 기기에서 실행할 수 있다면, 위와 같은 모델의 설치를 권한다. 설치하기 전에 다음을 알리고 승인을 받는다. 승인받지 못하면 설치하지 않고 다른 탐색 방법을 계속 쓴다.

- 가중치만 약 3.1GB이고 실행 패키지의 용량이 추가로 필요하다.
- Hugging Face와 Python 패키지 저장소에 접속한다.
- 모델에는 [OpenMDW 1.1](https://openmdw.ai/license/1-1/) 조건이 적용된다. [모델 카드](https://huggingface.co/nvidia/Nemotron-3.5-Embed-1B-BF16)에서 현재 조건을 확인한다.

승인을 받은 뒤 별도의 가상 환경에 설치한다. 아래 예시는 [uv](https://docs.astral.sh/uv/)를 쓴다.

```sh
uv venv --python 3.12 ./model-env
uv pip install --python ./model-env/bin/python "sentence-transformers[image]>5.4" "transformers==5.20.0"
./model-env/bin/hf download nvidia/Nemotron-3.5-Embed-1B-BF16 \
  --revision ab4d88adee8bd90a9435da5cc3c44088d9e9faa1 \
  --include "*.json" --include "*.jinja" --include "*.safetensors" \
  --local-dir ./model
python3 scripts/vectors.py check-model ./model
./model-env/bin/python scripts/vectors.py search "질문" --model-dir ./model
```

`search`는 실행할 때마다 모델 파일의 SHA-256을 확인하고, 오프라인으로 질의 하나만 임베딩한다.
