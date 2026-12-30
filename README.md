# ux-critic-research

웹·앱의 사용성을 근거에 기반해 검토하도록 돕는 에이전트 스킬입니다. 문헌 조사, 코드 정적 검토, 실화면 검토, 종합 감사를 지원하고 보고서 형식과 색 대비를 검사합니다.

**비공식 프로젝트입니다.** Nielsen Norman Group(NN/g)과 제휴하거나 승인·후원을 받지 않았습니다. NN/g의 글은 포함하지 않으며, 62편의 서지사항, 공식 링크, 직접 붙인 검색용 키워드, 글 사이의 링크 관계, 원문에서 계산한 수치 벡터만 제공합니다. 자세한 내용은 [NOTICE.md](NOTICE.md)를 보세요.

## 설치

Python 3.9 이상이 필요합니다. 추가 패키지, 모델, API 키는 필요하지 않습니다.

저장소를 에이전트가 스킬을 읽는 위치에 내려받습니다. Claude Code의 개인 스킬 위치를 예로 들면 다음과 같습니다. 같은 이름의 스킬이 이미 있으면 먼저 확인하세요.

```sh
mkdir -p ~/.claude/skills
git clone https://github.com/ysys143/ux-critic-research.git ~/.claude/skills/ux-critic-research
```

다른 에이전트를 쓴다면 해당 제품의 스킬 디렉터리에 내려받으세요. 제거하려면 내려받은 디렉터리를 지우면 됩니다.

## 사용

에이전트에게 이렇게 요청합니다.

- "삭제 확인 창을 설계할 때 참고할 근거를 조사해 줘."
- "이 폴더의 화면 코드를 UX 관점에서 정적으로 검토해 줘."
- "로컬에서 실행 중인 이 주소의 가입 과정을 감사해 줘."
- "처음 온 사람의 관점으로 구독을 끝내는 흐름을 걸어 보고 막히는 곳을 찾아 줘."
- "코드와 실제 화면을 함께 보는 종합 UX 감사를 해 줘."

실화면 검토에는 에이전트가 쓸 수 있는 브라우저 도구가 필요하며, `ego-browser`가 있으면 먼저 사용합니다. 웹 문헌을 확인하려면 웹 조회 기능이 필요합니다. 둘 다 이 패키지에는 들어 있지 않습니다.

스크립트는 직접 실행할 수도 있습니다.

```sh
python3 scripts/catalog.py find 오류
python3 scripts/catalog.py show slips
python3 scripts/vectors.py similar slips
python3 scripts/contrast.py '#767676' '#fff'
python3 scripts/contrast.py '#000' 'rgba(255, 255, 255, 0.5)' --base '#336699' --kind large-text
python3 scripts/check_report.py examples/report.md
```

## 벡터 탐색

카탈로그의 62편을 임베딩한 벡터가 들어 있어, 추가 설치 없이 한 문헌에서 비슷한 문헌으로 이동할 수 있습니다. 같은 모델을 설치하면 질문으로도 검색할 수 있습니다. 모델은 이 패키지에 없으며 자동으로 내려받지 않습니다. 명세와 설치 방법은 [references/vectors.md](references/vectors.md)에 있습니다.

## 구성

| 경로 | 내용 |
| --- | --- |
| `SKILL.md` | 에이전트가 읽는 시작점 |
| `references/` | 모드별 지침과 링크 카탈로그 `catalog.json`, 구간별 키워드와 글 사이의 링크 `navigation.json` |
| `scripts/` | 카탈로그 찾기, 대비 계산, 보고서 검사, 로컬 자료 찾기, 벡터 탐색 |
| `vectors/` | 문헌의 수치 벡터와 위치 목록 |
| `examples/` | 가상의 화면, 흐름 기록, 감사 보고서 |
| `LICENSE`, `NOTICE.md` | 라이선스, 비공식 고지, 출처와 권리 안내 |
| `tests/` | 표준 라이브러리로 실행하는 테스트 |

## 테스트

```sh
python3 -B -m unittest discover -s tests -v
```

## 한계

- 카탈로그의 링크는 후보입니다. 원문은 바뀌거나 사라질 수 있으므로 인용하기 전에 직접 확인해야 합니다.
- 전문가 검토와 자동 검사는 실제 사용자가 참여하는 조사를 대신하지 못합니다.
- 대비 계산은 `#hex`, `rgb()`, `rgba()`의 단색만 다룹니다. WCAG 적합성 전체를 판정하지 않습니다.
- 보고서 검사는 형식과 근거 연결만 봅니다.
- 스크립트는 네트워크에 접속하지 않지만, 에이전트가 읽은 코드와 화면은 그 에이전트의 모델 제공자에게 전달될 수 있습니다.

## 권리

[MIT License](LICENSE)로 배포합니다. 링크로 연결된 외부 글과 따로 설치하는 모델에는 각 권리자의 조건이 적용됩니다. 자세한 내용은 [NOTICE.md](NOTICE.md)를 보세요.
