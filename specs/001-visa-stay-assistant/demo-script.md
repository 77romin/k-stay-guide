# Demo video (final, 2:14) — 2026-12-10 17:15

Built by Playwright screen recording + slides + TTS narration, composed with ffmpeg.
Order: 기획 배경 → 문제 정의·기능 → 기술 스택 → 아키텍처 → 문제와 해결 → 사용 흐름 → 마무리.

| # | Scene | Narration (KO) |
|---|---|---|
| s1 | 기획 배경 | 한국에서 일하는 E-9 근로자와 D-2 유학생은 시간제취업 허가, 사업장 변경, 주소 신고 같은 체류 규칙을 지켜야 합니다. 하지만 규칙은 한국어 매뉴얼과 법령에만 있어서, 커뮤니티의 잘못된 경험담을 믿었다가 과태료나 체류 불이익을 받기도 합니다. |
| s2 | 문제 정의와 기능 | 그래서 K-Stay Guide를 만들었습니다. 모국어로 물으면 한국 공식 문서를 찾아 같은 언어로 답하고, 문장마다 근거를 답니다. 근거를 누르면 원본 문서 위에 하이라이트가 표시되고, 커뮤니티 경험담은 가명 처리해 비공식으로 따로 보여 줍니다. 새 공지는 매일 반자동으로 수집합니다. |
| s3 | 기술 스택 (docs/diagrams/stack.png) | 기술 스택입니다. 검색은 AutoRAG Agent가, 언어 처리와 답변은 Qwen이 맡습니다. Qwen 3.8 flash가 한국어 질의를, Qwen 3.7 plus가 근거 기반 답변과 재정렬을 합니다. 서버는 FastAPI, 원본 표시는 pdf.js와 hwp.js입니다. |
| s4 | RAG 아키텍처 (docs/diagrams/architecture.png) | 아키텍처입니다. Qwen이 질문을 한국 행정 질의로 바꾸고, AutoRAG 하이브리드 검색으로 근거를 찾아 빠른 답변을 먼저 보냅니다. 이어서 AutoRAG Agent가 정밀 검색을 하고, Qwen 재정렬로 답변을 보정합니다. 수집기는 사람이 승인한 공지만 다시 색인합니다. |
| s5 | 문제와 해결 | 세 가지 문제를 해결했습니다. 외국어 질문을 그대로 검색하면 근거를 거의 못 찾아서, 한국어 행정 질의로 바꿔 recall을 0.15에서 0.50으로 올렸습니다. 계절근로자 기준은 첨부 PDF 안에 있어서 첨부를 내려받아 색인했습니다. 하이코리아 매뉴얼은 배포용 HWP라 열리지 않아, 브라우저에서 복호화해 원본 위에 표시했습니다. |
| s6 | 사용 흐름 데모 (화면 녹화) | 사용 흐름입니다. 베트남 유학생이 베트남어로 아르바이트 시간을 묻습니다. 원문 그대로 검색하면 근거를 놓치지만, K-Stay는 Qwen의 한국어 질의로 AutoRAG가 매뉴얼을 찾아 베트남어로 답합니다. 오른쪽에 Qwen과 AutoRAG 호출 과정이 보이고, 빠른 답변 뒤 AutoRAG Agent가 정밀 검색을 이어 갑니다. 근거를 누르면 원본 공식 문서 위에 해당 문장이 하이라이트됩니다. 화면은 네 개 언어로 바꿀 수 있고, 수집함에서는 Qwen이 요약한 새 공지를 확인하고 승인합니다. |
| s7 | 평가와 마무리 | 네 개 언어 서른 문항 평가에서 답변 정확도 0.85, 개인정보 노출 0건이었습니다. Qwen과 AutoRAG Agent로 만든 K-Stay Guide였습니다. |

Demo scene: VI question + D-2 → compare panel (plain RAG misses, K-Stay cites) → answer + AutoRAG trace (Qwen models,
autorag lite retrieve, Agent refine bar) → seasonal-worker citation opens the original PDF with highlights → UI language
switch (vi/en) → /collect inbox, Qwen-summarized notice preview with matched lines.
