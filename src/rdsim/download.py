"""Download the Berlin Fire Brigade open data, pinned to a git commit.

Fetches the file list of ``Datasets/`` via the GitHub tree API, downloads each file from
raw.githubusercontent.com and checks it against its git blob SHA-1. Files already present
with a matching hash are skipped. A MANIFEST.json records commit, timestamp and hashes so
the data state is traceable.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

REPO = "Berliner-Feuerwehr/BF-Open-Data"
DATASETS_PREFIX = "Datasets/"

# Pinned data state. Update with: scripts/download_bf_data.py --ref main
DEFAULT_REF = "64ab26b81dc5111cf794e0d11e6253f6861fed22"

USER_AGENT = "rd-sim-berlin-data-download"


@dataclass(frozen=True)
class RemoteFile:
    path: str  # path in the upstream repo, e.g. "Datasets/KV_Data/daily_kv_data.csv"
    sha: str  # git blob SHA-1
    size: int


def git_blob_sha1(data: bytes) -> str:
    """SHA-1 as git computes it for a blob object."""
    h = hashlib.sha1()
    h.update(f"blob {len(data)}\0".encode())
    h.update(data)
    return h.hexdigest()


def file_blob_sha1(path: Path) -> str:
    return git_blob_sha1(path.read_bytes())


def _get(url: str, retries: int = 3) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    if url.startswith("https://api.github.com") and (token := os.environ.get("GITHUB_TOKEN")):
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.read()
        except OSError:
            if attempt == retries:
                raise
            time.sleep(2 * attempt)
    raise AssertionError("unreachable")


def resolve_ref(ref: str) -> str:
    """Branch/tag/SHA → full commit SHA."""
    data = json.loads(_get(f"https://api.github.com/repos/{REPO}/commits/{ref}"))
    return data["sha"]


def list_remote_files(commit: str, prefix: str = DATASETS_PREFIX) -> list[RemoteFile]:
    data = json.loads(_get(f"https://api.github.com/repos/{REPO}/git/trees/{commit}?recursive=1"))
    if data.get("truncated"):
        raise RuntimeError("GitHub tree response is truncated; download would be incomplete.")
    return [
        RemoteFile(path=e["path"], sha=e["sha"], size=e["size"])
        for e in data["tree"]
        if e["type"] == "blob" and e["path"].startswith(prefix)
    ]


def raw_url(commit: str, path: str) -> str:
    return f"https://raw.githubusercontent.com/{REPO}/{commit}/{path}"


def local_path(target_dir: Path, remote: RemoteFile) -> Path:
    return target_dir / remote.path.removeprefix(DATASETS_PREFIX)


def download(
    target_dir: Path,
    ref: str = DEFAULT_REF,
    only: Iterable[str] | None = None,
    log=print,
) -> dict:
    """Download all files under Datasets/ into ``target_dir`` and write MANIFEST.json.

    ``only``: optional path prefixes relative to Datasets/ (e.g. "KV_Data").
    """
    commit = resolve_ref(ref)
    files = list_remote_files(commit)
    if only:
        prefixes = tuple(DATASETS_PREFIX + p.strip("/") for p in only)
        files = [f for f in files if f.path.startswith(prefixes)]
    total = sum(f.size for f in files)
    log(f"Commit {commit}: {len(files)} files, {total / 1e6:.1f} MB")

    target_dir.mkdir(parents=True, exist_ok=True)
    fetched = skipped = 0
    for i, f in enumerate(files, 1):
        dest = local_path(target_dir, f)
        if dest.exists() and dest.stat().st_size == f.size and file_blob_sha1(dest) == f.sha:
            skipped += 1
            continue
        log(f"[{i}/{len(files)}] {f.path} ({f.size / 1e6:.1f} MB)")
        data = _get(raw_url(commit, f.path))
        if git_blob_sha1(data) != f.sha:
            raise RuntimeError(f"Hash mismatch for {f.path}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(dest)
        fetched += 1

    manifest = {
        "source": f"https://github.com/{REPO}",
        "license": "CC BY 4.0 (Berliner Feuerwehr)",
        "ref": ref,
        "commit": commit,
        "downloaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "files": [
            asdict(f) | {"local": str(local_path(target_dir, f).relative_to(target_dir))}
            for f in files
        ],
    }
    (target_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    log(f"Done: {fetched} downloaded, {skipped} unchanged.")
    return manifest


def verify(target_dir: Path) -> list[str]:
    """Check local files against MANIFEST.json. Returns a list of problems."""
    manifest = json.loads((target_dir / "MANIFEST.json").read_text())
    problems = []
    for f in manifest["files"]:
        p = target_dir / f["local"]
        if not p.exists():
            problems.append(f"missing: {f['local']}")
        elif file_blob_sha1(p) != f["sha"]:
            problems.append(f"hash mismatch: {f['local']}")
    return problems
