# 챙김 — 부모님 고지서를 쉬운 말로

고지서 사진을 올리면 **무엇인지, 얼마를 언제까지 내는지, 늦으면 얼마가 붙는지, 덜 낼 방법이 있는지**를 큰 글씨 4줄로 알려 줍니다.
기한은 가족이 함께 보는 목록과 휴대폰 달력(7·3·1일 전 알림)에 남습니다.

**바로 써 보기:** https://54-175-40-58.sslip.io — "샘플 고지서로 해 보기"를 누르면 가상 고지서로 전체 흐름을 볼 수 있습니다.

> 법률 자문이 아닙니다. 정확한 내용은 고지서를 보낸 기관에 확인하세요. 샘플 고지서는 모두 지어낸 가상 문서입니다.

| 1. 사진 올리기 | 2. 읽은 내용 확인 | 3. 쉬운 말 4줄 | 4. 우리 집 기한 |
|---|---|---|---|
| ![홈](docs/screens/01-home.jpg) | ![확인](docs/screens/02-confirm.jpg) | ![해설](docs/screens/03-explain.jpg) | ![기한](docs/screens/04-deadlines.jpg) |

## 왜 만들었나 (사회 문제)

- 60세 이상의 23.3%는 기본적인 디지털 기기 조작부터 어려워합니다(제1차 성인디지털문해능력조사, 2025).
- 과태료 감경(사회적 약자 최대 50%, 자진납부 최대 20%, 둘을 함께 받을 수 있음)은 **사전통지서의 의견제출 기한 안에서만** 열립니다. 안내는 고지서 아래 작은 글씨에 있습니다.
- 감경된 금액을 내면 절차가 끝나 의견제출·이의제기를 할 수 없습니다(법 제18조②, 시행령 제3조①5의2호). 억울하면 내기 전에 의견부터 내야 합니다. 챙김은 감경을 안내할 때 이 점도 함께 알립니다.
- 기한을 넘기면 법으로 정해진 가산금이 붙습니다. 과태료는 3%에 매달 1.2%, 지방세는 3%에 매달 0.66%, 건강보험료는 최대 5%입니다.
- 감경이 가장 필요한 사람(저소득층)과 안내를 가장 읽기 어려운 사람이 겹칩니다.

목표는 체납 해소가 아니라 **"내용을 몰라서 기한과 감경을 놓치는 일"을 줄이는 것**입니다. 틀린 기한을 알려 주면 안 알려 주느니만 못하므로, 숫자 정확성을 코드로 강제했습니다. 자세한 근거는 [docs/design.md](docs/design.md)에 있습니다.

## 어떻게 동작하나

```
사진 ─▶ ① 두 번 읽기 (Claude, 원본/흑백 두 이미지·두 프롬프트) ─▶ 두 결과가 다르면 "다시 찍어 주세요"
          │ 주민번호·계좌번호는 가린 뒤 처리, 사진은 저장하지 않음
          ▼
       ② 사람이 확인 ("사진과 같아요") ─▶ 기한을 우리 집 목록(SQLite)에 저장
          ▼
       ③ 해설 (Claude Agent SDK + notice MCP 서버)
          ├─ estimate_penalty : 법령 규칙대로 가산금·감경액 계산 (코드가 계산, Claude는 계산 안 함)
          ├─ retrieve         : Bedrock 지식 기반에서 근거 조문 찾기
          └─ Stop 훅(guards.py): 답의 금액·날짜·전화번호가 고지서나 도구 결과에 없으면 종료를 막고 고치게 함
          ▼
       ④ 큰 글씨 4줄 + 달력 파일(.ics) + 매일 00:10 기한 지남 갱신(systemd 타이머)
```

### 수업 내용과의 연결

| 수업 | 이 프로젝트에서 |
|---|---|
| Day3 Claude | Bedrock Claude Haiku 4.5로 고지서 판독(이미지 입력)과 해설 |
| Day4 RAG / Bedrock KB | 지식 기반 `gachon-genai-24-notice-kb`: 질서위반행위규제법·시행령, 지방세기본법·징수법, 국민건강보험법 조문 24개를 조문 단위로 색인 ([kb/docs](kb/docs)) |
| Day5 MCP + DB | [notice_server.py](notice_server.py): `retrieve`, `estimate_penalty`, `list_household_deadlines` 도구와 SQLite 가족별 기한 DB |
| Day6 MCP | 앱은 Agent SDK에서 stdio로, Claude Code는 [.mcp.json](.mcp.json)으로 같은 서버를 씀 |
| Day7 Hooks | 앱: 숫자 충실성 Stop 훅, MCP 외 도구 차단 PreToolUse 훅, 도구 결과 수집 PostToolUse 훅 ([guards.py](guards.py)). Claude Code: 공유 AWS 계정 삭제 명령 차단 훅 ([.claude/hooks](.claude/hooks/protect-shared-aws.py)) |
| Day8 Skills | [notice-explain](.claude/skills/notice-explain/SKILL.md): 해설 규칙(앱이 이 파일을 시스템 프롬프트로 읽음). [reduction-check](.claude/skills/reduction-check/SKILL.md): 가족 상황으로 감경·분할납부 해당 여부 점검표 |

## 검증 결과

마지막 확인: **2026-12-12 16:55 (KST)**, 공개 주소에서 샘플 전체 흐름 동작 확인.

- **샘플 6장 평가** ([eval/results.md](eval/results.md), `python eval_samples.py --explain`): 판독 21/21 정확, 두 번 읽기 불일치 0. 해설 5건 모두 정확히 4줄, 근거 없는 숫자 0, 숫자 차단 0회. 법원 지급명령은 지원하지 않는 문서로 거절.
- **실제 차단 사례:** 개발 중 Claude가 "12월 31일", "1,680원", 감경액 "20,000원"을 직접 지어내거나 계산했을 때 Stop 훅이 막았고, 도구 결과의 숫자로 고쳐졌습니다.
- **자동 테스트** 181개 (`pytest`): 금액·날짜 정규화, 가산금 계산(법령 예시값), 가드, 주민번호 저장 금지, KB 폴백, 판독 비교, 훅.

## 알려진 한계

- **숫자 외 사실은 검사하지 않습니다.** 예를 들어 위반 내용을 반대로 바꿔 말하는 실수는 훅이 못 잡습니다. 그래서 '무엇' 줄에는 종류와 제목만 쓰게 했습니다.
- 지원 문서는 과태료·지방세·건강보험료뿐입니다. 국세·법원 문서·요금 청구서는 설명하지 않습니다.
- 지방세 매달 가산세의 45만 원 기준은 세목별인데, 고지서 합계로 계산하므로 실제보다 조금 클 수 있습니다(화면에 안내).
- 수업 계정 권한 때문에 모델은 Claude Haiku 4.5만 씁니다. 지식 기반은 IAM 역할 생성이 막혀 있어 콘솔에서 만들었습니다.
- 서버 주소는 EC2 공인 IP에서 나옵니다(Elastic IP 없음). 인스턴스를 **중지 후 시작**하면 주소가 바뀝니다. 재부팅은 괜찮습니다.
- 사용 한도: 같은 사용자 하루 20건, 전체 하루 300건, 동시 처리 2건.

## 직접 실행

```bash
# Amazon Linux 2023, Python 3.12, AWS 자격증명(Bedrock 호출 권한) 필요
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m pytest -q                       # 테스트 (AWS 호출 없음)
export CLAUDE_CODE_USE_BEDROCK=1 AWS_REGION=us-east-1 CHAENGGIM_KB_ID=<지식 기반 ID>
.venv/bin/streamlit run app.py                     # http://127.0.0.1:8501
```

- 지식 기반 문서 올리기·색인: `python kb.py sync <KB_ID> <버킷>` (삭제는 하지 않음). KB ID가 없으면 로컬 색인(`python kb.py build`)으로 대신 찾습니다.
- 서버 배포: [deploy/](deploy) 의 systemd 파일(앱, 매일 타이머)과 Caddy(HTTPS 자동 발급, `주소 { reverse_proxy 127.0.0.1:8501 }`).

## 개인정보

- 고지서 사진은 메모리에서만 처리하고 저장하지 않습니다. 주민등록번호는 뒷자리, 계좌·카드번호는 끝 4자리만 남기고 가립니다.
- 저장하는 것은 종류·금액·기한·문의 전화뿐이며, 가족 목록은 추측하기 어려운 주소(`?h=…`)로만 열립니다.
