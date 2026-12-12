"""챙김 안전장치(Claude 훅).

1. 숫자 충실성 (Stop 훅): 답의 금액·날짜·전화가 고지서 원문, 검색 문단, 도구 계산 결과에 없으면
   종료를 막고 고쳐 쓰게 한다. 2번 막았는데도 못 고치면 포기하고 state.gave_up=True로 표시한다.
   이때 앱은 Claude 답 대신 원문 항목만 보여 준다.
2. 개인정보 가림: 주민등록번호·계좌/카드번호를 저장·표시 전에 가린다. 가리지 않은 주민번호가
   답에 들어 있어도 막는다.
3. 도구 제한 (PreToolUse 훅): mcp__notice__* 도구와 그 로딩에 필요한 ToolSearch만 허용한다.

Agent SDK에서는 make_hooks(state)로 콜백을 등록한다.
Claude Code 명령 훅으로도 쓸 수 있다: `python guards.py pre-tool-use` (stdin JSON, 거부 시 exit 2).
"""
from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field

from canon import _PHONE, unsupported

MAX_BLOCKS = 2
TOOL_PREFIX = "mcp__notice__"
EXTRA_ALLOWED_TOOLS = {"ToolSearch"}  # SDK가 MCP 도구를 지연 로딩할 때 쓴다 (T1 확인)

# 주민등록번호(가려진 뒷자리 * 포함). 앞 6자리 + 성별자리 1~4.
_RRN = re.compile(r"(?<!\d)\d{6}\s*-?\s*[1-4][\d*]{6}(?![\d*])")
# 계좌·카드: 하이픈으로 3묶음 이상, 숫자 합계 10자리 이상. 또는 하이픈 없는 11~16자리.
_ACCOUNT = re.compile(r"(?<![\d-])(?:\d{2,6}-){2,4}\d{1,6}(?![\d-])|(?<!\d)\d{11,16}(?!\d)")


def mask_pii(text: str) -> str:
    """주민번호는 앞 6자리만 남기고, 계좌·카드번호는 마지막 4자리만 남긴다. 전화번호는 그대로."""
    text = _RRN.sub(lambda m: re.sub(r"\D", "", m.group(0))[:6] + "-*******", text)

    def acct(m: re.Match) -> str:
        s = m.group(0)
        if _PHONE.fullmatch(s):
            return s
        digits = re.sub(r"\D", "", s)
        if len(digits) < 10:
            return s
        keep_from = len(digits) - 4
        seen = iter(range(len(digits)))
        return re.sub(r"\d", lambda d: "*" if next(seen) < keep_from else d.group(0), s)

    return _ACCOUNT.sub(acct, text)


def has_unmasked_rrn(text: str) -> bool:
    return any(not m.group(0).endswith("******") for m in _RRN.finditer(text))


def tool_allowed(name: str) -> bool:
    return name.startswith(TOOL_PREFIX) or name in EXTRA_ALLOWED_TOOLS


@dataclass
class GuardState:
    """한 번의 해설 요청 동안 훅이 공유하는 상태. 앱이 sources를 채우고 last_text를 갱신한다."""
    sources: list[str] = field(default_factory=list)  # 판독 원문 + 도구 결과
    last_text: str = ""
    blocks: int = 0
    gave_up: bool = False
    log: list[str] = field(default_factory=list)
    attempts: list[tuple[str, str | None]] = field(default_factory=list)  # (검사한 답, 막은 이유 또는 None)
    # 답에서 사용자에게 실제로 보일 부분만 고르는 함수. 앱은 4개 항목 줄만 보여 주므로
    # "그 숫자는 쓰지 않겠습니다" 같은 앞뒤 설명문의 숫자 때문에 해설 전체를 버리지 않게 한다.
    view: Callable[[str], str] | None = None


def check_answer(answer: str, state: GuardState) -> str | None:
    """막을 이유를 돌려준다. 통과면 None."""
    if has_unmasked_rrn(answer):
        return "답에 주민등록번호가 들어 있습니다. 개인정보는 쓰지 마세요."
    shown = state.view(answer) if state.view else answer
    bad = unsupported(shown, state.sources)
    if bad:
        return ("고지서 원문과 도구 결과에 없는 숫자가 있습니다: " + ", ".join(bad)
                + ". 원문에 있는 숫자만 쓰고, 모르면 '고지서에서 확인하세요'라고 쓰세요.")
    return None


def _text_of(obj) -> str:
    """도구 결과(문자열, content 블록 목록, dict)에서 글자만 모은다."""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        return "\n".join(_text_of(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return "\n".join(_text_of(v) for v in obj)
    return ""


def make_hooks(state: GuardState) -> dict:
    """ClaudeAgentOptions(hooks=...)에 넣을 콜백. HookMatcher 감싸기는 호출하는 쪽에서 한다."""

    async def pre_tool_use(input_data, tool_use_id, context):
        name = input_data.get("tool_name", "")
        if tool_allowed(name):
            return {}
        state.log.append(f"deny:{name}")
        return {"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": "이 서비스에서는 고지서 도구만 쓸 수 있습니다."}}

    async def post_tool_use(input_data, tool_use_id, context):
        if input_data.get("tool_name", "").startswith(TOOL_PREFIX):
            state.sources.append(_text_of(input_data.get("tool_response")))
        return {}

    async def stop(input_data, tool_use_id, context):
        answer = input_data.get("last_assistant_message") or state.last_text
        reason = check_answer(answer, state)
        state.attempts.append((answer, reason))
        state.log.append(f"stop:blocks={state.blocks} reason={reason!r}")
        if reason is None:
            return {}
        if state.blocks >= MAX_BLOCKS:
            state.gave_up = True  # 더 막지 않고 끝내되, 앱이 답을 버리고 원문 항목만 보여 준다
            return {}
        state.blocks += 1
        return {"decision": "block", "reason": reason}

    return {"PreToolUse": pre_tool_use, "PostToolUse": post_tool_use, "Stop": stop}


def _cli_pre_tool_use() -> int:
    """Claude Code 명령 훅: 허용 도구가 아니면 exit 2 + stderr. 입력이 깨지면 막는다(fail-closed)."""
    try:
        name = json.load(sys.stdin).get("tool_name", "")
    except Exception as e:  # noqa: BLE001
        print(f"guards: 훅 입력을 읽지 못해 막습니다 ({e})", file=sys.stderr)
        return 2
    if tool_allowed(name):
        return 0
    print(f"guards: '{name}' 도구는 쓸 수 없습니다. 고지서 도구(mcp__notice__*)만 허용됩니다.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    if sys.argv[1:] == ["pre-tool-use"]:
        sys.exit(_cli_pre_tool_use())
    print("사용: python guards.py pre-tool-use < hook.json", file=sys.stderr)
    sys.exit(1)
