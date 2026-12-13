# 챙김 개발 안내

[사용 방법](../README.md) · [설계 기록](design.md) · [테스트와 평가](validation.md) · [배포 점검](../deploy/README.md)

## 먼저 연습 화면을 실행해 보세요

Python 3.12와 `uv`를 사용합니다. 저장소 최상위에서 아래 명령을 실행하면 Windows와 Linux에서 같은 명령으로 앱을 시작할 수 있습니다. 이미 프로젝트용 `.venv`가 있다면 첫 줄은 건너뛰세요.

```sh
uv venv --python 3.12 .venv
uv pip install -r requirements.txt
uv run --offline python -m streamlit run app.py
```

[로컬 화면](http://127.0.0.1:8501/)에서 **예시로 연습하기**를 여세요. 계정 없이 가상 문서의 제목, 기한, 감면 조건과 음성을 살펴볼 수 있습니다. `--offline`은 설치가 끝난 뒤 uv가 패키지를 다시 받지 않도록 하는 옵션입니다. 앱의 네트워크 통신까지 끄지는 않습니다.

| 점검할 일 | 준비물 | 확인 경로 |
|---|---|---|
| 연습 화면과 자동 테스트 | 설치된 Python 패키지. 브라우저 로직 테스트는 Node.js도 사용합니다. | [예시 목록](../examples.py)과 [검증 방법](validation.md) |
| 브라우저에서 전송 전 가림 | 자바스크립트, 웹 워커, WebAssembly를 지원하는 브라우저 | [기기 내 처리](privacy.md)와 [사진 선택 화면](../privacy/index.html) |
| 실제 사진 두 번 판독 | AWS 자격 증명 및 [판독 모델](../pipeline.py)을 호출할 권한 | 미리보기 확인 후 **이대로 고지서 읽기** |
| 추가 해설 | Bedrock 모델 호출, Claude Agent SDK, 검색할 지식 기반 또는 로컬 색인 | 연습용과 과태료를 제외한 납부 문서에서 **자세히 알아보기 → 기한을 넘기면 얼마나 더 붙을까요? → 근거를 찾아 쉬운 말로 더 읽기** |

실제 모델 호출에는 비용이 발생할 수 있습니다. 개인정보가 없는 합성 사진으로 먼저 확인하세요. [연습용 원본](../samples/)과 해시가 일치하는 이미지는 연습 경로를 사용하므로 실제 판독 시험에는 별도로 만든 합성 문서가 필요합니다.

## 실행 환경

| 환경 변수 | 역할 |
|---|---|
| `AWS_REGION` | 기본값은 `us-east-1`입니다. 모델과 지식 기반을 사용할 수 있는 리전을 확인하세요. |
| `CLAUDE_CODE_USE_BEDROCK` | 추가 설명을 Bedrock으로 생성하는 환경에서 `1`로 설정합니다. |
| `CHAENGGIM_KB_ID` | 추가 설명에서 검색할 Bedrock 지식 기반 ID입니다. 미설정 시 [로컬 색인](../kb.py)을 찾습니다. |
| `CHAENGGIM_DB` | SQLite 파일 경로입니다. 기본값은 저장소 아래 `data/chaenggim.db`입니다. 시험에는 별도 파일을 사용하세요. |

`uv run --offline python kb.py build`는 [참고 문서](../kb/docs/)를 바탕으로 `kb/index.json`을 만듭니다. 이 작업과 로컬 검색은 임베딩을 얻기 위해 Bedrock을 호출합니다. 색인 파일만 로컬에 있습니다. `kb.py sync`는 S3에 자료를 올리고 대상 지식 기반의 데이터 소스 설정과 수집 작업에 영향을 줄 수 있으므로 일반 실행에 필요하지 않습니다.

## 화면에서 코드까지

| 사용자가 보는 동작 | 담당하는 코드 |
|---|---|
| 원본에서 세 줄을 선택하고 직접 가리기 | [브라우저 처리](../privacy/capture.js), [종이 위치 보정](../privacy/paper.js), [전송 영역](../privacy/fields.js), [민감정보와 계좌](../privacy/rules.js), [코드 영역](../privacy/codes.js) |
| 확인한 미리보기만 전달하기 | [서버 검증](../privacy_bridge.py)이 JPEG 형식과 허용 필드를 검사합니다. [앱](../app.py)의 `private_reading`은 판독 후 자유 텍스트를 제외하고 제목을 정해진 문구로 바꿉니다. |
| 금액과 날짜의 뜻을 대조하기 | [판독과 단계 판별](../pipeline.py), [숫자 표준화](../canon.py), [가독성 보정](../photo_readability.py), [결과 표시](../presentation.py) |
| 감면과 연체료 확인하기 | [조건별 지원 제도](../reductions.py)와 [기한별 계산](../notice_server.py)은 코드로 실행합니다. 감면 조건은 사용자가 직접 고릅니다. |
| 달력에 넣거나 가족과 기록하기 | [화면과 공유 설정](../family.py), [달력 생성](../pipeline.py), [기한·신청 기록](../notice_server.py), [지난 기한 표시](../jobs/daily.py) |

### 음성 안내를 수정할 때

[안내 문구](../guidance.py)와 [한글 수사·날짜](../speech_numbers.py)를 [음성 조합 모듈](../mobile_voice.py)이 연결합니다. [음원 묶음](../korean_audio.zip)에는 Supertonic 3의 기본 제공 음성으로 미리 합성한 한국어 MP3 조각 168개가 들어 있습니다. 모델 가중치는 포함하지 않습니다. 앱은 완성한 개인별 음성을 별도 파일로 저장하지 않습니다.

- [전기요금 연습 음성](media/electricity-example.mp3)은 2026년 12월 13일을 기준으로 만든 가상 안내입니다. 금액은 48,620원이고 납부기한은 2026년 12월 25일입니다. 안내는 해당 날짜와 현재 날짜의 차이에 따라 달라집니다.
- 문구가 달라지면 음원 파일명에 쓰는 SHA-256 값도 달라집니다. 문구와 [대응 음원 검사](../tests/test_mobile_voice.py)를 함께 확인하세요. 음원이 없거나 재생되지 않으면 기기의 한국어 음성을 시도하며, 지원하지 않는 기기에는 안내를 표시합니다.
- [Supertonic 3 모델 정보](https://huggingface.co/Supertone/supertonic-3)와 [사용 조건](https://huggingface.co/Supertone/supertonic-3/blob/main/LICENSE)을 참고하세요.

## 수업에서 다룬 기술을 어디에 썼나요?

| 수업 | 구현과 경계 |
|---|---|
| Day 3 · Claude | 가린 이미지를 원본 색상과 흑백 등 서로 다른 조건으로 두 번 판독합니다. 두 결과가 일치해도 정확성을 보장하지는 않습니다. |
| Day 4 · RAG | 사용자가 추가 설명을 요청할 때 제도와 약관을 검색합니다. 기본 금액·날짜는 사용자가 대조한 판독값을 사용합니다. |
| Day 5~6 · MCP와 DB | [MCP 서버](../notice_server.py)가 검색, 계산, 감면 판별, 가구 목록 조회 도구를 제공합니다. 앱의 추가 해설은 검색과 계산만 허용하고 목록 조회와 감면 판별 도구를 차단합니다. |
| Day 7 · Hooks | [검사 코드](../guards.py)가 도구 호출과 생성 답변의 숫자·조문을 확인합니다. 근거에 있는 숫자를 잘못 해석하는 오류는 남을 수 있습니다. |
| Day 8 · Skills | [해설 규칙](../.claude/skills/notice-explain/SKILL.md)은 추가 해설의 시스템 프롬프트입니다. [감경 점검표](../.claude/skills/reduction-check/SKILL.md)는 별도 도구 사용 시 참고합니다. 실제 감면 화면은 규칙표를 직접 호출합니다. |

모델의 내부 응답 형식과 실제 결과 화면은 다릅니다. 추가 해설에서 한 달 뒤 총액은 앱이 계산하고, 근거가 불충분한 도움 문장은 미리 검토한 문구로 대체합니다. 프롬프트와 지식 기반 문서는 실행에 영향을 주므로 바꿀 때에는 [검증 범위](validation.md)를 확인하세요.
