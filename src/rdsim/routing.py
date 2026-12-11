"""Travel times with OSRM (Open Source Routing Machine) in Docker.

OSRM computes car travel times on the OpenStreetMap road network. It runs only while the
travel-time matrix is built; the simulation itself reads the stored matrix. Times are for
a normal car without blue lights or traffic; the model scales them with a calibrated
blue-light factor.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

import polars as pl

OSRM_IMAGE = "ghcr.io/project-osrm/osrm-backend:v5.27.1"
PROFILE = "/opt/car.lua"
CONTAINER = "rdsim-osrm"
PORT = 5055


def _docker(*args: str, mount: Path | None = None) -> None:
    cmd = ["docker", "run", "--rm", "-u", f"{os.getuid()}:{os.getgid()}"]
    if mount is not None:
        cmd += ["-v", f"{mount.resolve()}:/data"]
    subprocess.run([*cmd, OSRM_IMAGE, *args], check=True)


def prepare(pbf: Path, work_dir: Path, log=print) -> Path:
    """Extract, partition and customise the road network (MLD pipeline). Idempotent."""
    work_dir.mkdir(parents=True, exist_ok=True)
    target = work_dir / pbf.name
    if not target.exists() or target.stat().st_size != pbf.stat().st_size:
        target.write_bytes(pbf.read_bytes())
    base = target.name.removesuffix(".osm.pbf")
    if (work_dir / f"{base}.osrm.mldgr").exists() and (
        work_dir / f"{base}.osrm.cell_metrics"
    ).exists():
        log("OSRM data already prepared")
        return work_dir / f"{base}.osrm"
    log("osrm-extract …")
    _docker("osrm-extract", "-p", PROFILE, f"/data/{target.name}", mount=work_dir)
    log("osrm-partition …")
    _docker("osrm-partition", f"/data/{base}.osrm", mount=work_dir)
    log("osrm-customize …")
    _docker("osrm-customize", f"/data/{base}.osrm", mount=work_dir)
    return work_dir / f"{base}.osrm"


@contextmanager
def server(osrm_file: Path, port: int = PORT, max_table_size: int = 10_000):
    """Run osrm-routed in a detached container for the duration of the block."""
    subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--name",
            CONTAINER,
            "-u",
            f"{os.getuid()}:{os.getgid()}",
            "-p",
            f"127.0.0.1:{port}:5000",
            "-v",
            f"{osrm_file.parent.resolve()}:/data",
            OSRM_IMAGE,
            "osrm-routed",
            "--algorithm",
            "mld",
            "--max-table-size",
            str(max_table_size),
            f"/data/{osrm_file.name}",
        ],
        check=True,
        capture_output=True,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"{url}/nearest/v1/driving/13.4,52.52", timeout=2)
                break
            except OSError:
                time.sleep(1)
        else:
            raise RuntimeError("OSRM server did not start")
        yield url
    finally:
        subprocess.run(["docker", "rm", "-f", CONTAINER], capture_output=True)


def _table(url: str, sources: list[tuple[float, float]], destinations: list[tuple[float, float]]):
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lon, lat in [*sources, *destinations])
    n = len(sources)
    src = ";".join(str(i) for i in range(n))
    dst = ";".join(str(i) for i in range(n, n + len(destinations)))
    q = (
        f"{url}/table/v1/driving/{coords}?sources={src}&destinations={dst}"
        "&annotations=duration,distance"
    )
    req = urllib.request.Request(q)
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = json.loads(resp.read())
    if data.get("code") != "Ok":
        raise RuntimeError(f"OSRM table error: {data.get('code')} {data.get('message')}")
    return data


def travel_matrix(
    url: str, origins: pl.DataFrame, targets: pl.DataFrame, chunk: int = 2_000, log=print
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Car travel time and distance from every origin to every target.

    ``origins`` needs ``station_id, lon, lat``; ``targets`` needs ``point_id, lon, lat``.
    Returns (matrix in long format, snapping distances of origins and targets).
    """
    src = list(zip(origins["lon"], origins["lat"], strict=True))
    parts, snaps = [], []
    for start in range(0, targets.height, chunk):
        t = targets.slice(start, chunk)
        data = _table(url, src, list(zip(t["lon"], t["lat"], strict=True)))
        dur = data["durations"]
        dist = data["distances"]
        parts.append(
            pl.DataFrame(
                {
                    "station_id": [s for s in origins["station_id"] for _ in range(t.height)],
                    "point_id": t["point_id"].to_list() * origins.height,
                    "duration_s": [v for row in dur for v in row],
                    "distance_m": [v for row in dist for v in row],
                },
                schema={
                    "station_id": pl.String,
                    "point_id": pl.String,
                    "duration_s": pl.Float32,
                    "distance_m": pl.Float32,
                },
            )
        )
        snaps.append(
            pl.DataFrame(
                {
                    "point_id": t["point_id"],
                    "snap_m": [d["distance"] for d in data["destinations"]],
                }
            )
        )
        log(f"  {min(start + chunk, targets.height):,}/{targets.height:,} targets")
        if start == 0:
            origin_snaps = pl.DataFrame(
                {
                    "station_id": origins["station_id"],
                    "snap_m": [d["distance"] for d in data["sources"]],
                }
            )
    return pl.concat(parts), pl.concat(
        [
            origin_snaps.rename({"station_id": "id"}).with_columns(kind=pl.lit("station")),
            pl.concat(snaps).rename({"point_id": "id"}).with_columns(kind=pl.lit("point")),
        ]
    )
