"""Build the figures and generated tables of the exploratory report (phase 1).

    uv run scripts/build_eda_report.py

Writes reports/01_exploratory_analysis/figures/*.png and .../tables.md. The report text
(README.md in that folder) is written by hand and refers to these outputs.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.ticker as mticker
import numpy as np
import polars as pl
from matplotlib.patches import Patch

from rdsim import analysis as a
from rdsim import plotting as p
from rdsim.geo import load_lor
from rdsim.io import load
from rdsim.paths import PROJECT_ROOT

OUT = PROJECT_ROOT / "reports" / "01_exploratory_analysis"
FIG = OUT / "figures"
BREAK = a.CRITICAL_DEFINITION_BREAK


def _mark_break(ax, label: str = "25 Mar 2025:\n“critical” redefined", y: float = 0.97) -> None:
    x = mdates.date2num(BREAK)
    ax.axvline(x, color=p.INK_2, linewidth=0.8)
    ax.text(
        x,
        y,
        " " + label.replace("\n", "\n "),
        transform=ax.get_xaxis_transform(),
        fontsize=8.5,
        color=p.INK_2,
        va="top",
        ha="left",
    )


def _end_label(ax, x, y, text, dy=0.0) -> None:
    ax.annotate(
        text,
        (x, y),
        xytext=(6, dy),
        textcoords="offset points",
        fontsize=9,
        color=p.INK,
        va="center",
        ha="left",
        annotation_clip=False,
    )


# --------------------------------------------------------------------------- figures


def fig_demand() -> Path:
    m = a.demand_monthly()
    fig, ax = p.new_figure(
        "EMS missions per day, monthly average",
        "All EMS missions as counted in the daily data, Berlin, Jan 2018 – Nov 2026",
    )
    ax.plot(m["month"], m["ems_per_day"], color=p.BLUE)
    ax.set_ylim(0, None)
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    last = m.row(-1, named=True)
    _end_label(ax, last["month"], last["ems_per_day"], f"{last['ems_per_day']:,.0f}")
    p.footnote(fig)
    return p.save(fig, FIG / "01_demand.png")


def fig_critical_break() -> Path:
    d = a.critical_share_daily().filter(
        pl.col("date").is_between(date(2024, 11, 1), date(2025, 6, 30))
    )
    fig, ax = p.new_figure(
        "EMS missions per day by category, 7-day average",
        "Published “critical” count vs. emergency categories RD1–RD4 and RD1+RD2",
    )
    series = [
        ("ems_7d", "All EMS", p.CONTEXT, 1.5),
        ("rd1_rd4_7d", "RD1–RD4", p.ORANGE, 2),
        ("critical_7d", "Published “critical”", p.BLUE, 2.5),
        ("rd1_rd2_7d", "RD1+RD2", p.AQUA, 2),
    ]
    for col, label, color, lw in series:
        ax.plot(d["date"], d[col], color=color, linewidth=lw, label=label)
    ax.set_ylim(0, None)
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    _mark_break(ax, y=0.30)
    ax.legend(loc="lower left", ncol=4, bbox_to_anchor=(0, -0.02))
    p.footnote(fig)
    return p.save(fig, FIG / "02_critical_definition_break.png")


def fig_response_published_vs_stable() -> Path:
    r = a.response_monthly()
    fig, ax = p.new_figure(
        "Median response time, monthly",
        "Published median for “critical” missions vs. median of EMS missions "
        "with AMPDS level D or E",
    )
    ax.plot(
        r["month"], r["published_critical_median"], color=p.ORANGE, label="Published “critical”"
    )
    ax.plot(r["month"], r["de_median"], color=p.BLUE, label="AMPDS level D/E (definition-stable)")
    ax.set_ylim(450, 700)
    ax.set_ylabel("seconds")
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    _mark_break(ax, y=0.22)
    ax.legend(loc="upper left", ncol=2)
    p.footnote(
        fig, p.SOURCE + ". Response time includes a flat 120 s for call-taking and dispatch."
    )
    return p.save(fig, FIG / "03_response_published_vs_stable.png")


def fig_response_by_level() -> Path:
    lv = a.response_by_level_yearly().filter(pl.col("level").is_in(a.LEVELS))
    fig, ax = p.new_figure(
        "Median response time by AMPDS determinant level, yearly",
        "EMS missions; E = highest urgency. 2026: Jan – early Dec",
    )
    fig.subplots_adjust(right=0.88)
    for lvl in a.LEVELS:
        s = lv.filter(pl.col("level") == lvl).sort("year")
        ax.plot(s["year"], s["median"], color=p.LEVEL_COLORS[lvl], marker="o", markersize=4)
        _end_label(ax, s["year"][-1], s["median"][-1], f"{lvl}  {s['median'][-1]:.0f} s")
    ax.set_ylabel("seconds")
    ax.set_ylim(450, 750)
    ax.xaxis.set_major_locator(mticker.MultipleLocator(1))
    p.footnote(fig, p.SOURCE + ". Level O (≈0.5 % of missions) and missions without code omitted.")
    return p.save(fig, FIG / "04_response_by_level.png")


def fig_districts(years=(2018, 2025)) -> Path:
    d = a.response_by_district(years).sort(f"median_{years[1]}", descending=True)
    y0, y1 = (f"median_{y}" for y in years)
    fig, ax = p.new_figure(
        "Median response time by district, AMPDS level D/E",
        f"EMS missions, {years[0]} vs. {years[1]}",
        size=(8, 5),
    )
    fig.subplots_adjust(left=0.27)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", visible=True)
    ys = np.arange(d.height)
    ax.hlines(ys, d[y0], d[y1], color=p.GRID, linewidth=2, zorder=1)
    ax.scatter(
        d[y0],
        ys,
        s=60,
        color=p.LEVEL_COLORS["A"],
        label=str(years[0]),
        zorder=2,
        edgecolors=p.SURFACE,
        linewidths=2,
    )
    ax.scatter(
        d[y1],
        ys,
        s=60,
        color=p.LEVEL_COLORS["D"],
        label=str(years[1]),
        zorder=3,
        edgecolors=p.SURFACE,
        linewidths=2,
    )
    ax.set_yticks(ys, d["district"])
    ax.set_xlabel("seconds")
    ax.legend(loc="lower left", ncol=2, bbox_to_anchor=(0, 1.0), handletextpad=0.2)
    p.footnote(fig)
    return p.save(fig, FIG / "05_districts.png")


def fig_map_planning_rooms(year: int = 2024) -> Path:
    gdf = load_lor("planning_room")
    data = a.planning_room_year(year).to_pandas()
    gdf = gdf.merge(data, left_on="plr_id", right_on="planning_room_id", how="left")
    bins = [0, 540, 570, 600, 630, 660, 700, 10_000]
    labels = ["< 540", "540–570", "570–600", "600–630", "630–660", "660–700", "≥ 700"]
    gdf["cls"] = np.digitize(gdf["median"], bins[1:-1])
    fig, ax = p.new_figure(
        f"Median response time for critical EMS missions by planning room, {year}",
        f"542 LOR planning rooms; {year} uses the pre-2025 definition of “critical”",
        size=(9, 7),
    )
    fig.subplots_adjust(top=0.88, bottom=0.08, left=0.02, right=0.78)
    ax.set_axis_off()
    ok = gdf[~gdf["sparse"]]
    for i, color in enumerate(p.SEQ_BLUE):
        part = ok[ok["cls"] == i]
        if len(part):
            part.plot(ax=ax, color=color, edgecolor=p.SURFACE, linewidth=0.3)
    gdf[gdf["sparse"]].plot(ax=ax, color=p.NO_DATA, edgecolor=p.SURFACE, linewidth=0.3)
    districts = gdf.dissolve(by="bez")
    districts.boundary.plot(ax=ax, color=p.INK, linewidth=0.6)
    handles = [Patch(color=c, label=f"{lab} s") for c, lab in zip(p.SEQ_BLUE, labels, strict=True)]
    handles.append(Patch(color=p.NO_DATA, label="< 100 critical missions"))
    ax.legend(
        handles=handles,
        loc="lower left",
        bbox_to_anchor=(1.0, 0.05),
        fontsize=8.5,
        title="Median",
        title_fontsize=9,
        alignment="left",
    )
    p.footnote(
        fig,
        p.SOURCE + "; LOR geometries: Amt für Statistik Berlin-Brandenburg "
        "(CC BY 3.0 DE).\nBlack lines: district boundaries.",
    )
    return p.save(fig, FIG / "06_map_planning_rooms.png")


def fig_turnout_stations(year: int = 2025) -> Path:
    s = a.turnout_station_year().filter(pl.col("year") == year, pl.col("quarters") == 4)
    fig, ax = p.new_figure(
        f"Mean RTW turnout time per station, {year}",
        "Alert to departure, alert-weighted over four quarters; one bar = number of stations",
    )
    bins = np.arange(55, 150, 5)
    ax.hist(s["turnout_s"], bins=bins, color=p.BLUE, edgecolor=p.SURFACE, linewidth=2)
    med = float(s["turnout_s"].median())
    ax.axvline(med, color=p.INK_2, linewidth=0.8)
    ax.text(
        med,
        0.97,
        f"  median {med:.0f} s",
        transform=ax.get_xaxis_transform(),
        fontsize=9,
        color=p.INK_2,
        va="top",
    )
    ax.set_xlabel("seconds")
    ax.set_ylabel("stations")
    ax.yaxis.set_major_locator(mticker.MaxNLocator(integer=True))
    p.footnote(fig, p.SOURCE + f". {s.height} stations with RTW alerts in all four quarters.")
    return p.save(fig, FIG / "07_turnout_stations.png")


def fig_turnout_trend() -> Path:
    t = a.turnout_citywide_quarterly()
    fig, ax = p.new_figure(
        "Mean RTW turnout time, city-wide, quarterly",
        "Alert-weighted mean over all stations; critical missions only",
    )
    x = [date(y, 3 * q - 1, 15) for y, q in zip(t["year"], t["quarter"], strict=True)]
    ax.plot(x, t["turnout_s"], color=p.BLUE, marker="o", markersize=4)
    ax.set_ylim(60, 100)
    ax.set_ylabel("seconds")
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    _mark_break(ax, label="from Q2 2025: narrower\n“critical” definition", y=0.22)
    p.footnote(fig)
    return p.save(fig, FIG / "08_turnout_trend.png")


def fig_kv() -> Path:
    k = a.kv_monthly()
    fig, ax = p.new_figure(
        "Missions transferable to and handed over to the KV, share of EMS missions",
        "Monthly; KV = out-of-hours medical service of the Kassenärztliche Vereinigung",
    )
    fig.subplots_adjust(right=0.85)
    ax.plot(k["month"], k["potential_share_of_ems"] * 100, color=p.BLUE)
    ax.plot(k["month"], k["handed_share_of_ems"] * 100, color=p.ORANGE)
    last = k.row(-1, named=True)
    _end_label(ax, last["month"], last["potential_share_of_ems"] * 100, "potentially\ntransferable")
    _end_label(ax, last["month"], last["handed_share_of_ems"] * 100, "handed over")
    ax.set_ylim(0, 20)
    ax.yaxis.set_major_locator(mticker.MultipleLocator(5))
    ax.yaxis.set_major_formatter(mticker.PercentFormatter(decimals=0))
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 7]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    p.footnote(fig)
    return p.save(fig, FIG / "09_kv.png")


# --------------------------------------------------------------------------- tables


def _md(df: pl.DataFrame, fmt: dict[str, str] | None = None) -> str:
    fmt = fmt or {}
    head = "| " + " | ".join(df.columns) + " |\n|" + "---|" * df.width + "\n"
    rows = []
    for r in df.iter_rows(named=True):
        cells = []
        for c, v in r.items():
            if v is None:
                cells.append("–")
            elif c in fmt:
                cells.append(format(v, fmt[c]))
            else:
                cells.append(str(v))
        rows.append("| " + " | ".join(cells) + " |")
    return head + "\n".join(rows) + "\n"


def tables() -> str:
    parts = [
        "# Tables – exploratory analysis",
        "",
        "> Generated by `uv run scripts/build_eda_report.py`. Response times in seconds.",
        "",
    ]

    dy = a.demand_yearly().select("year", "days", "ems_missions", "ems_per_day")
    parts += ["## EMS missions per year", "", _md(dy, {"ems_missions": ",", "ems_per_day": ",.0f"})]

    cc = a.critical_definition_check()
    parts += [
        f"## “Critical” before and after {BREAK} (60 days each)",
        "",
        _md(cc, {c: ".3f" for c in cc.columns[1:]}),
    ]

    hu = a.response_high_urgency_yearly().join(
        load("mission_yearly").select(
            pl.col("mission_created_year").alias("year"),
            pl.col("response_time_ems_critical_median").alias("published_critical_median"),
        ),
        on="year",
    )
    parts += [
        "## Median response time: AMPDS level D/E vs. published “critical”",
        "",
        _md(hu, {"median": ".0f", "p90": ".0f", "n": ",", "published_critical_median": ".0f"}),
    ]

    lv = a.response_by_level_yearly()
    med = lv.pivot(on="level", index="year", values="median").select("year", *a.LEVELS, "O")
    p90 = lv.pivot(on="level", index="year", values="p90").select("year", *a.LEVELS, "O")
    f = {c: ".0f" for c in [*a.LEVELS, "O"]}
    parts += [
        "## Median response time by AMPDS level",
        "",
        _md(med, f),
        "## 90th percentile response time by AMPDS level",
        "",
        _md(p90, f),
    ]

    mix = (
        a.level_mix_yearly()
        .pivot(on="level", index="year", values="share")
        .select("year", "O", *a.LEVELS, "none")
    )
    parts += [
        "## Share of EMS missions by AMPDS level",
        "",
        _md(mix, {c: ".1%" for c in mix.columns[1:]}),
    ]

    dist = a.response_by_district((2018, 2025)).with_columns(
        change=pl.col("median_2025") - pl.col("median_2018")
    )
    parts += [
        "## Response time by district, AMPDS level D/E",
        "",
        _md(
            dist.select(
                "district", "median_2018", "median_2025", "change", "p90_2018", "p90_2025", "n_2025"
            ),
            {
                "median_2018": ".0f",
                "median_2025": ".0f",
                "change": "+.0f",
                "p90_2018": ".0f",
                "p90_2025": ".0f",
                "n_2025": ",",
            },
        ),
    ]

    tg = a.timegoal_citywide()
    parts += [
        "## Critical missions within the time goal, city-wide",
        "",
        _md(tg, {"reached": ",", "computed": ",", "share": ".1%"}),
    ]

    pr = a.planning_room_year(2024).filter(~pl.col("sparse"))
    q = pr.select(
        pl.col("median").quantile(x).alias(f"p{int(x * 100)}") for x in [0.0, 0.1, 0.5, 0.9, 1.0]
    )
    parts += [
        "## Planning rooms 2024: distribution of the median (≥ 100 critical missions)",
        "",
        _md(q, {c: ".0f" for c in q.columns}),
        "Slowest ten:",
        "",
        _md(
            pr.sort("median", descending=True)
            .head(10)
            .select("planning_room_id", "planning_room_name", "critical_n", "median"),
            {"median": ".0f"},
        ),
    ]

    st = a.turnout_station_year().filter(pl.col("year") == 2025, pl.col("quarters") == 4)
    parts += [
        "## RTW turnout time per station, 2025 (fastest and slowest five)",
        "",
        _md(
            pl.concat([st.sort("turnout_s").head(5), st.sort("turnout_s").tail(5)]).select(
                "wache_nummer", "wache_name", "alerts", "turnout_s"
            ),
            {"alerts": ",", "turnout_s": ".0f"},
        ),
    ]

    tt = a.turnout_citywide_quarterly().select("year", "quarter", "alerts", "turnout_s", "stations")
    parts += [
        "## RTW turnout time, city-wide per quarter",
        "",
        _md(tt, {"alerts": ",", "turnout_s": ".1f"}),
    ]

    k = a.kv_monthly().select(
        "month",
        "ems",
        a.KV_POTENTIAL,
        a.KV_HANDED,
        "potential_share_of_ems",
        "handed_share_of_potential",
        "handed_share_of_ems",
    )
    parts += [
        "## KV figures per month",
        "",
        _md(
            k,
            {
                "ems": ",",
                a.KV_POTENTIAL: ",",
                a.KV_HANDED: ",",
                "potential_share_of_ems": ".1%",
                "handed_share_of_potential": ".1%",
                "handed_share_of_ems": ".1%",
            },
        ),
    ]
    return "\n".join(parts)


def main() -> int:
    p.apply_style()
    for f in [
        fig_demand,
        fig_critical_break,
        fig_response_published_vs_stable,
        fig_response_by_level,
        fig_districts,
        fig_map_planning_rooms,
        fig_turnout_stations,
        fig_turnout_trend,
        fig_kv,
    ]:
        print(f"written: {f().relative_to(PROJECT_ROOT)}")
    (OUT / "tables.md").write_text(tables())
    print(f"written: {(OUT / 'tables.md').relative_to(PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
