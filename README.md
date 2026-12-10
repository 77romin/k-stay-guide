<div align="center">

<img src="src/kstay/web/brand/icon-512.png" alt="K-Stay Guide 로고" width="160" />

# K-Stay Guide

**모국어로 묻고, 한국 공식 문서로 답하는 체류 Q&A**

외국인 근로자(E-9)·유학생(D-2)의 체류 질문에 베트남어·영어·중국어·한국어로 답하고,
모든 문장에 공식 문서 근거를 달아 원본 위에 하이라이트하는 RAG 서비스

`다국어 RAG` · `AutoRAG Agent` · `Qwen` · `근거 인용` · `원본 PDF·HWP 하이라이트` · `반자동 수집`

![Python](https://img.shields.io/badge/Python_3.12-3776AB?logo=python&logoColor=white)
![uv](https://img.shields.io/badge/uv-DE5FE9?logo=uv&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![AutoRAG Agent](https://img.shields.io/badge/AutoRAG_Agent_2.x-1F2937)
![Bun](https://img.shields.io/badge/Bun-000000?logo=bun&logoColor=white)
![Qwen](https://img.shields.io/badge/Qwen_API-615CED)
![Qwen3 Embedding](https://img.shields.io/badge/Qwen3--Embedding--0.6B-615CED)
![pdf.js](https://img.shields.io/badge/pdf.js-E34F26?logo=mozilla&logoColor=white)
![hwp.js](https://img.shields.io/badge/hwp.js-2B6CB0)
![Playwright](https://img.shields.io/badge/Playwright-2EAD33?logo=playwright&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?logo=pytest&logoColor=white)

Build with Qwen: AutoRAG Hackathon 2026 · Track 2 (자유 아이디어) · [데모 영상 (YouTube)](https://youtu.be/FD0byvUiD2c)

<img src="docs/screenshots/qa-answer.png" alt="베트남어 질문에 공식 근거를 인용해 답한 화면" />

</div>

## 왜 만들었나

한국에서 일하는 E-9 근로자와 D-2 유학생은 시간제취업 허가, 사업장 변경 횟수, 체류지 변경 신고,
체류기간 연장 같은 규칙을 지켜야 합니다. 그런데 규칙은 한국어로 된 수백 쪽짜리 하이코리아
매뉴얼(배포용 HWP)과 법령 PDF에만 있습니다. 그래서 SNS나 지인의 부정확한 정보에 기대게 되고,
신고 기한을 놓치거나 허가 없이 일해 과태료나 체류 불이익을 받습니다. 공식 문서에는 규정만 있고
"실제로 얼마나 걸렸는지" 같은 경험은 커뮤니티에 흩어져 있습니다.

K-Stay Guide는 이 문제를 이렇게 풉니다.

- **모국어로 묻고 같은 언어로 답합니다.** Qwen이 질문을 한국 행정 용어로 바꿔 AutoRAG로 찾습니다.
  외국어 질문을 그대로 검색할 때 0.15였던 recall@5가 0.50으로 오릅니다.
- **지어내지 않습니다.** 모든 문장에 문서명·쪽·기준일이 달린 근거를 붙이고, 근거가 없으면
  1345·하이코리아로 안내합니다.
- **근거를 직접 확인할 수 있습니다.** 근거를 누르면 원본 PDF·HWP 위에 해당 문장이 표시됩니다.
- **경험담은 비공식으로 분리합니다.** Reddit·X·Threads 글은 가명 처리·개인정보 마스킹 후 따로
  보여 주고, 공식 규정과 다르면 공식 규정이 우선임을 표시합니다.
- **새 공지를 놓치지 않습니다.** 매일 하이코리아·법무부 공지와 첨부를 Qwen이 요약해 제안하고,
  사람이 승인한 것만 다시 색인합니다.

## 사용 흐름

| 1. 랜딩 | 2. 모국어로 질문 → 근거 인용 답변 |
|---|---|
| ![랜딩](docs/screenshots/landing-desktop.png) | ![답변](docs/screenshots/qa-answer.png) |
| **3. 근거 클릭 → 원본 문서 하이라이트** | **4. 커뮤니티 근거(비공식) → 스냅샷 하이라이트** |
| ![근거 뷰어](docs/screenshots/qa-evidence.png) | ![커뮤니티 근거](docs/screenshots/community-evidence.png) |
| **5. 화면 4개 언어 전환 (EN 예시)** | **6. 수집함: Qwen 요약 제안 → 승인 → 재색인** |
| ![영어 UI](docs/screenshots/i18n-en-answer.png) | ![수집함](docs/screenshots/collect-desktop.png) |

## 기술 스택

![K-Stay Guide 기술 스택](docs/diagrams/stack.png)

Python 3.12 + uv · FastAPI/uvicorn(SSE) · vanilla HTML/JS(taste-skill 디자인) · AutoRAG Agent 2.x CLI(Bun) ·
Qwen API(qwen3.8-flash / qwen3.7-plus / qwen3.8-max) · pdf.js · hwp.js · Playwright · pytest · ruff · Penpot.
그림 원본: [`docs/diagrams/stack.html`](docs/diagrams/stack.html) ([stack-diagram](https://github.com/caru-ini/stack-diagram)으로 제작)

## RAG 아키텍처

![K-Stay Guide RAG 아키텍처](docs/diagrams/architecture.svg)

수집(매일 공지 스캔 → Qwen 요약 제안 → 사람 승인 → 재색인) → AutoRAG 하이브리드 인덱스 →
질문 처리(전처리·가드·lite 검색 → 약 10초 안에 DRAFT → Agent 정제·rerank → FINAL) → 근거 뷰어·평가.
([diagram-design](https://github.com/cathrynlavery/diagram-design) 스타일로 제작)

## 데모

데모 영상(3분 이하): [https://youtu.be/FD0byvUiD2c](https://youtu.be/FD0byvUiD2c)

`http://localhost:8000`에서 질문 → 답변 카드(인용) → 커뮤니티 카드 → **AutoRAG Agent trace**
패널(검색 엔진, 한국어/영어 질의, 사용 모델, 단계별 시간)을 확인할 수 있습니다.

## AutoRAG Agent 사용 위치

| 위치 | 역할 |
|---|---|
| [`scripts/make_autorag_config.py`](scripts/make_autorag_config.py) | 프로젝트 전용 AutoRAG 설정 생성: 공식 문서 + 커뮤니티 스냅샷을 searchPaths로, Qwen을 chat·Jev 모델로, 웹 검색 off |
| `autorag refresh` | 공식 HWP/PDF와 스냅샷을 파싱(kordoc)·색인(MinSync dense + BM25) |
| [`src/kstay/retriever.py`](src/kstay/retriever.py) `lite_retrieve` | **서비스 기본 경로**: `autorag lite retrieve` 하이브리드 검색(약 2초) → 줄 범위·쪽 번호가 붙은 원문 구절 |
| [`src/kstay/retriever.py`](src/kstay/retriever.py) `search` | **Agent 모드**(`mode: "agent"`): `autorag search` 라이브러리언 에이전트 루프(Qwen이 검색·열람·큐레이션) |
| [`src/kstay/pipeline.py`](src/kstay/pipeline.py) | 공식(한국어 질의)과 커뮤니티(영어 질의) 검색을 병렬로 실행하고 출처 경로로 분리 |

## 사용 모델 (Qwen API, OpenAI 호환)

| 모델 | 용도 |
|---|---|
| `qwen3.8-flash` | 질문 언어 감지와 한국어·영어 검색 질의 생성, 불법 요청 판별, 커뮤니티 글 위험 판별·요약, AutoRAG Agent 모드의 chat·Jev 모델 |
| `qwen3.7-plus` | 근거 구절만 사용한 최종 답변 생성(JSON 계약: found / answer / citations) |
| `qwen3.8-max` | 평가 채점(answer correctness judge) |
| Qwen3-Embedding-0.6B (로컬, MinSync) | 문서 임베딩. 원문이 외부로 나가지 않음 |

## 검색 정확도: 평가 결과

평가셋 `data/eval/qa.jsonl`: 4개 언어 30문항(범위 내 20, 범위 밖 5, 커뮤니티 5).
정답 근거는 문서와 핵심 구절로 지정했고, 실행 방법은 `uv run python scripts/eval.py`입니다.

| 구성 | 검색 질의 | recall@5 | MRR | 답변 정확도 | 범위 밖 거절 | 같은 언어 응답 | 커뮤니티 관련성 | 개인정보 노출 | 응답 시간(중앙값) |
|---|---|---|---|---|---|---|---|---|---|
| E0 (baseline) | 질문 원문 그대로 | 0.15 | 0.09 | – | – | – | – | – | – |
| **E1 (서비스)** | **Qwen 번역 한국어 질의** | **0.50** | **0.36** | **0.85** | **1.00** | **1.00** | **0.80** | **0** | **11.7초** |

- 다국어 질문을 Qwen으로 한국어 행정 용어 질의로 바꾸자 recall@5가 **3.3배**(0.15→0.50) 올랐습니다.
- recall@5는 "정답 문서와 핵심 구절이 상위 5개 원문 안에 그대로 있는가"로 엄격하게 쟀습니다.
  목표(0.80)에는 아직 못 미칩니다. 답변 정확도는 qwen3.8-max 채점으로 0.85입니다.
- 실행 기록: [`experiments/LOG.md`](experiments/LOG.md)

## 데이터 수집 (반자동: 제안 → 승인 → 아카이브)

`http://localhost:8000/collect` 수집함에서 일반 사용자도 자료를 계속 쌓을 수 있습니다.
**어떤 자료도 사용자가 승인하기 전에는 저장·색인되지 않습니다.**

| 출처 | 수집 방식 | 흐름 |
|---|---|---|
| 하이코리아 공지사항, 법무부 출입국 보도자료·본부 공지 ([`data/collect_sources.yaml`](data/collect_sources.yaml)) | **AI 자동 후보** | 매일 08:00(또는 "지금 찾기") 새 글 목록 확인(robots.txt 준수) → Qwen이 E-9/D-2 관련성 판정·주제·요약 → 후보 표 |
| X · Threads · Reddit | **사용자 수동** | 주제별 검색 바로가기 제공(자동 수집 안 함) → 남길 글의 URL·본문 붙여넣기 → 개인정보 마스킹 후 Qwen이 플랫폼·날짜·주제·요약·위험 표시 → 후보 표 |
| 내가 모은 파일(PDF·HWP·TXT·MD), 메모 | **사용자 수동** | 업로드 → 후보 표 |
| 공식 매뉴얼·법령 ([`data/sources.yaml`](data/sources.yaml)) | 초기 구축 | `scripts/build_corpus.py` |

승인하면 `data/archive/{official,community}/`에 출처 유형·수집 방식(AI 자동/사용자 수동)·원문 링크·
게시일·수집일과 함께 저장되고, AutoRAG가 자동으로 다시 색인합니다. 공식 유형은 답변 근거로
인용되고, 커뮤니티 유형은 "비공식 경험담"으로만 나옵니다. 승인 전 후보는 AutoRAG 검색 경로
밖(`data/collect_inbox/`)에 두어 색인되지 않으며, 거절한 후보는 다시 제안하지 않습니다.
코드: [`src/kstay/collector.py`](src/kstay/collector.py).

## 실행 방법

```bash
# 사전 준비: uv, Bun, AutoRAG Agent CLI (bun install -g @autorag/librarian; autorag -V ≥ 2.17)
cp .env.example .env            # QWEN_API_KEY, QWEN_BASE_URL 입력 (커밋 금지)
uv sync
uv run python scripts/build_corpus.py        # data/sources.yaml의 공식 문서를 data/corpus/official로
uv run python scripts/make_autorag_config.py # .autorag/kstay.config.json 생성
set -a; . ./.env; set +a
AUTORAG_CONFIG=.autorag/kstay.config.json autorag health --json
AUTORAG_CONFIG=.autorag/kstay.config.json autorag refresh --json
uv run uvicorn kstay.server:app --app-dir src --port 8000
```

API: `POST /api/ask {"question": "...", "visa_type": "D-2"|"E-9"|null, "mode": "fast"|"agent"}`
(계약: [`specs/001-visa-stay-assistant/contracts/http-api.md`](specs/001-visa-stay-assistant/contracts/http-api.md)).
테스트는 `uv run pytest -q`로 실행합니다.

## 데이터와 개인정보

- **공식 문서**([`data/sources.yaml`](data/sources.yaml)): 하이코리아 체류·사증민원 자격별
  안내 매뉴얼(공공누리 4유형, 출처 표시, 원문 그대로 인용), 비자 내비게이터, 출입국관리법·
  외국인고용법과 시행령·시행규칙(저작권법 제7조 비보호 저작물). 원본 파일은 저장소에 포함하지
  않습니다.
- **커뮤니티 스냅샷**: 사용자가 글마다 직접 열람·승인한 공개 게시물만 저장했습니다(X·Threads).
  Reddit은 2026년 11월 RSS·신규 API 접근이 종료되어 자동 수집하지 않았습니다. 스냅샷은 제3자
  콘텐츠이므로 **저장소에 재배포하지 않습니다**(`data/community/`는 git-ignored).
- 외부 모델로 보내기 전에 질문과 커뮤니티 글에서 전화번호·이메일·등록번호·여권번호를 마스킹하고,
  작성자 계정은 "참여자 A"로 가명 처리합니다. X·Threads 계정명과 원문 링크는 화면에 표시하지
  않습니다. 체류 위반이 드러나거나 불법 행위를 권하는 글은 제외합니다.
- API 키는 `.env`에만 두고 AutoRAG 설정에는 변수 이름(`apiKeyEnv`)만 기록합니다.

## 기술적 판단 기록

- AutoRAG Agent의 `autorag search`(에이전트 루프)는 정확하지만 1차 답변까지 약 50초가 걸립니다.
  사용자 응답 목표(15초)를 맞추려고 기본 경로는 모델 없이 동작하는 `lite retrieve`로 두고,
  최종 답변만 Qwen이 근거 구절로 작성합니다. 에이전트 루프는 Agent 모드로 남겨 두었습니다.
- MinSync의 SPLADE 희소 인코더가 이 Mac의 Neural Engine 자가 테스트에 실패해(cosine 0.48)
  `minSync.sparse.id = "none"`으로 dense + BM25만 사용합니다.
- Qwen의 사고(thinking) 모드를 끄자 답변 생성이 37초에서 3초로 줄었습니다.

## 고지

이 서비스는 법률 자문이 아닙니다. 최종 확인은 출입국·외국인관서 또는 1345(외국인종합안내센터)에서
하세요.
