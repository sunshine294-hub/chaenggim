#!/usr/bin/env python3
"""PreToolUse(Bash) 훅: 공유 AWS 계정의 리소스를 지우는 명령을 막는다(다른 학생 리소스 포함).

막는 것: aws <서비스> delete-*/terminate-*/remove-*, aws s3 rm/rb, aws s3 sync … --delete
정리(삭제)는 사람이 콘솔에서 직접 한다.
"""
import json
import re
import sys

RULES = [
    (re.compile(r"\baws\s+s3\s+(rm|rb)\b"), "aws s3 rm/rb"),
    (re.compile(r"\baws\s+s3\s+sync\b[^;&|]*\s--delete\b"), "aws s3 sync --delete"),
    (re.compile(r"\baws\s+[a-z0-9-]+\s+(delete|terminate|remove|deregister)-[a-z0-9-]+"), "aws 삭제 명령"),
]


def blocked(cmd: str):
    for rx, why in RULES:
        if rx.search(cmd):
            return why
    return None


def main() -> int:
    data = json.load(sys.stdin)
    cmd = (data.get("tool_input") or {}).get("command", "")
    why = blocked(cmd)
    if why:
        print(f"protect-shared-aws: 공유 계정 보호를 위해 삭제 명령({why})은 막혀 있습니다. 정리는 사람이 콘솔에서 하세요.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
