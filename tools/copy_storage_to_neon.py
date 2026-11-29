"""Copy every file from Supabase Storage (xplms) into Neon Object Storage.

Run from the xplms folder:
    .\\.venv\\Scripts\\python.exe -m pip install boto3
    .\\.venv\\Scripts\\python.exe tools\\copy_storage_to_neon.py

Reads credentials from .streamlit/secrets.toml. Safe to re-run: files already
in Neon with the same size are skipped.
"""
from __future__ import annotations

import sys
import tomllib
from pathlib import Path
from urllib.parse import quote

import boto3
import httpx
from botocore.config import Config

BUCKETS = ["materials", "xp-proofs", "quiz-report-proofs", "submissions"]
ROOT = Path(__file__).resolve().parent.parent
secrets = tomllib.loads((ROOT / ".streamlit" / "secrets.toml").read_text(encoding="utf-8"))

SB_URL = secrets["SUPABASE_URL"].rstrip("/")
SB_KEY = secrets["SUPABASE_SECRET_KEY"]
sb = httpx.Client(
    base_url=f"{SB_URL}/storage/v1",
    headers={"apikey": SB_KEY, "Authorization": f"Bearer {SB_KEY}"},
    timeout=httpx.Timeout(120.0),
)
s3 = boto3.client(
    "s3",
    endpoint_url=secrets["NEON_S3_ENDPOINT"],
    region_name=secrets["NEON_S3_REGION"],
    aws_access_key_id=secrets["NEON_S3_ACCESS_KEY_ID"],
    aws_secret_access_key=secrets["NEON_S3_SECRET_ACCESS_KEY"],
    config=Config(s3={"addressing_style": "path"},
                  request_checksum_calculation="when_required",
                  response_checksum_validation="when_required",
                  retries={"max_attempts": 8, "mode": "adaptive"}),
)


def list_supabase(bucket: str, prefix: str = "") -> list[dict]:
    """Recursively list files (folders have no id)."""
    out, offset = [], 0
    while True:
        r = sb.post(f"/object/list/{bucket}", json={
            "prefix": prefix, "limit": 1000, "offset": offset,
            "sortBy": {"column": "name", "order": "asc"},
        })
        r.raise_for_status()
        items = r.json()
        for it in items:
            path = f"{prefix}{it['name']}"
            if it.get("id") is None:
                out.extend(list_supabase(bucket, path + "/"))
            else:
                meta = it.get("metadata") or {}
                out.append({"path": path, "size": int(meta.get("size") or 0),
                            "mimetype": meta.get("mimetype") or "application/octet-stream"})
        if len(items) < 1000:
            return out
        offset += 1000


def neon_sizes(bucket: str) -> dict[str, int]:
    sizes = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for obj in page.get("Contents", []):
            sizes[obj["Key"]] = obj["Size"]
    return sizes


def main() -> int:
    total_files = total_bytes = failures = 0
    for bucket in BUCKETS:
        files = list_supabase(bucket)
        existing = neon_sizes(bucket)
        print(f"\n[{bucket}] {len(files)} files in Supabase, {len(existing)} already in Neon")
        for i, f in enumerate(files, 1):
            if existing.get(f["path"]) == f["size"]:
                continue
            try:
                r = sb.get(f"/object/{bucket}/{quote(f['path'])}")
                r.raise_for_status()
                s3.put_object(Bucket=bucket, Key=f["path"], Body=r.content,
                              ContentType=f["mimetype"])
                total_files += 1
                total_bytes += len(r.content)
                print(f"  {i}/{len(files)} copied {f['path']} ({len(r.content)/1e6:.1f} MB)")
            except Exception as exc:  # keep going, report at the end
                failures += 1
                print(f"  {i}/{len(files)} FAILED {f['path']}: {exc}")
        # verify
        after = neon_sizes(bucket)
        missing = [f["path"] for f in files if after.get(f["path"]) != f["size"]]
        status = "OK" if not missing else f"{len(missing)} MISSING/MISMATCHED"
        print(f"[{bucket}] verify: {len(after)} in Neon -> {status}")
        for m in missing:
            print("   -", m)
    print(f"\nCopied {total_files} files ({total_bytes/1e6:.1f} MB) this run, {failures} failures.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
