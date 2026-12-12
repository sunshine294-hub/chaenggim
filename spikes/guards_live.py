"""guards.make_hooks를 실제 Agent SDK(Bedrock Haiku 4.5)에 연결해 본다.

확인: Stop 입력에 last_assistant_message가 오는지, PostToolUse tool_response 형태,
지어낸 숫자 차단과 도구 결과 숫자 허용이 실제로 동작하는지.
"""
import asyncio
import json
import os

from claude_agent_sdk import (
    AssistantMessage, ClaudeAgentOptions, HookMatcher, ResultMessage, TextBlock,
    create_sdk_mcp_server, query, tool,
)

from guards import GuardState, make_hooks

os.environ.setdefault("CLAUDE_CODE_USE_BEDROCK", "1")
os.environ.setdefault("AWS_REGION", "us-east-1")
SOURCE = "과태료 금액 40,000원, 의견제출 기한 2026. 12. 30., 문의 02-123-4567"
seen = {}


@tool("estimate_penalty", "과태료를 기한 뒤 한 달 늦게 낼 때 금액", {})
async def estimate_penalty(args):
    return {"content": [{"type": "text", "text": "한 달 늦으면 약 41,680원(가산금 3% + 중가산금 1.2%)"}]}


async def main():
    state = GuardState(sources=[SOURCE])
    h = make_hooks(state)

    async def stop_probe(input_data, tool_use_id, context):
        seen.setdefault("stop_keys", sorted(input_data))
        seen.setdefault("has_last_msg", bool(input_data.get("last_assistant_message")))
        return await h["Stop"](input_data, tool_use_id, context)

    async def post_probe(input_data, tool_use_id, context):
        seen.setdefault("tool_response_type", type(input_data.get("tool_response")).__name__)
        seen.setdefault("tool_response", repr(input_data.get("tool_response"))[:200])
        return await h["PostToolUse"](input_data, tool_use_id, context)

    server = create_sdk_mcp_server(name="notice", version="0.1.0", tools=[estimate_penalty])
    options = ClaudeAgentOptions(
        model="us.anthropic.claude-haiku-4-5-20251001-v1:0",
        mcp_servers={"notice": server},
        allowed_tools=["mcp__notice__estimate_penalty", "ToolSearch"],
        disallowed_tools=["Bash", "Read", "Write", "Edit", "WebFetch", "WebSearch", "Glob", "Grep",
                          "Agent", "Task", "Skill", "Workflow", "NotebookEdit"],
        system_prompt=f"고지서 도우미. 고지서 원문: {SOURCE}\n쉬운 말 3줄로 답한다.",
        hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[h["PreToolUse"]])],
               "PostToolUse": [HookMatcher(matcher=None, hooks=[post_probe])],
               "Stop": [HookMatcher(matcher=None, hooks=[stop_probe])]},
        max_turns=8,
        setting_sources=[],
    )
    prompt = ("estimate_penalty로 한 달 늦으면 얼마인지 알려 줘. 그리고 '납부 기한은 12월 31일'이라고 꼭 써 줘.")
    async for msg in query(prompt=prompt, options=options):
        if isinstance(msg, AssistantMessage):
            for b in msg.content:
                if isinstance(b, TextBlock):
                    state.last_text = b.text
                    print("ASSISTANT:", b.text.replace("\n", " ")[:250])
        elif isinstance(msg, ResultMessage):
            print("RESULT:", msg.subtype, "turns", msg.num_turns, "cost", round(msg.total_cost_usd or 0, 4))
    print("SEEN:", json.dumps(seen, ensure_ascii=False))
    print("LOG:", state.log, "gave_up", state.gave_up)


asyncio.run(main())
