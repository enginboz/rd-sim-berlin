"""Load raw data (Berlin Fire Brigade CSV/XLSX), assign types and store as Parquet.

Principle: every CSV is first read entirely as text (no type guessing by Polars on the
first rows); yearly/quarterly files are concatenated and only then typed column by column.
This keeps IDs with leading zeros intact and surfaces schema changes between years.
"""

from __future__ import annotations

import io
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from rdsim.paths import BF_PARQUET_DIR, BF_RAW_DIR

# Columns that always stay text (IDs, codes with leading zeros).
STRING_COLUMNS = {
    "planning_room_id",
    "district_area_id",
    "prediction_area_id",
    "dispatchcode_category",
    "wache_nummer",
}
DATE_COLUMNS = {
    "mission_date",
    "mission_created_date",
    "calls_received_day",
    "datum",
    "start_date",
    "end_date",
}
MONTH_COLUMNS = {"mission_created_month", "calls_received_month"}
BOOL_VALUES = {"true", "false"}
# Columns stored as integers even when upstream writes "123.0"
# (counts, per-mission seconds, turnout durations rounded to whole seconds).
INTEGER_LIKE = re.compile(
    r"(^|_)(count|anzahl|year|quarter)(_|$)|^response_time$|^mittlere_ausrueckedauer_", re.I
)


# --------------------------------------------------------------------------- reading


def decode_bytes(raw: bytes) -> str:
    """UTF-8 (with/without BOM), else Windows-1252 (two upstream description files)."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def read_csv_text(path: Path) -> pl.DataFrame:
    """Read a CSV with all columns as strings; drop the pandas index column ("")."""
    text = decode_bytes(path.read_bytes())
    df = pl.read_csv(io.StringIO(text), infer_schema=False, null_values=[""])
    drop = [c for c in df.columns if c == "" or c.startswith("__UNNAMED__")]
    return df.drop(drop)


def _is_integral(s: pl.Series) -> bool:
    nn = s.drop_nulls()
    return nn.len() == 0 or bool((nn == nn.round(0)).all())


def infer_types(df: pl.DataFrame) -> pl.DataFrame:
    """Convert string columns to Bool / Date / Int64 / Float64 where lossless."""
    out = []
    for name in df.columns:
        s = df[name]
        if s.dtype != pl.String or name in STRING_COLUMNS:
            out.append(s)
            continue
        nn = s.drop_nulls()
        if nn.len() == 0:
            out.append(s)
        elif name in DATE_COLUMNS:
            out.append(s.str.to_date("%Y-%m-%d", strict=True))
        elif name in MONTH_COLUMNS:
            out.append((s + "-01").str.to_date("%Y-%m-%d", strict=True))
        elif set(nn.str.to_lowercase().unique().to_list()) <= BOOL_VALUES:
            out.append(s.str.to_lowercase() == "true")
        else:
            as_float = s.cast(pl.Float64, strict=False)
            if as_float.null_count() != s.null_count():
                out.append(s)  # real text
            elif not nn.str.contains(r"[.eE]").any() or (
                INTEGER_LIKE.search(name) and _is_integral(as_float)
            ):
                out.append(as_float.cast(pl.Int64))
            else:
                out.append(as_float)
    return pl.DataFrame(out)


def _concat_text(frames: list[pl.DataFrame]) -> pl.DataFrame:
    frames = [f for f in frames if f.height > 0] or frames[:1]
    return pl.concat(frames, how="diagonal")


# --------------------------------------------------------------------------- datasets


@dataclass(frozen=True)
class Dataset:
    """One target Parquet file, built from one or more raw files."""

    name: str
    pattern: str  # glob relative to data/raw/bf_open_data
    description: str
    # regex on the file name → extra columns (named groups), e.g. year/quarter
    path_columns: str | None = None
    reader: Callable[[Path], pl.DataFrame] = read_csv_text
    sort_by: tuple[str, ...] = field(default_factory=tuple)

    def files(self, raw_dir: Path) -> list[Path]:
        return sorted(raw_dir.glob(self.pattern))


def _xlsx_sheet(sheet: str) -> Callable[[Path], pl.DataFrame]:
    def read(path: Path) -> pl.DataFrame:
        df = pl.read_excel(path, sheet_name=sheet, infer_schema_length=0)
        df = df.rename({c: c.strip() for c in df.columns})
        # normalise zero-width and non-breaking spaces from the Excel file
        return df.with_columns(pl.col(pl.String).str.replace_all("​", "").str.strip_chars())

    return read


DATASETS: list[Dataset] = [
    Dataset(
        "missions",
        "Mission_Data/mission_data_set_open_data_*.csv",
        "Individual missions (one row per mission); date and district only.",
        path_columns=r"_(?P<source_year>\d{4})\.csv$",
        sort_by=("mission_date",),
    ),
    Dataset(
        "regional_planning_room",
        "Regional_Data/*/BFw_planning_room_data_*.csv",
        "Yearly figures per planning room (LOR Planungsraum, ~540).",
        path_columns=r"_(?P<year>\d{4})\.csv$",
        sort_by=("year", "planning_room_id"),
    ),
    Dataset(
        "regional_district_area",
        "Regional_Data/*/BFw_district_area_data_*.csv",
        "Yearly figures per district area (LOR Bezirksregion, ~140).",
        path_columns=r"_(?P<year>\d{4})\.csv$",
        sort_by=("year", "district_area_id"),
    ),
    Dataset(
        "regional_prediction_area",
        "Regional_Data/*/BFw_prediction_area_data_*.csv",
        "Yearly figures per prediction area (LOR Prognoseraum, ~58).",
        path_columns=r"_(?P<year>\d{4})\.csv$",
        sort_by=("year", "prediction_area_id"),
    ),
    Dataset(
        "turnout_times",
        "Turnout_Times/crew_turnout_times_*_q*.csv",
        "Alerts and mean turnout time (s) per station and vehicle type, quarterly.",
        path_columns=r"_(?P<year>\d{4})_q(?P<quarter>\d)\.csv$",
        sort_by=("year", "quarter", "wache_nummer"),
    ),
    Dataset(
        "turnout_times_current",
        "Turnout_Times/crew_turnout_times_current.csv",
        "Like turnout_times, but over the last 30 days before the data state.",
        sort_by=("wache_nummer",),
    ),
    Dataset(
        "mission_daily",
        "Daily_Data/BFw_mission_data_daily.csv",
        "City-wide mission counts and response times per day.",
        sort_by=("mission_created_date",),
    ),
    Dataset(
        "mission_monthly",
        "Daily_Data/BFw_mission_data_monthly.csv",
        "City-wide mission counts and response times per month (date = first of month).",
        sort_by=("mission_created_month",),
    ),
    Dataset(
        "mission_yearly",
        "Daily_Data/BFw_mission_data_yearly.csv",
        "City-wide mission counts and response times per year.",
        sort_by=("mission_created_year",),
    ),
    Dataset(
        "mission_yearly_emergency_categories",
        "Daily_Data/BFw_mission_data_yearly_notfallkategorien.csv",
        "Missions per year by emergency category RD1–RD5.",
        sort_by=("mission_created_year",),
    ),
    Dataset(
        "missions_by_code",
        "Daily_Data/missions_by_code.csv",
        "Missions by chief complaint (period not documented upstream).",
    ),
    Dataset(
        "call_daily",
        "Daily_Data/BFw_call_data_daily.csv",
        "Calls to the dispatch centre and answer times per day (from 2024).",
        sort_by=("calls_received_day",),
    ),
    Dataset(
        "call_monthly",
        "Daily_Data/BFw_call_data_monthly.csv",
        "Calls and answer times per month (date = first of month).",
        sort_by=("calls_received_month",),
    ),
    Dataset(
        "call_yearly",
        "Daily_Data/BFw_call_data_yearly.csv",
        "Calls and answer times per year.",
        sort_by=("calls_received_year",),
    ),
    Dataset(
        "kv_daily",
        "KV_Data/daily_kv_data.csv",
        "Missions potentially transferable to the KV, transferred and returned, per day.",
        sort_by=("datum",),
    ),
    Dataset(
        "dispatchcodes",
        "Dispatchcodes/dispatchcode_to_resource_requirement.xlsx",
        "AMPDS dispatch codes → emergency category / resources (sheet 'AMPDS-Codes').",
        reader=_xlsx_sheet("AMPDS-Codes"),
        sort_by=("Code",),
    ),
    Dataset(
        "dispatch_emergency_categories",
        "Dispatchcodes/dispatchcode_to_resource_requirement.xlsx",
        "Legend: emergency category → simplified resource dispatch.",
        reader=_xlsx_sheet("Legende Notfallkategorie"),
    ),
]
DATASETS_BY_NAME = {d.name: d for d in DATASETS}


def build_dataset(ds: Dataset, raw_dir: Path = BF_RAW_DIR) -> pl.DataFrame:
    files = ds.files(raw_dir)
    if not files:
        raise FileNotFoundError(f"{ds.name}: no files for {ds.pattern} in {raw_dir}")
    frames = []
    for path in files:
        df = ds.reader(path)
        if ds.path_columns:
            m = re.search(ds.path_columns, path.name)
            if not m:
                raise ValueError(f"{path.name} does not match {ds.path_columns}")
            df = df.with_columns(
                [pl.lit(v, dtype=pl.String).alias(k) for k, v in m.groupdict().items()]
            )
        frames.append(df)
    df = infer_types(_concat_text(frames))
    if ds.path_columns:  # path columns first
        extra = list(re.compile(ds.path_columns).groupindex)
        df = df.select(extra + [c for c in df.columns if c not in extra])
    if ds.sort_by:
        df = df.sort(list(ds.sort_by), maintain_order=True)
    return df


def write_parquet(df: pl.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.part")
    df.write_parquet(tmp, compression="zstd", statistics=True)
    tmp.replace(path)


def parquet_path(name: str, out_dir: Path = BF_PARQUET_DIR) -> Path:
    return out_dir / f"{name}.parquet"


def load(name: str, out_dir: Path = BF_PARQUET_DIR, lazy: bool = False):
    """Load a processed dataset, e.g. ``load("missions", lazy=True)``."""
    p = parquet_path(name, out_dir)
    if not p.exists():
        raise FileNotFoundError(f"{p} missing – run `uv run scripts/build_parquet.py` first.")
    return pl.scan_parquet(p) if lazy else pl.read_parquet(p)
