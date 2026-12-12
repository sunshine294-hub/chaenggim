"""사진·개인정보가 디스크에 남지 않는지 확인한다.

Value: protects=원본 사진 미저장, 주민번호·계좌번호 미저장 약속(화면 하단 문구와 README);
fails_when=처리 중 임시 파일을 쓰거나 DB에 판독 원문·개인정보가 들어갈 때.
"""
import os
import tempfile
from pathlib import Path

import pipeline
from notice_server import add_deadline, connect, create_household
from test_pipeline import FakeClient, png_bytes

ROOT = Path(__file__).resolve().parents[1]


def snapshot(*dirs):
    files = {}
    for d in dirs:
        for p in Path(d).rglob("*"):
            if p.is_file() and ".venv" not in p.parts and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts:
                files[str(p)] = p.stat().st_mtime_ns
    return files


def test_reading_and_saving_writes_no_image_or_pii(tmp_path, monkeypatch):
    db = tmp_path / "data" / "t.db"
    conn = connect(db)
    hh = create_household(conn)
    before = snapshot(ROOT, tempfile.gettempdir())
    before_db = db.stat().st_mtime_ns

    raw = png_bytes()
    r = pipeline.read_notice(pipeline.normalize_image(raw), FakeClient())
    after = snapshot(ROOT, tempfile.gettempdir())
    new_or_changed = {p for p in after if before.get(p) != after[p]}
    assert new_or_changed == set(), new_or_changed
    assert db.stat().st_mtime_ns == before_db

    v = r.values
    add_deadline(conn, hh, v["doc_type"], "과태료 사전통지서", v["amount"], v["due_date"], v["phone"])
    conn.commit()
    blob = db.read_bytes()
    for secret in [b"800101", "홍길동".encode(), b"000-0000-0000", b"\x89PNG"]:  # 주민번호 앞자리·이름·계좌·사진
        assert secret not in blob, secret
    cols = [c[1] for c in conn.execute("PRAGMA table_info(deadlines)")]
    assert "full_text" not in cols and "image" not in cols
