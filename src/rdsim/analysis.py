"""Descriptive analyses for the exploratory report (phase 1).

Every function returns a polars DataFrame, so the same numbers feed the figures, the
tables in the report and the tests.
"""

from __future__ import annotations

from datetime import date

import polars as pl

from rdsim.io import load

# On this day the published count of "critical" EMS missions drops from ~96 % to ~63 %
# of all EMS missions and from then on matches RD1 + RD2 (see critical_share_daily).
CRITICAL_DEFINITION_BREAK = date(2025, 3, 25)

LEVELS = ["A", "B", "C", "D", "E"]  # AMPDS determinant levels shown in figures (O omitted)
HIGH_URGENCY = ["D", "E"]

KV_POTENTIAL = "Einsätze_potentiell_abgabefähig_an_KV"
KV_HANDED = "Fälle_an_KV_abgegeben"
KV_RETURNED = "von_KV_an_Berliner_Feuerwehr_abgegeben"


def _ems_missions() -> pl.LazyFrame:
    """Missions of type 'Rettungsdienst' (EMS without technical rescue / transfers)."""
    return load("missions", lazy=True).filter(pl.col("mission_type") == "Rettungsdienst")


def last_full_year() -> int:
    """Last calendar year fully covered by the daily data."""
    d = load("mission_daily")["mission_created_date"]
    last = d.max()
    return last.year if (last.month, last.day) == (12, 31) else last.year - 1


# --------------------------------------------------------------------------- demand


def demand_yearly() -> pl.DataFrame:
    """EMS missions per year and per day (per-day rate makes the partial year comparable)."""
    return (
        load("mission_daily")
        .group_by(pl.col("mission_created_date").dt.year().alias("year"))
        .agg(
            pl.len().alias("days"),
            pl.col("mission_count_ems").sum().alias("ems_missions"),
            pl.col("mission_count_ems").mean().alias("ems_per_day"),
            pl.col("mission_count_all").sum().alias("all_missions"),
        )
        .sort("year")
        .with_columns(complete=pl.col("days") >= 365)
    )


def demand_monthly() -> pl.DataFrame:
    """EMS missions per day, by month (complete months only)."""
    return (
        load("mission_daily")
        .group_by(pl.col("mission_created_date").dt.truncate("1mo").alias("month"))
        .agg(pl.len().alias("days"), pl.col("mission_count_ems").mean().alias("ems_per_day"))
        .sort("month")
        .filter(pl.col("days") >= 28)
    )


# --------------------------------------------------------------------------- "critical"


def critical_share_daily() -> pl.DataFrame:
    """Daily EMS, critical and RD1+RD2 counts with 7-day rolling means."""
    d = load("mission_daily").sort("mission_created_date")
    return d.select(
        pl.col("mission_created_date").alias("date"),
        pl.col("mission_count_ems").alias("ems"),
        pl.col("mission_count_ems_critical").alias("critical"),
        (pl.col("mission_count_rd1") + pl.col("mission_count_rd2")).alias("rd1_rd2"),
        (
            pl.col("mission_count_rd1")
            + pl.col("mission_count_rd2")
            + pl.col("mission_count_rd3")
            + pl.col("mission_count_rd4")
        ).alias("rd1_rd4"),
        pl.col("response_time_ems_critical_median").alias("critical_median"),
    ).with_columns(
        (pl.col(c).rolling_mean(7, center=True).alias(f"{c}_7d"))
        for c in ["ems", "critical", "rd1_rd2", "rd1_rd4"]
    )


def critical_definition_check(window_days: int = 60) -> pl.DataFrame:
    """Ratios before/after the break, to show what "critical" corresponds to."""
    d = critical_share_daily()
    b = CRITICAL_DEFINITION_BREAK
    before = d.filter(pl.col("date") < b, pl.col("date") >= b - pl.duration(days=window_days))
    after = d.filter(pl.col("date") >= b, pl.col("date") < b + pl.duration(days=window_days))

    def ratios(x: pl.DataFrame, label: str) -> dict:
        s = x.select(pl.col("ems", "critical", "rd1_rd2", "rd1_rd4").sum()).row(0, named=True)
        return {
            "period": label,
            "critical_per_ems": s["critical"] / s["ems"],
            "critical_per_rd1_rd2": s["critical"] / s["rd1_rd2"],
            "critical_per_rd1_rd4": s["critical"] / s["rd1_rd4"],
        }

    return pl.DataFrame([ratios(before, "before"), ratios(after, "after")])


# --------------------------------------------------------------------------- response times


def response_monthly() -> pl.DataFrame:
    """Published monthly median for 'critical' missions vs. a definition-stable series:
    median per-mission response time of EMS missions with AMPDS level D or E."""
    published = load("mission_monthly").select(
        pl.col("mission_created_month").alias("month"),
        pl.col("response_time_ems_critical_median").alias("published_critical_median"),
    )
    stable = (
        _ems_missions()
        .filter(pl.col("dispatchcode_criticality").is_in(HIGH_URGENCY))
        .group_by(pl.col("mission_date").dt.truncate("1mo").alias("month"))
        .agg(
            pl.col("response_time").median().alias("de_median"),
            pl.col("response_time").count().alias("de_n"),
        )
        .collect()
    )
    days = (
        load("mission_daily")
        .group_by(pl.col("mission_created_date").dt.truncate("1mo").alias("month"))
        .agg(pl.len().alias("days"))
    )
    return (
        published.join(stable, on="month", how="left")
        .join(days, on="month")
        .filter(pl.col("days") >= 28)
        .drop("days")
        .sort("month")
    )


def response_high_urgency_yearly() -> pl.DataFrame:
    """Median response time of EMS missions with AMPDS level D or E, per year."""
    return (
        _ems_missions()
        .filter(pl.col("dispatchcode_criticality").is_in(HIGH_URGENCY))
        .group_by(pl.col("mission_date").dt.year().alias("year"))
        .agg(
            pl.col("response_time").median().alias("median"),
            pl.col("response_time").quantile(0.9).alias("p90"),
            pl.col("response_time").count().alias("n"),
        )
        .sort("year")
        .collect()
    )


def response_by_level_yearly() -> pl.DataFrame:
    """Median and 90th percentile of per-mission response time by year × AMPDS level."""
    return (
        _ems_missions()
        .filter(pl.col("dispatchcode_criticality").is_not_null())
        .group_by(pl.col("mission_date").dt.year().alias("year"), "dispatchcode_criticality")
        .agg(
            pl.col("response_time").median().alias("median"),
            pl.col("response_time").quantile(0.9).alias("p90"),
            pl.col("response_time").count().alias("n"),
        )
        .rename({"dispatchcode_criticality": "level"})
        .sort("year", "level")
        .collect()
    )


def level_mix_yearly() -> pl.DataFrame:
    """Share of EMS missions per AMPDS level and year (missing code = 'none')."""
    return (
        _ems_missions()
        .group_by(
            pl.col("mission_date").dt.year().alias("year"),
            pl.col("dispatchcode_criticality").fill_null("none").alias("level"),
        )
        .agg(pl.len().alias("n"))
        .with_columns(share=pl.col("n") / pl.col("n").sum().over("year"))
        .sort("year", "level")
        .collect()
    )


def response_by_district(years: tuple[int, int]) -> pl.DataFrame:
    """Median and P90 response time of level D/E EMS missions per district, for two years."""
    return (
        _ems_missions()
        .filter(
            pl.col("dispatchcode_criticality").is_in(HIGH_URGENCY),
            pl.col("mission_date").dt.year().is_in(list(years)),
        )
        .group_by("mission_location_district", pl.col("mission_date").dt.year().alias("year"))
        .agg(
            pl.col("response_time").median().alias("median"),
            pl.col("response_time").quantile(0.9).alias("p90"),
            pl.col("response_time").count().alias("n"),
        )
        .rename({"mission_location_district": "district"})
        .collect()
        .pivot(on="year", index="district", values=["median", "p90", "n"])
        .sort(f"median_{years[1]}")
    )


def planning_room_year(year: int, min_critical: int = 100) -> pl.DataFrame:
    """Critical-mission response time and time-goal share per planning room.

    Rooms with fewer than ``min_critical`` critical missions are flagged as sparse.
    """
    return (
        load("regional_planning_room")
        .filter(pl.col("year") == year)
        .select(
            "planning_room_id",
            "planning_room_name",
            pl.col("mission_count_ems_critical").alias("critical_n"),
            pl.col("response_time_ems_critical_median").alias("median"),
            (
                pl.col("mission_count_ems_critical_timegoal_reached")
                / pl.col("mission_count_ems_critical_timegoal_computed")
            ).alias("timegoal_share"),
        )
        .with_columns(sparse=pl.col("critical_n") < min_critical)
    )


def timegoal_citywide() -> pl.DataFrame:
    """City-wide share of critical EMS missions within the time goal, per year."""
    return (
        load("regional_planning_room")
        .group_by("year")
        .agg(
            pl.col("mission_count_ems_critical_timegoal_reached").sum().alias("reached"),
            pl.col("mission_count_ems_critical_timegoal_computed").sum().alias("computed"),
        )
        .with_columns(share=pl.col("reached") / pl.col("computed"))
        .sort("year")
    )


# --------------------------------------------------------------------------- turnout


def turnout_station_year(vehicle: str = "RTW") -> pl.DataFrame:
    """Alert-weighted mean turnout time per station and year."""
    n, t = f"anzahl_alarmierungen_{vehicle}", f"mittlere_ausrueckedauer_{vehicle}"
    return (
        load("turnout_times")
        .filter(pl.col(n).is_not_null(), pl.col(t).is_not_null(), pl.col(n) > 0)
        .group_by("year", "wache_nummer")
        .agg(
            pl.col("wache_name").last(),
            pl.col(n).sum().alias("alerts"),
            ((pl.col(n) * pl.col(t)).sum() / pl.col(n).sum()).alias("turnout_s"),
            pl.len().alias("quarters"),
        )
        .sort("year", "wache_nummer")
    )


def turnout_citywide_quarterly(vehicle: str = "RTW") -> pl.DataFrame:
    """Alert-weighted city-wide mean turnout time per quarter."""
    n, t = f"anzahl_alarmierungen_{vehicle}", f"mittlere_ausrueckedauer_{vehicle}"
    return (
        load("turnout_times")
        .filter(pl.col(n).is_not_null(), pl.col(t).is_not_null(), pl.col(n) > 0)
        .group_by("year", "quarter")
        .agg(
            pl.col("start_date").min(),
            pl.col("end_date").max(),
            pl.col(n).sum().alias("alerts"),
            ((pl.col(n) * pl.col(t)).sum() / pl.col(n).sum()).alias("turnout_s"),
            pl.len().alias("stations"),
        )
        .sort("year", "quarter")
    )


# --------------------------------------------------------------------------- KV


def kv_monthly() -> pl.DataFrame:
    """Monthly KV figures relative to EMS missions (complete months only)."""
    kv = load("kv_daily").rename({"datum": "date"})
    ems = load("mission_daily").select(
        pl.col("mission_created_date").alias("date"), pl.col("mission_count_ems").alias("ems")
    )
    return (
        kv.join(ems, on="date", how="inner")
        .group_by(pl.col("date").dt.truncate("1mo").alias("month"))
        .agg(
            pl.len().alias("days"),
            pl.col("ems", KV_POTENTIAL, KV_HANDED, KV_RETURNED).sum(),
        )
        .filter(pl.col("days") >= 28)
        .with_columns(
            potential_share_of_ems=pl.col(KV_POTENTIAL) / pl.col("ems"),
            handed_share_of_potential=pl.col(KV_HANDED) / pl.col(KV_POTENTIAL),
            handed_share_of_ems=pl.col(KV_HANDED) / pl.col("ems"),
        )
        .sort("month")
    )
