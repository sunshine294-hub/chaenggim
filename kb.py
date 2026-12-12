"""법령 검색 색인 (Bedrock Knowledge Base 대체).

수업 계정은 IAM 역할을 만들 수 없어서 Knowledge Base 실행 역할을 둘 수 없다(2026-12-12 확인,
iam:CreateRole explicit deny). 대신 KB가 내부에서 하는 일을 직접 한다:
kb/docs/*.md를 "## " 절 단위로 자르고 → Titan Text Embeddings V2(1024차원, 정규화)로 임베딩 →
kb/index.json에 저장 → 질문도 같은 모델로 임베딩해 코사인 유사도 상위 k개를 돌려준다.

색인 만들기: python kb.py build   검색 시험: python kb.py search "질문"
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "kb" / "docs"
INDEX = ROOT / "kb" / "index.json"
EMBED_MODEL = "amazon.titan-embed-text-v2:0"

Embedder = Callable[[str], list[float]]


def chunks(docs_dir: Path = DOCS) -> list[dict]:
    """문서마다 '# 제목'과 '출처' 줄을 머리말로, '## ' 절 하나를 한 조각으로."""
    out = []
    for path in sorted(docs_dir.glob("*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        title = next((l[2:].strip() for l in lines if l.startswith("# ")), path.stem)
        source = next((l.strip() for l in lines if l.startswith("출처:")), "")
        cur, body = None, []

        def flush():
            text = "\n".join(body).strip()
            if cur and text:
                out.append({"id": f"{path.stem}#{len(out)}", "doc": path.name, "title": title,
                            "section": cur, "source": source, "text": text})

        for line in lines:
            if line.startswith("## "):
                flush()
                cur, body = line[3:].strip(), []
            elif cur is not None:
                body.append(line)
        flush()
    return out


def bedrock_embedder() -> Embedder:
    import boto3

    client = boto3.client("bedrock-runtime", region_name=os.environ.get("AWS_REGION", "us-east-1"))

    def embed(text: str) -> list[float]:
        resp = client.invoke_model(modelId=EMBED_MODEL, body=json.dumps(
            {"inputText": text[:8000], "dimensions": 1024, "normalize": True}))
        return json.loads(resp["body"].read())["embedding"]

    return embed


def build(embed: Embedder | None = None, docs_dir: Path = DOCS, index_path: Path = INDEX) -> int:
    embed = embed or bedrock_embedder()
    items = chunks(docs_dir)
    for it in items:
        it["vector"] = embed(f"{it['title']} — {it['section']}\n{it['text']}")
    index_path.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    return len(items)


def _cos(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


_cache: dict = {}


def load(index_path: Path = INDEX) -> list[dict]:
    key = (str(index_path), index_path.stat().st_mtime)
    if _cache.get("key") != key:
        _cache["key"], _cache["items"] = key, json.loads(index_path.read_text(encoding="utf-8"))
    return _cache["items"]


def search(query: str, top_k: int = 4, embed: Embedder | None = None,
           index_path: Path = INDEX) -> list[dict]:
    items = load(index_path)
    q = (embed or bedrock_embedder())(query)
    scored = sorted(({**{k: v for k, v in it.items() if k != "vector"}, "score": _cos(q, it["vector"])}
                     for it in items), key=lambda r: r["score"], reverse=True)
    return scored[:top_k]


def export_sections(out_dir: Path, docs_dir: Path = DOCS) -> int:
    """조문(## 절) 하나를 파일 하나로. Bedrock KB를 No chunking으로 쓰면 결과가 조문 단위가 된다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for c in chunks(docs_dir):
        stem = c["doc"][:-3]
        counts[stem] = counts.get(stem, 0) + 1
        (out_dir / f"{stem}__{counts[stem]:02d}.md").write_text(
            f"# {c['title']}\n## {c['section']}\n{c['source']}\n\n{c['text']}\n", encoding="utf-8")
    return sum(counts.values())


def sync_kb(kb_id: str, bucket: str, prefix: str = "sections/") -> dict:
    """kb/docs를 조문 파일로 S3 prefix에 올리고, 데이터 소스가 그 prefix만 보게 한 뒤 동기화한다.
    S3 객체는 지우지 않는다(공유 계정 규칙). 이름이 같은 파일은 덮어쓴다."""
    import tempfile
    import time

    import boto3

    region = os.environ.get("AWS_REGION", "us-east-1")
    s3 = boto3.client("s3", region_name=region)
    agent = boto3.client("bedrock-agent", region_name=region)
    with tempfile.TemporaryDirectory() as tmp:
        n = export_sections(Path(tmp))
        for f in sorted(Path(tmp).glob("*.md")):
            s3.upload_file(str(f), bucket, prefix + f.name,
                           ExtraArgs={"ContentType": "text/markdown; charset=utf-8"})
    ds_id = agent.list_data_sources(knowledgeBaseId=kb_id)["dataSourceSummaries"][0]["dataSourceId"]
    ds = agent.get_data_source(knowledgeBaseId=kb_id, dataSourceId=ds_id)["dataSource"]
    cfg = ds["dataSourceConfiguration"]
    if cfg["s3Configuration"].get("inclusionPrefixes") != [prefix]:
        cfg["s3Configuration"]["inclusionPrefixes"] = [prefix]
        kwargs = {k: ds[k] for k in ("vectorIngestionConfiguration", "dataDeletionPolicy") if k in ds}
        agent.update_data_source(knowledgeBaseId=kb_id, dataSourceId=ds_id, name=ds["name"],
                                 dataSourceConfiguration=cfg, **kwargs)
    job = agent.start_ingestion_job(knowledgeBaseId=kb_id, dataSourceId=ds_id)["ingestionJob"]
    for _ in range(60):
        job = agent.get_ingestion_job(knowledgeBaseId=kb_id, dataSourceId=ds_id,
                                      ingestionJobId=job["ingestionJobId"])["ingestionJob"]
        if job["status"] in ("COMPLETE", "FAILED", "STOPPED"):
            break
        time.sleep(5)
    return {"uploaded": n, "status": job["status"], "stats": job.get("statistics"),
            "failures": job.get("failureReasons")}


if __name__ == "__main__":
    if sys.argv[1:2] == ["sync"]:  # python kb.py sync <KB_ID> <BUCKET>
        print(json.dumps(sync_kb(sys.argv[2], sys.argv[3]), ensure_ascii=False, indent=1, default=str))
    elif sys.argv[1:2] == ["build"]:
        print("indexed", build(), "chunks →", INDEX)
    elif sys.argv[1:2] == ["search"]:
        for r in search(" ".join(sys.argv[2:])):
            print(f"{r['score']:.3f}  {r['doc']} / {r['section']}")
    else:
        print(__doc__)
