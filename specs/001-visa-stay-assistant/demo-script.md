# Demo video script (≤ 3:00) — revised 2026-12-10 16:55

Record 1440×900 (Chrome, zoom 100%). Never show `.env`, a terminal, raw community snapshot files,
the bookmarks bar or other tabs. Waiting time is cut in editing (jump cuts marked ✂).

| Time | Screen / action | Narration (KO) |
|---|---|---|
| 0:00–0:15 | `/` landing hero, slow scroll to the problem line | 한국의 E-9 근로자와 D-2 유학생은 시간제취업 허가, 사업장 변경, 15일 내 주소 신고 같은 체류 규칙을 지켜야 하지만, 규칙은 한국어 매뉴얼과 법령에만 있습니다. |
| 0:15–0:50 | `/app` → VI chip "Visa D-2 được làm thêm bao nhiêu giờ mỗi tuần?" + D-2 → 질문 보내기. ✂ wait. Compare panel, key fact, answer with [n] | 베트남어로 묻습니다. 위쪽은 같은 AutoRAG 색인을 질문 원문 그대로 검색한 결과로, 근거를 놓칩니다. K-Stay는 Qwen이 한국어 행정 질의로 바꿔 AutoRAG Agent로 찾고, 베트남어로 답하며 문장마다 근거 번호를 답니다. |
| 0:50–1:10 | Side panel "AutoRAG 실행 과정" (qwen3.8-flash · autorag lite retrieve · qwen3.7-plus, timings); blue bar "AutoRAG Agent가 정밀 검색 중 · …" | 빠른 답변이 약 10초에 먼저 나오고, 그동안 AutoRAG Agent가 정밀 검색을 이어갑니다. 진행 상황이 실시간으로 보입니다. |
| 1:10–1:30 | Click citation [n] → original HWP manual with yellow evidence. ✂ then the green bar "Agent 정밀 검색으로 …" | 근거를 누르면 하이코리아 원본 매뉴얼이 그대로 열리고 근거 문장이 노랗게 표시됩니다. 정밀 검색이 끝나면 Qwen 재정렬로 근거를 다시 확인해 답을 보정합니다. |
| 1:30–2:00 | New question (KO) "계절 근로자 숙소 위반 기준이 뭔가요" → 4 criteria → click citation → original PDF with yellow boxes | 이 기준은 게시판 글이 아니라 첨부 PDF 안에 있습니다. 수집기가 첨부를 내려받아 색인했고, 원본 PDF 위에 근거가 표시됩니다. |
| 2:00–2:25 | `/collect`: candidates table → click a title → attached PDF preview → point at "승인하기"; archive row "계절근로자 숙소 기준 위반 신고 안내" | 매일 아침 하이코리아와 법무부 공지를 찾아 Qwen이 요약한 후보를 표로 제안합니다. 사람이 원문을 보고 승인한 것만 AutoRAG가 다시 색인합니다. |
| 2:25–2:40 | Back to an answer: community card "비공식" (참여자 A/B) → click → masked snapshot | Reddit·X·Threads 경험담은 가명 처리와 개인정보 마스킹 후 비공식으로만 따로 보여주고, 공식 규정과 다르면 공식이 우선이라고 표시합니다. |
| 2:40–3:00 | `/` landing eval band → closing CTA | 4개 언어 30문항 평가에서 한국어 행정 질의로 recall@5가 0.15에서 0.50으로, 답변 정확도 0.85, 범위 밖 질문 거절 100%, 개인정보 노출 0건. Qwen과 AutoRAG Agent로 만든 K-Stay Guide였습니다. |

## Before recording (5 min)

1. Server running (`/api/health` ok). Ask both questions once to warm up AutoRAG.
2. Chrome: a new window with only `127.0.0.1:8000`, bookmarks bar hidden (⌘⇧B), notifications off.
3. Record with ⌘⇧5 (selected window). Keep raw clips; cut waits in editing.
4. Upload as YouTube "unlisted" or a Google Drive link shared with "anyone with the link"; check playback
   in a private window without logging in. Upload by 17:25; the form closes at 17:40.
