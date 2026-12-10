"""Data dictionary: profile of the processed Parquet files plus field descriptions.

Descriptions come from the Berlin Fire Brigade's upstream description files where they
exist (English preferred). Upstream descriptions that are German only are translated in
``TRANSLATED_DESCRIPTIONS`` (marked †); fields without any upstream description are
described in ``MANUAL_DESCRIPTIONS`` (marked *, our own reading).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import polars as pl

from rdsim.io import DATASETS, Dataset, read_csv_text
from rdsim.paths import BF_MANIFEST, BF_PARQUET_DIR, BF_RAW_DIR, PROJECT_ROOT

_ALERTS = (
    "Number of {v} alerts. Only alerts at the station for high-urgency (critical) missions "
    "where the vehicle actually turned out; volunteer fire brigade alerts removed."
)
_TURNOUT = "Mean turnout time (alert acknowledgement to departure) of {v} alerts, in seconds."

# Translations of upstream descriptions that exist only in German (turnout times).
TRANSLATED_DESCRIPTIONS: dict[str, str] = {
    "wache_nummer": "Station number.",
    "wache_name": "Station name.",
    "start_date": "Start of the reporting period.",
    "end_date": "End of the reporting period.",
    **{
        f"anzahl_alarmierungen_{v}": _ALERTS.format(v=v)
        for v in ["RTW", "NEF", "LHF", "DLK", "ELW"]
    },
    **{
        f"mittlere_ausrueckedauer_{v}": _TURNOUT.format(v=v)
        for v in ["RTW", "NEF", "LHF", "DLK", "ELW"]
    },
}

# Our own descriptions for fields that upstream does not document.
MANUAL_DESCRIPTIONS: dict[str, str] = {
    # path columns
    "source_year": "Year from the source file name (derived).",
    "year": "Year from the source file name (derived).",
    "quarter": "Quarter from the source file name (derived).",
    # Mission_Data
    "mission_date": "Date the mission was created (no time of day).",
    "mission_type": "Mission type (Rettungsdienst = EMS, Brand = fire, Technische Hilfeleistung = technical rescue, …).",
    "dispatchcode_category": "AMPDS chief complaint, two digits (first two characters of the dispatch code).",
    "dispatchcode_category_name": "AMPDS chief complaint, text (German).",
    "dispatchcode_criticality": "AMPDS determinant level of the dispatch code: O (Omega, lowest), A, B, C, D, E (Echo, highest).",
    "mission_location_district": "District (Bezirk) of the mission location; 12 districts.",
    "response_time": "Response time in seconds: mission creation to arrival of the first vehicle, plus a flat 120 s for call-taking and dispatch.",
    "units_non_berlin_involed": "Units from outside Berlin involved (spelling 'involed' as upstream).",
    "units_several_involved": "More than one unit involved.",
    "units_reinforcements_called": "Reinforcements requested.",
    "units_organisations": "Organisations involved, comma-separated (ORG_BFW = Berlin Fire Brigade; ORG_JUH/DRK/ASB/MHD = aid organisations; ORG_BW presumably the Bundeswehr).",
    "firstresponder_alarmed": "First responder alerted.",
    "firstresponder_indication": "Dispatch code indicates a first responder.",
    "firstresponder_first_arrival": "First responder arrived first.",
    "units_first_type": "Vehicle type of the first arriving unit (e.g. RTW-C, RTW-B, NEF, LHF).",
    "emergency_doctor_involved": "Emergency physician (Notarzt) involved.",
    # gaps in the upstream descriptions
    "mission_count_rd5": "Number of EMS missions with emergency category RD5 (forwarded to third parties, e.g. the KV).",
    "call_count_112_answered_within_10_seconds": "Number of 112 calls answered within 10 s.",
    "call_count_112_answered_after_60_seconds": "Number of 112 calls answered after more than 60 s.",
    "Aufwertungen_mit_Aufwertegründen": "Number of missions upgraded (higher priority) with a documented reason.",
    "dispatchcode_hauptbeschwerde_name": "AMPDS chief complaint, text (German).",
    "anzahl": "Number of missions.",
    # Dispatchcodes.xlsx
    "Code": "AMPDS dispatch code (chief complaint + determinant level + subdivision, e.g. 09E01).",
    "Code_Aktiv": "Code is active.",
    "Code_Eindeutig": "Code maps to exactly one emergency category (otherwise it depends e.g. on patient age).",
    "Anzahl_Alter_Pat_Text": "Condition (e.g. patient age) under which the row applies.",
    "Notfallkategorie": "Berlin emergency category (RD1–RD5 with suffixes); determines the resources dispatched.",
    "Anlasstext_Berlin": "Mission reason in the Berlin dispatch system.",
    "Hauptbeschwerde_Text_Original": "AMPDS chief complaint (original text).",
    "Unterteilung_Text_Original": "AMPDS subdivision (original text).",
    "Suffix_Text": "Meaning of a code suffix.",
    "Protokolldisziplin": "Call-taking protocol (AMPDS).",
    "ProQA_Protokolllogik": "Version of the ProQA protocol logic.",
    "ProAQ_Version": "Version of the ProQA software (spelling as upstream).",
    "Einsatzmittelaufgebot vereinfacht": "Simplified resource dispatch for the emergency category (German).",
}

# Known issues per dataset (maintained by hand, from the phase 0 checks).
NOTES: dict[str, list[str]] = {
    "missions": [
        "`mission_data_set_open_data_2017.csv` contains only the header, so 2017 is absent.",
        "Row counts per year are slightly (0.3–0.5 %) below `mission_yearly.mission_count_all`.",
        "`response_time` lies between ≈120 s and exactly 1919 s in every year. Upstream "
        "apparently filters or caps to a plausibility window (cap at 1919 s, reason unknown). "
        "This matters for response-time distributions and calibration.",
        "`dispatchcode_*` is missing for 17–21 % of missions in 2018–2020 and 4–7 % from 2021.",
        "2026 is incomplete (see the manifest for the data state).",
    ],
    "mission_daily": [
        "The definition of “critical” changed on 2025-03-25, the day the new emergency categories "
        "were introduced: before, `mission_count_ems_critical` "
        "≈ RD1–RD4 (≈96 % of EMS missions); from then on ≈ RD1+RD2 (≈60 %). All `*_critical_*` "
        "columns change meaning on that day. See reports/01_exploratory_analysis.",
        "Eight days of 2026 are missing (e.g. 2026-01-23, 2026-11-19).",
        "`mission_count_rd5` equals `kv_daily.Fälle_an_KV_abgegeben` on almost all days.",
    ],
    "mission_monthly": ["Definition change of “critical” on 2025-03-25, see `mission_daily`."],
    "mission_yearly": [
        "Definition change of “critical” on 2025-03-25, see `mission_daily`. The 2025 values "
        "mix both definitions.",
    ],
    "regional_planning_room": [
        "IDs match the LOR geography valid from 2021-01-01 exactly in every year, including "
        "2018–2020 (checked against the Geoportal Berlin geometries).",
        "Time-goal columns (`*_timegoal_*`): the target is not documented in the open data; the "
        "planning target agreed with the Senate is 10 min in 90 % of cases (Berliner Feuerwehr in "
        "Zahlen 2025).",
        "Definition change of “critical” on 2025-03-25; 2025 mixes both definitions.",
    ],
    "turnout_times": [
        "Only alerts at the station for critical missions where the vehicle turned out; "
        "volunteer fire brigade alerts are filtered out.",
        "The number of stations varies slightly by quarter (≈70–74).",
        "From Q2 2025 only alerts under the narrower definition of “critical” are counted; "
        "RTW alerts per quarter drop from ≈85 k to ≈52 k.",
    ],
    "call_daily": [
        "From 2024 only. Calls handled by the fallback system (e.g. New Year's Eve 24/25) are "
        "missing; see `Daily_Data/DISCLAIMER.txt`.",
    ],
    "kv_daily": ["From 2024 only."],
    "missions_by_code": ["Reference period not documented upstream."],
    "dispatchcodes": ["Version date is on the 'Disclaimer' sheet of the XLSX."],
}


def upstream_descriptions(raw_dir: Path = BF_RAW_DIR) -> dict[str, str]:
    """Field name (lower case) → description from the upstream description files."""
    desc: dict[str, str] = {}

    def add(df: pl.DataFrame, key: str, *value_cols: str) -> None:
        for row in df.iter_rows(named=True):
            text = next((row[c] for c in value_cols if row.get(c)), None)
            if row.get(key) and text:
                desc[row[key].strip().lower()] = " ".join(text.split())

    daily = raw_dir / "Daily_Data"
    for f in [
        "BFw_daily_mission_and_regional_data_descriptions.csv",
        "BFw_call_data_descriptions.csv",
    ]:
        if (daily / f).exists():
            add(read_csv_text(daily / f), "Field", "Description", "Beschreibung")
    kv = raw_dir / "KV_Data/field_descriptions.csv"
    if kv.exists():
        add(read_csv_text(kv), "name_deutsch", "description", "beschreibung")
    return desc


def describe(column: str, upstream: dict[str, str]) -> str:
    if column in TRANSLATED_DESCRIPTIONS:
        return TRANSLATED_DESCRIPTIONS[column] + " †"
    if column.lower() in upstream:
        return upstream[column.lower()]
    if column in MANUAL_DESCRIPTIONS:
        return MANUAL_DESCRIPTIONS[column] + " *"
    return "–"


def _fmt(v, plain: bool = False) -> str:
    if v is None:
        return "–"
    if plain:
        return str(v)
    if isinstance(v, float):
        return f"{v:,.1f}"
    if isinstance(v, int):
        return f"{v:,}"
    return str(v)


def profile_column(s: pl.Series) -> dict[str, str]:
    n = s.len()
    nulls = s.null_count()
    nn = s.drop_nulls()
    info = {
        "dtype": str(s.dtype),
        "null": f"{100 * nulls / n:.1f} %" if n else "–",
        "unique": f"{nn.n_unique():,}",
    }
    if nn.len() == 0:
        info["values"] = "–"
    elif s.dtype.is_numeric() or s.dtype == pl.Date:
        plain = s.name.endswith(("year", "quarter"))  # no thousands separator for years
        info["values"] = f"{_fmt(nn.min(), plain)} … {_fmt(nn.max(), plain)}"
        if s.dtype.is_numeric() and not plain:
            info["values"] += f" (median {_fmt(float(nn.median()))})"
    elif s.dtype == pl.Boolean:
        info["values"] = f"{100 * nn.mean():.1f} % true"
    else:
        vc = nn.value_counts(sort=True).head(5)
        tops = [str(v)[:40] for v in vc[s.name].to_list()]
        more = " …" if nn.n_unique() > 5 else ""
        info["values"] = ", ".join(f"`{t}`" for t in tops) + more
    return info


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def dataset_section(ds: Dataset, df: pl.DataFrame, upstream: dict[str, str]) -> str:
    files = ds.files(BF_RAW_DIR)
    src = f"`{ds.pattern}` ({len(files)} files)" if len(files) > 1 else f"`{ds.pattern}`"
    lines = [
        f"### `{ds.name}`",
        "",
        ds.description,
        "",
        f"- File: `data/processed/bf/{ds.name}.parquet`",
        f"- Source: {src}",
        f"- Size: {df.height:,} rows × {df.width} columns",
    ]
    date_cols = [c for c, t in df.schema.items() if t == pl.Date]
    if date_cols:
        c = date_cols[0]
        lines.append(f"- Period (`{c}`): {df[c].min()} to {df[c].max()}")
    lines += [
        "",
        "| Column | Type | Null | Unique | Values | Description |",
        "|---|---|---|---|---|---|",
    ]
    for col in df.columns:
        p = profile_column(df[col])
        lines.append(
            f"| `{col}` | {p['dtype']} | {p['null']} | {p['unique']} | "
            f"{_md_escape(p['values'])} | {_md_escape(describe(col, upstream))} |"
        )
    if notes := NOTES.get(ds.name):
        lines += ["", "**Notes**", ""] + [f"- {n}" for n in notes]
    return "\n".join(lines) + "\n"


def build_markdown(parquet_dir: Path = BF_PARQUET_DIR) -> str:
    upstream = upstream_descriptions()
    manifest = json.loads(BF_MANIFEST.read_text()) if BF_MANIFEST.exists() else {}
    commit = manifest.get("commit", "unknown")
    parts = [
        "# Data dictionary – Berlin Fire Brigade open data",
        "",
        "> Generated by `uv run scripts/build_data_dictionary.py`. Do not edit by hand; "
        "descriptions and notes live in `src/rdsim/dictionary.py`.",
        "",
        f"- Source: [Berliner-Feuerwehr/BF-Open-Data]({manifest.get('source', '')}) "
        f"@ `{commit}` (licence: CC BY 4.0)",
        f"- Downloaded: {manifest.get('downloaded_at', 'unknown')}",
        f"- Generated: {date.today().isoformat()}",
        "- Descriptions without a marker come from the upstream description files; "
        "† = translated from the German upstream description; * = our own reading.",
        "- Column names are kept exactly as published upstream (partly German). "
        "German domain terms are explained in the [glossary](glossary.md).",
        "- Types: CSVs are read entirely as text and typed only after concatenating all years. "
        "IDs stay text (leading zeros). Date fields are `Date`; month fields hold the first "
        "day of the month.",
        "",
        "## Overview",
        "",
        "| Dataset | Rows | Columns | Content |",
        "|---|---|---|---|",
    ]
    frames = {}
    for ds in DATASETS:
        p = parquet_dir / f"{ds.name}.parquet"
        if not p.exists():
            continue
        frames[ds.name] = df = pl.read_parquet(p)
        parts.append(
            f"| [`{ds.name}`](#{ds.name}) | {df.height:,} | {df.width} | "
            f"{_md_escape(ds.description)} |"
        )
    parts += ["", "## Datasets", ""]
    for ds in DATASETS:
        if ds.name in frames:
            parts.append(dataset_section(ds, frames[ds.name], upstream))
    return "\n".join(parts)


def write(path: Path | None = None) -> Path:
    path = path or PROJECT_ROOT / "docs" / "data_dictionary.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_markdown())
    return path
