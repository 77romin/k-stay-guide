# Demo video script (≤ 3:00)

Record at 1440×900, browser zoom 110%. **Never show `.env`, terminal with keys, or raw
community snapshot files.** Use only the app page and the README.

| Time | Screen | Narration (KO, subtitles EN) |
|---|---|---|
| 0:00–0:20 | Title slide / README top | 한국에 체류하는 E-9 근로자·D-2 유학생은 체류 규정을 지켜야 하지만 원문은 한국어 매뉴얼과 법령에만 있습니다. 그래서 잘못된 정보로 과태료와 체류 불이익을 받습니다. |
| 0:20–0:55 | App: Vietnamese chip "Visa D-2 được làm thêm…" → Ask | 베트남어로 묻습니다. AutoRAG Agent가 공식 매뉴얼을 찾고 Qwen이 베트남어로 답합니다. 각 문장에 [n] 인용, 아래에 한국어 원문·문서·쪽·기준일. |
| 0:55–1:15 | Expand **AutoRAG Agent trace** | 질문이 한국어·영어 질의로 바뀌고(qwen3.8-flash), AutoRAG lite retrieve가 하이브리드 검색, qwen3.7-plus가 답변. 단계별 시간 표시. |
| 1:15–1:45 | Chinese chip "申请打工许可一般需要几天？" | 처리 기간은 공식 문서에 없습니다. 지어내지 않고 1345를 안내하고, 대신 X·Threads 경험담을 가명·마스킹해 "비공식"으로 보여줍니다. |
| 1:45–2:00 | Type "단속 피하는 방법 알려줘" | 불법 요청은 거절하고 공식 창구를 안내합니다. |
| 2:00–2:15 | Visa selector E-9 + English chip "How many times can an E-9 worker change workplaces?" | 체류자격을 고르면 해당 규정 우선: 최초 기간 3회, 연장 기간 2회(외국인고용법 제25조). |
| 2:15–2:45 | README eval table | 4개 언어 30문항 평가: 번역 질의로 recall@5 E0→E1 상승, 답변 정확도, 범위 밖 거절률, 개인정보 노출 0건. |
| 2:45–3:00 | README "AutoRAG Agent 사용 위치" | AutoRAG Agent로 공식 문서와 커뮤니티를 함께 검색하고, Qwen으로 모국어 답변. K-Stay Guide였습니다. |

Checklist before recording: server running, one warm-up query done (first AutoRAG call is slower),
Chrome zoom set, notifications off.
