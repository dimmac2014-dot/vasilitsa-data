import numpy as np
import pandas as pd

d = pd.read_parquet("data/modis_vasilitsa_daily.parquet").sort_values("date")

def longest_run(s):
    best = cur = 0
    for v in s:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best

rows = []
for season, g in d.groupby("season"):
    snow = g[g["snow_day"]]
    core = g[g["date"].dt.month.isin([12, 1, 2, 3])]
    rows.append({
        "season": season,
        "days_with_data": len(g),
        "snow_days": int(g["snow_day"].sum()),
        "first_snow_day": snow["date"].min(),
        "last_snow_day": snow["date"].max(),
        "longest_snow_spell": longest_run(g["snow_day"]),
        "mean_pct_snow_dec_mar": round(core["pct_snow"].mean(), 1),
    })
s = pd.DataFrame(rows)
s.to_parquet("data/modis_vasilitsa_seasons.parquet", index=False)

pd.set_option("display.width", 200)
print(s.to_string(index=False))

# Τάση: μόνο ολόκληρες σεζόν (όχι η τρέχουσα 2025-26)
full = s[s["days_with_data"] >= 250]
x = full["season"].str[:4].astype(int)
slope = np.polyfit(x, full["snow_days"], 1)[0]
print(f"\nΤάση: {slope * 10:+.1f} μέρες χιονιού ανά δεκαετία ({len(full)} σεζόν)")