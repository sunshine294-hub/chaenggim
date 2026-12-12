"""notice_server.py를 stdio MCP 서버로 Agent SDK에 붙이고 guards 훅과 함께 돌려 본다."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage, ClaudeAgentOptions, HookMatcher, ResultMessage, TextBlock, ToolUseBlock, query,
)

from guards import GuardState, make_hooks
from notice_server import add_deadline, connect, create_household

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("CLAUDE_CODE_USE_BEDROCK", "1")
os.environ.setdefault("AWS_REGION", "us-east-1")
SOURCE = "과태료 부과 사전통지서\n과태료 금액 40,000원\n의견제출 기한 2026. 12. 30.\n문의 02-123-4567"


async def main():
    db = Path(tempfile.mkdtemp()) / "live.db"
    conn = connect(db)
    hh = create_household(conn)
    add_deadline(conn, hh, "fine", "속도위반 과태료", 40000, "2026-12-30", "021234567")

    state = GuardState(sources=[SOURCE])
    h = make_hooks(state)
    options = ClaudeAgentOptions(
        model="us.anthropic.claude-haiku-4-5-20251001-v1:0",
        mcp_servers={"notice": {"type": "stdio", "command": sys.executable,
                                "args": [str(ROOT / "notice_server.py")],
                                "env": {"CHAENGGIM_DB": str(db), "CHAENGGIM_HOUSEHOLD": hh}}},
        allowed_tools=["mcp__notice__estimate_penalty", "mcp__notice__list_household_deadlines", "ToolSearch"],
        disallowed_tools=["Bash", "Read", "Write", "Edit", "WebFetch", "WebSearch", "Glob", "Grep",
                          "Agent", "Task", "Skill", "Workflow", "NotebookEdit"],
        system_prompt=("고지서 도우미. 고지서 원문:\n" + SOURCE +
                       "\n금액 계산은 반드시 estimate_penalty로 하고 직접 계산하지 않는다. 쉬운 말 3~4줄."),
        hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[h["PreToolUse"]])],
               "PostToolUse": [HookMatcher(matcher=None, hooks=[h["PostToolUse"]])],
               "Stop": [HookMatcher(matcher=None, hooks=[h["Stop"]])]},
        max_turns=8,
        setting_sources=[],
    )
    prompt = "이거 한 달 늦게 내면 얼마야? 기한 안에 내면 얼마로 줄어? 그리고 우리 집에 저장된 기한도 알려 줘."
    async for msg in query(prompt=prompt, options=options):
        if isinstance(msg, AssistantMessage):
            for b in msg.content:
                if isinstance(b, ToolUseBlock):
                    print("TOOL:", b.name, b.input)
                elif isinstance(b, TextBlock):
                    state.last_text = b.text
                    print("ASSISTANT:", b.text.replace("\n", " ")[:400])
        elif isinstance(msg, ResultMessage):
            print("RESULT:", msg.subtype, "turns", msg.num_turns, "cost", round(msg.total_cost_usd or 0, 4))
    print("LOG:", state.log, "gave_up", state.gave_up)


asyncio.run(main())
