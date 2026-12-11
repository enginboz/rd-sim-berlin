"""Geodata: download and prepare LOR areas, stations, population grid and road network.

Sources (all open data):
- LOR 2021 geometries and fire/ambulance stations: Geoportal Berlin WFS
- Population: Census 2022, 100 m grid (Destatis)
- Road network: OpenStreetMap extract for Berlin (Geofabrik), pinned to a dated file

Working CRS is EPSG:25833 (ETRS89 / UTM 33N, metres); OSRM needs WGS84 lon/lat.
"""

from __future__ import annotations

import hashlib
import io
import json
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from rdsim.paths import PROCESSED_DIR, RAW_DIR

GEO_RAW_DIR = RAW_DIR / "geo"
GEO_PROCESSED_DIR = PROCESSED_DIR / "geo"
CRS = "EPSG:25833"  # ETRS89 / UTM 33N, metres
CENSUS_CRS = "EPSG:3035"  # ETRS89-LAEA Europe
WGS84 = "EPSG:4326"
USER_AGENT = "rd-sim-berlin-data-download"

LOR_WFS = "https://gdi.berlin.de/services/wfs/lor_2021"
LOR_LAYERS = {
    "planning_room": "lor_2021:a_lor_plr_2021",
    "district_area": "lor_2021:b_lor_bzr_2021",
    "prediction_area": "lor_2021:c_lor_pgr_2021",
}
STATIONS_WFS = "https://gdi.berlin.de/services/wfs/feuerwehr"
STATIONS_LAYER = "feuerwehr:a_feuerwehr_standorte"
CENSUS_URL = "https://www.destatis.de/static/DE/zensus/gitterdaten/Zensus2022_Bevoelkerungszahl.zip"
CENSUS_MEMBER = "Zensus2022_Bevoelkerungszahl_100m-Gitter.csv"
# Pinned OSM extract (Geofabrik keeps dated files for a while; update deliberately)
OSM_URL = "https://download.geofabrik.de/europe/germany/berlin/berlin-261210.osm.pbf"

SOURCES = {
    "lor": {"url": LOR_WFS, "license": "CC BY 3.0 DE, Amt für Statistik Berlin-Brandenburg"},
    "stations": {"url": STATIONS_WFS, "license": "dl-de/zero-2.0, Geoportal Berlin"},
    "census": {
        "url": CENSUS_URL,
        "license": "dl-de/by-2-0, © Statistische Ämter des Bundes und der Länder, 2024",
    },
    "osm": {"url": OSM_URL, "license": "ODbL 1.0, © OpenStreetMap contributors"},
}

# Station types (wach_typ) in the station layer:
# FW = Feuerwache (career fire station), RW = Rettungswache (ambulance station),
# FF/JF = volunteer fire brigade / youth fire brigade only, RTH = rescue helicopter,
# BehL = Behördenleitung, LFW = training station, TD = technical service, ITH = intensive
# care transport helicopter.
CAREER_TYPES = ("FW", "RW")


# --------------------------------------------------------------------------- download


def _get(url: str, timeout: int = 300) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _wfs_geojson(service: str, layer: str) -> bytes:
    return _get(
        f"{service}?service=WFS&version=2.0.0&request=GetFeature&typeNames={layer}"
        f"&outputFormat=application/json&srsName={CRS}"
    )


def lor_path(level: str, raw_dir: Path = GEO_RAW_DIR) -> Path:
    return raw_dir / f"lor_2021_{level}.geojson"


STATIONS_RAW = "stations.geojson"
CENSUS_RAW = "census2022_population_100m.csv"
OSM_RAW = "berlin.osm.pbf"


def download_geo(raw_dir: Path = GEO_RAW_DIR, skip_existing: bool = True, log=print) -> dict:
    """Download all geodata into ``raw_dir`` and write MANIFEST.json with SHA-256 hashes.

    WFS layers cannot be pinned to a version; the hashes show whether they changed. The
    OSM extract is pinned to a dated Geofabrik file.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    jobs: list[tuple[str, str, Path, callable]] = [
        *(
            ("lor", level, lor_path(level, raw_dir), lambda lay=layer: _wfs_geojson(LOR_WFS, lay))
            for level, layer in LOR_LAYERS.items()
        ),
        (
            "stations",
            "stations",
            raw_dir / STATIONS_RAW,
            lambda: _wfs_geojson(STATIONS_WFS, STATIONS_LAYER),
        ),
        ("census", "census", raw_dir / CENSUS_RAW, _census_csv),
        ("osm", "osm", raw_dir / OSM_RAW, lambda: _get(OSM_URL, timeout=900)),
    ]
    files = []
    for source, name, dest, fetch in jobs:
        if not (skip_existing and dest.exists()):
            data = fetch()
            tmp = dest.with_suffix(dest.suffix + ".part")
            tmp.write_bytes(data)
            tmp.replace(dest)
            log(f"{name:<16} {dest.stat().st_size / 1e6:7.1f} MB  downloaded")
        else:
            log(f"{name:<16} {dest.stat().st_size / 1e6:7.1f} MB  present")
        files.append(
            {
                "name": name,
                "source": source,
                "local": dest.name,
                "sha256": hashlib.sha256(dest.read_bytes()).hexdigest(),
            }
        )
    manifest = {
        "downloaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "sources": SOURCES,
        "files": files,
    }
    (raw_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    return manifest


def _census_csv() -> bytes:
    """Only the 100 m grid CSV from the Destatis ZIP."""
    with zipfile.ZipFile(io.BytesIO(_get(CENSUS_URL, timeout=900))) as z:
        return z.read(CENSUS_MEMBER)


# --------------------------------------------------------------------------- loading


def load_lor(level: str = "planning_room", raw_dir: Path = GEO_RAW_DIR):
    """LOR geometries as a GeoDataFrame in EPSG:25833."""
    import geopandas as gpd

    p = lor_path(level, raw_dir)
    if not p.exists():
        raise FileNotFoundError(f"{p} missing – run `uv run scripts/download_geo.py` first.")
    return gpd.read_file(p).set_crs(CRS, allow_override=True)


def load_stations_raw(raw_dir: Path = GEO_RAW_DIR):
    import geopandas as gpd

    gdf = gpd.read_file(raw_dir / STATIONS_RAW).set_crs(CRS, allow_override=True)
    for c in gdf.columns:
        if gdf[c].dtype == object and c != "geometry":
            gdf[c] = gdf[c].str.replace(" ", " ").str.strip()
    return gdf


def read_census(raw_dir: Path = GEO_RAW_DIR) -> pl.DataFrame:
    """Census 2022 population per 100 m cell (all of Germany), cell centres in EPSG:3035.

    Values that are not plain numbers (secrecy markers) are dropped.
    """
    df = pl.read_csv(raw_dir / CENSUS_RAW, separator=";", infer_schema=False)
    df = df.rename({df.columns[-1]: "population"})
    return df.select(
        pl.col("GITTER_ID_100m").alias("cell_id"),
        pl.col("x_mp_100m").cast(pl.Int64).alias("x_laea"),
        pl.col("y_mp_100m").cast(pl.Int64).alias("y_laea"),
        pl.col("population").str.replace_all(r"\s", "").cast(pl.Int64, strict=False),
    ).filter(pl.col("population") > 0)


# --------------------------------------------------------------------------- processing


def build_stations(
    turnout: pl.DataFrame | None = None, raw_dir: Path = GEO_RAW_DIR
) -> pl.DataFrame:
    """Station table: number, name, type flags, coordinates (UTM and WGS84).

    ``turnout``: optional per-station RTW/NEF alerts and turnout times to join by number.
    """
    gdf = load_stations_raw(raw_dir)
    wgs = gdf.to_crs(WGS84)
    df = pl.DataFrame(
        {
            "station_id": gdf["wach_nr"].astype(str).tolist(),
            "station_name": gdf["wach_name"].tolist(),
            "station_type": gdf["wach_typ"].tolist(),
            "district": gdf["bezirk"].tolist(),
            "x": gdf.geometry.x.round(1).tolist(),
            "y": gdf.geometry.y.round(1).tolist(),
            "lon": wgs.geometry.x.round(6).tolist(),
            "lat": wgs.geometry.y.round(6).tolist(),
        }
    ).with_columns(
        career=pl.col("station_type").str.contains(r"\b(FW|RW)\b"),
        ambulance_station=pl.col("station_type").str.contains(r"\bRW\b"),
        volunteer=pl.col("station_type").str.contains("FF"),
        helicopter=pl.col("station_type").str.contains(r"RTH|ITH"),
    )
    if turnout is not None:
        df = df.join(turnout, on="station_id", how="left")
    return df.sort("station_id")


def build_demand_points(raw_dir: Path = GEO_RAW_DIR) -> pl.DataFrame:
    """Populated 100 m census cells inside Berlin, assigned to LOR planning rooms.

    Planning rooms without any populated cell get one point at their representative point
    with population 0 (flag ``fallback``), so every room can receive missions.
    """
    import geopandas as gpd

    plr = load_lor("planning_room", raw_dir)[
        ["plr_id", "plr_name", "bzr_id", "pgr_id", "bez", "geometry"]
    ]
    bbox = plr.to_crs(CENSUS_CRS).total_bounds  # xmin, ymin, xmax, ymax
    cells = read_census(raw_dir).filter(
        pl.col("x_laea").is_between(bbox[0] - 100, bbox[2] + 100),
        pl.col("y_laea").is_between(bbox[1] - 100, bbox[3] + 100),
    )
    pts = gpd.GeoDataFrame(
        cells.to_pandas(),
        geometry=gpd.points_from_xy(cells["x_laea"], cells["y_laea"]),
        crs=CENSUS_CRS,
    ).to_crs(CRS)
    joined = gpd.sjoin(pts, plr, how="inner", predicate="within").drop(columns="index_right")

    missing = plr[~plr["plr_id"].isin(joined["plr_id"])]
    if len(missing):
        rep = missing.copy()
        rep["geometry"] = missing.representative_point()
        rep["cell_id"] = "PLR_" + rep["plr_id"]
        rep["population"] = 0
        joined = gpd.GeoDataFrame(
            pl.concat(
                [
                    pl.from_pandas(joined.drop(columns="geometry")).with_columns(
                        fallback=pl.lit(False)
                    ),
                    pl.from_pandas(
                        rep.drop(columns="geometry")[
                            [
                                "cell_id",
                                "population",
                                "plr_id",
                                "plr_name",
                                "bzr_id",
                                "pgr_id",
                                "bez",
                            ]
                        ]
                    ).with_columns(fallback=pl.lit(True)),
                ],
                how="diagonal",
            ).to_pandas(),
            geometry=list(joined.geometry) + list(rep.geometry),
            crs=CRS,
        )
    else:
        joined["fallback"] = False

    wgs = joined.to_crs(WGS84)
    return pl.DataFrame(
        {
            "point_id": joined["cell_id"].tolist(),
            "planning_room_id": joined["plr_id"].tolist(),
            "district_area_id": joined["bzr_id"].tolist(),
            "prediction_area_id": joined["pgr_id"].tolist(),
            "district": [b.split(" - ", 1)[-1] for b in joined["bez"]],
            "population": joined["population"].astype("int64").tolist(),
            "fallback": joined["fallback"].astype(bool).tolist(),
            "x": joined.geometry.x.round(1).tolist(),
            "y": joined.geometry.y.round(1).tolist(),
            "lon": wgs.geometry.x.round(6).tolist(),
            "lat": wgs.geometry.y.round(6).tolist(),
        }
    ).sort("planning_room_id", "point_id")
