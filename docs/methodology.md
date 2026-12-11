# Methodology

This document describes the questions, data, assumptions and model of the project. It
grows with the project and becomes the basis of the case study. German terms are
explained in the [glossary](glossary.md).

## Questions

The simulation is meant to answer resource-planning questions quantitatively:

1. **Demand growth:** How does the response time for critical missions change if demand
   rises by 5 / 10 / 20 %?
2. **Handover to the KV:** What is the effect if x % of the missions that are
   transferable by dispatch code are handed over to the out-of-hours medical service?
   (Context: Notfallreform.)
3. **Additional ambulance:** Where does one additional RTW help most? Greedy search over
   the stations.
4. **Station closure:** What does losing one station mean for the neighbouring areas?
5. **Turnout time vs. vehicles:** What does a 30 s shorter turnout time achieve compared
   with one additional vehicle?

## Data

### Berlin Fire Brigade open data (CC BY 4.0)

Source: <https://github.com/Berliner-Feuerwehr/BF-Open-Data>. All fields are documented
in the [data dictionary](data_dictionary.md).

| Dataset | Content | Resolution |
|---|---|---|
| Mission data | Individual missions 2018–today: type, dispatch code category, determinant level, district, response time, first unit type, emergency physician, first responder | one mission; **date only (no time of day)**, **district only** |
| Regional data | Mission counts, critical missions reaching the time goal, response time mean/median/std | year × ~540 planning rooms (also coarser LOR levels) |
| Turnout times | Alerts and mean turnout time per vehicle type | quarter × ~70 stations |
| Daily data | City-wide missions, response times, calls, answer times | day / month / year |
| KV data | Missions potentially transferable to the KV, transferred, returned | day |
| Dispatch codes | AMPDS code → emergency category → resources | – |

Response time as defined upstream: mission creation until the first vehicle arrives,
plus a flat 2 minutes for call-taking and dispatch.

### Geodata (phase 2)

Built and documented in [geodata.md](geodata.md), with sources, licences and known gaps.


- **Stations:** Geoportal Berlin, “Feuerwehr Standorte und Einsatzbereiche” (WFS,
  dl-de/zero-2.0).
- **Planning rooms (LOR):** Geoportal Berlin. The LOR geography changed in 2021, so the
  IDs in the fire brigade data must be matched to the right version.
- **Population:** Census 2022, 100 m grid (alternatively population per LOR from the
  Amt für Statistik Berlin-Brandenburg).
- **Road network:** OpenStreetMap extract (Geofabrik), routing with OSRM.

### Supplementary sources for assumptions

- **Rettungsdienstbericht Bayern (INM, LMU Munich):** hourly demand profiles and
  vehicle commitment times. Needed because the Berlin data contain neither time of day
  nor commitment times.

## Data gaps and assumptions

All assumptions are documented openly and covered by sensitivity analysis where they
matter.

| Gap | Assumption / approach |
|---|---|
| No time of day per mission | Hourly profile from the literature (INM), scaled to Berlin daily counts |
| No exact location | Draw the planning room according to its yearly share; within the room, weight by population (census grid) |
| No commitment time (Bindungszeit) | Lognormal distribution fitted to published quartiles; sensitivity analysis |
| Vehicles per station / shift plans unknown | Estimate from alerts per station, then calibrate; public planning documents where available |
| Travel time with blue lights | OSRM car travel time × factor (calibrated parameter) |
| Hospital transport and return | Included in the commitment time (simplification; vehicle becomes available at its station) |
| Which missions count as “critical” | Changed on 2025-03-25 from ≈RD1–RD4 to RD1+RD2. The model outputs both definitions; definition-stable comparisons use AMPDS determinant levels |

## Simulation model (SimPy)

- **Arrivals:** non-homogeneous Poisson process; daily rate from the daily data, hourly
  profile per assumption.
- **Location:** planning room by yearly share, point within the room by population.
- **Urgency:** distribution of determinant levels / emergency categories from the
  mission data.
- **Dispatch:** nearest available RTW by travel time (station × target-point matrix);
  NEF with probability equal to the observed emergency-physician share.
- **Time chain:** 120 s dispatch allowance + station turnout time (from turnout data) +
  travel time.
- **Commitment:** drawn from the commitment-time distribution, then return to station.
- **Output:** response time per mission → distributions by planning room, district,
  urgency, share within the time goal.

## Calibration and validation

- **Calibrate on 2024:** the last complete year under one definition of “critical”. Fit
  free parameters (vehicles per station, blue-light factor) so the city-wide distribution
  and median match.
- **Validate on 2025/2026:** per-mission response-time distributions by AMPDS level and
  district for 2025 (definition-stable), and medians per planning room for 2026 (new
  definition): MAE, correlation, map of deviations. The 2025 planning-room figures mix
  two definitions and are not used for validation.
- **Same window:** simulated response times are cut to the published 120–1919 s window
  before comparison.
- **Sensitivity analysis:** hourly profile, commitment time, blue-light factor.
- **Replications:** several runs per scenario, reported with confidence intervals.

## Findings from data preparation and exploratory analysis

Details in the [exploratory report](../reports/01_exploratory_analysis/README.md) and the
[data dictionary](data_dictionary.md):

- **Definition change on 2025-03-25:** “critical” went from ≈RD1–RD4 (96 % of EMS
  missions) to RD1+RD2 (60 %). Most of the published 2025 improvement in response times
  and time-goal share is due to this change.
- `response_time` per mission lies between ≈120 s and exactly 1919 s, so upstream
  filters or caps it.
- The planning-room IDs match the LOR 2021 geography exactly in all years.
- Dispatch codes are missing for 13–20 % of EMS missions in 2018–2020 and below 3 % later.
- Emergency category RD5 is in practice the handover to the KV; ≈8 % of EMS missions are
  potentially transferable but not handed over.
- Mean RTW turnout time per station ranges from 62 s to 141 s (2025).

## Limitations

- No time of day and no exact locations: demand in time and space is modelled, not
  observed.
- Fleet size and shift plans are estimated and calibrated, not known.
- The model covers the Berlin EMS only and is a planning tool, not a reproduction of
  real dispatch decisions.
