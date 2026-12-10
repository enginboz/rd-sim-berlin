import hashlib
import json
from pathlib import Path

from rdsim.download import DATASETS_PREFIX, RemoteFile, git_blob_sha1, local_path, verify


def test_git_blob_sha1_matches_git():
    # `printf 'hello\n' | git hash-object --stdin`
    assert git_blob_sha1(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"
    # empty file
    assert git_blob_sha1(b"") == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
    assert git_blob_sha1(b"x") != hashlib.sha1(b"x").hexdigest()


def test_local_path_strips_prefix(tmp_path: Path):
    f = RemoteFile(path=DATASETS_PREFIX + "KV_Data/daily_kv_data.csv", sha="0", size=0)
    assert local_path(tmp_path, f) == tmp_path / "KV_Data/daily_kv_data.csv"


def test_verify_detects_missing_and_changed(tmp_path: Path):
    (tmp_path / "a.csv").write_bytes(b"a\n")
    (tmp_path / "b.csv").write_bytes(b"changed\n")
    manifest = {
        "files": [
            {"local": "a.csv", "sha": git_blob_sha1(b"a\n")},
            {"local": "b.csv", "sha": git_blob_sha1(b"b\n")},
            {"local": "c.csv", "sha": git_blob_sha1(b"c\n")},
        ]
    }
    (tmp_path / "MANIFEST.json").write_text(json.dumps(manifest))
    problems = verify(tmp_path)
    assert problems == ["hash mismatch: b.csv", "missing: c.csv"]
