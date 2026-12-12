"""Claude Code 프로젝트 훅 테스트 (.claude/hooks/protect-shared-aws.py).

Value: protects=공유 AWS 계정의 KB·버킷을 Claude Code가 지우지 못하게 하는 것;
fails_when=삭제 명령이 통과하거나 평범한 조회·동기화가 막힐 때.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "protect-shared-aws.py"


def run(cmd):
    return subprocess.run(env={**os.environ, "PYTHONIOENCODING": "utf-8"}, args=[sys.executable, str(HOOK)], input=json.dumps({"tool_input": {"command": cmd}}),
                          capture_output=True, text=True, encoding="utf-8")


@pytest.mark.parametrize("cmd", [
    "aws s3 rm s3://gachon-genai-24-notice-kb-5e1cce06/docs/ --recursive",
    "aws s3 rb s3://x",
    "aws s3 sync kb/docs s3://b/docs --delete",
    "aws bedrock-agent delete-knowledge-base --knowledge-base-id 5QJRCVRV2C",
    "echo hi && aws s3vectors delete-index --vector-bucket-name v --index-name i",
])
def test_blocks_deletes(cmd):
    r = run(cmd)
    assert r.returncode == 2 and "protect-shared-aws" in r.stderr


@pytest.mark.parametrize("cmd", [
    "aws s3 ls s3://gachon-genai-24-notice-kb-5e1cce06/",
    "aws s3 sync kb/docs s3://b/docs",
    "python kb.py sync 5QJRCVRV2C gachon-genai-24-notice-kb-5e1cce06",
    "aws bedrock-agent start-ingestion-job --knowledge-base-id 5QJRCVRV2C --data-source-id AZOBMSIUSN",
])
def test_allows_reads_and_sync(cmd):
    assert run(cmd).returncode == 0
