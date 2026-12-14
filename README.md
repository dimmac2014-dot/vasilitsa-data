# 25 Winters from Above: Snow Cover at Vasilitsa Ski Resort (2000–2025)

![Weekly snow cover: 2000–2013 vs 2013–2025](images/weekly_curve.jpg)

Daily satellite analysis of snow cover around the slopes of Vasilitsa ski resort (Pindus mountains, Grevena, Greece), using NASA MODIS/Terra data.
Built with Python (data download and processing) and Power BI (report).

📄 Full study (Greek): [visitvasilitsa.gr/25-cheimones-chioni-vasilitsa](https://visitvasilitsa.gr/25-cheimones-chioni-vasilitsa/)

> **Στα ελληνικά:** Ανάλυση της χιονοκάλυψης στη Βασιλίτσα μέρα προς μέρα, για 25 χειμώνες (2000-01 έως 2024-25), με δορυφορικά δεδομένα NASA MODIS/Terra. Τα δεδομένα κατέβηκαν και επεξεργάστηκαν με Python, και τα γραφήματα έγιναν σε Power BI. Τα βασικά ευρήματα και η μεθοδολογία είναι παρακάτω (στα αγγλικά). Ολόκληρη η μελέτη στα ελληνικά είναι στο παραπάνω link.

---

## Key findings

Comparison of seasons 2000-01 to 2012-13 with 2013-14 to 2024-25 (25 full seasons, October–June):

| Indicator | 2000–2013 | 2013–2025 | Trend | Significance |
|---|---|---|---|---|
| Days with snow per season | 126 | 102 (−19%) | −15 days / decade | p ≈ 0.08 (indicative) |
| Longest continuous snow spell | 106 days | 64 days | −24 days / decade | p ≈ 0.03 |
| Last day with snow | ~28 April | ~7 April | −16 days / decade | **p ≈ 0.001** |
| First day with snow | ~16 Nov | ~19 Nov | no change | p ≈ 0.56 |
| Mean snow cover, Dec–Mar | 82% | 70% | | p ≈ 0.06 |

*Trend: linear slope. Significance: Mann-Kendall / Kendall's τ against season year.*

- **Snow still arrives on time** (mid to late November), but the **core of winter is less complete**: from mid-December to February, weekly cover dropped from a steady 86–93% to 10–25 points lower, with mid-winter melt events.
- **Snow leaves earlier.** Cover falls below 50% around 29 March, compared with about 16 April before, roughly 2.5 weeks earlier.
- **Poor seasons are more frequent.** No season had fewer than 90 snow days before 2015; five have since, including the last three in a row.
- **Good winters still happen:** 2018-19 (135 days) and 2021-22 (139 days).

---

## Data

- **Source:** NASA NSIDC DAAC, **MOD10A1F Version 7**: MODIS/Terra cloud-gap-filled (CGF) snow cover, daily, 500 m, HDF5.
  Variables used: `CGF_NDSI_Snow_Cover`, `Cloud_Persistence`, `Basic_QA`.
- **Study area:** 199 pixels of 500 m around the ski slopes, 40.005–40.080° N / 21.050–21.110° E (tile h19v04).
- **Period:** 1 Oct 2000 – 28 Feb 2026 (October–June each season). Version 7 is not yet available after early March 2026.

### Definitions

- **Snow pixel:** NDSI snow cover ≥ 10. The classic threshold of 40 strongly underestimates snow under the black pine forest of the area.
- **Snow day:** at least 50% of the valid pixels in the study area are snow.
- **Stale day:** mean cloud persistence > 7 days (the gap-filled value is older than a week).

### Limitations

- The satellite measures **snow cover**, not snow depth, snowfall, or ski resort operating days.
- Forest canopy hides part of the snow on the ground.
- Terra's orbit has drifted in recent years (earlier overpass time), which may slightly affect the latest seasons.
- 25 seasons with high year-to-year variability; trends should be confirmed with an independent source (e.g. ERA5 reanalysis or NOAA IMS).

---

## Repository contents

| File | Purpose |
|---|---|
| `modis_vasilitsa.py` | Downloads MOD10A1F v7 month by month with `earthaccess`, keeps only the study-area pixels, deletes the raw files, writes the outputs. Resumable. |
| `season_summary.py` | Per-season statistics (snow days, first/last snow day, longest spell, Dec–Mar cover) and trend. |
| `check_months.py` | Monthly sanity check of the daily output. |
| `data/modis_vasilitsa_daily.csv` | One row per day: valid pixels, snow pixels, % snow, mean NDSI, cloud persistence, snow day, season. |
| `data/modis_vasilitsa_seasons.parquet` | One row per season. |
| `data/modis_vasilitsa_pixel_list.csv` | Pixel IDs with centre latitude/longitude. |

## How to run

1. Create a free [NASA Earthdata](https://urs.earthdata.nasa.gov/users/new) account.
2. Install the requirements:
   ```
   pip install -r requirements.txt
   ```
3. Save your Earthdata credentials once (stored in `~/.netrc`, never in the code):
   ```
   python -c "import earthaccess; earthaccess.login(strategy='interactive', persist=True)"
   ```
4. Run the pipeline:
   ```
   python modis_vasilitsa.py
   python season_summary.py
   ```
   A full run (2000–2026) takes about 75 minutes and keeps only a few MB on disk. Settings (dates, study area, thresholds) are at the top of `modis_vasilitsa.py`.

## Credits

Satellite data: NASA National Snow and Ice Data Center DAAC, MOD10A1F Version 7. Please cite the dataset as described on its NSIDC page.
Analysis: [VisitVasilitsa](https://visitvasilitsa.gr)
