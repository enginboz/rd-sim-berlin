"""Geodata: LOR (Lebensweltlich orientierte Räume) geometries from Geoportal Berlin."""

from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from rdsim.paths import RAW_DIR

GEO_RAW_DIR = RAW_DIR / "geo"
LOR_WFS = "https://gdi.berlin.de/services/wfs/lor_2021"
# WFS feature types of the LOR version valid from 2021-01-01
LOR_LAYERS = {
    "planning_room": "lor_2021:a_lor_plr_2021",
    "district_area": "lor_2021:b_lor_bzr_2021",
    "prediction_area": "lor_2021:c_lor_pgr_2021",
}
LOR_LICENSE = "CC BY 3.0 DE, Amt für Statistik Berlin-Brandenburg"
CRS = "EPSG:25833"  # ETRS89 / UTM 33N, metres


def lor_path(level: str, raw_dir: Path = GEO_RAW_DIR) -> Path:
    return raw_dir / f"lor_2021_{level}.geojson"


def download_lor(raw_dir: Path = GEO_RAW_DIR, log=print) -> dict:
    """Download the three LOR 2021 levels as GeoJSON (EPSG:25833) and write a manifest.

    The WFS cannot be pinned to a version, so the manifest records SHA-256 hashes; a
    changed hash on a later download means the geometries changed upstream.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for level, layer in LOR_LAYERS.items():
        url = (
            f"{LOR_WFS}?service=WFS&version=2.0.0&request=GetFeature&typeNames={layer}"
            f"&outputFormat=application/json&srsName={CRS}"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "rd-sim-berlin-data-download"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = resp.read()
        n = len(json.loads(data)["features"])
        dest = lor_path(level, raw_dir)
        dest.write_bytes(data)
        files.append(
            {
                "level": level,
                "layer": layer,
                "local": dest.name,
                "features": n,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
        log(f"{level:<16} {n:>4} features  {len(data) / 1e6:5.1f} MB")
    manifest = {
        "source": LOR_WFS,
        "license": LOR_LICENSE,
        "crs": CRS,
        "downloaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "files": files,
    }
    (raw_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    return manifest


def load_lor(level: str = "planning_room", raw_dir: Path = GEO_RAW_DIR):
    """LOR geometries as a GeoDataFrame in EPSG:25833."""
    import geopandas as gpd

    p = lor_path(level, raw_dir)
    if not p.exists():
        raise FileNotFoundError(f"{p} missing – run `uv run scripts/download_geo.py` first.")
    gdf = gpd.read_file(p)
    return gdf.set_crs(CRS, allow_override=True)
