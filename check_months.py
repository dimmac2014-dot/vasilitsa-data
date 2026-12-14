import pandas as pd

d = pd.read_parquet("data/modis_vasilitsa_daily.parquet")
d["month"] = d["date"].dt.strftime("%Y-%m")
t = d.groupby("month").agg(
    mean_pct_snow=("pct_snow", "mean"),
    mean_ndsi=("mean_ndsi", "mean"),
    snow_days=("snow_day", "sum"),
    stale_days=("stale", "sum"),
).round(1)
print(t.to_string())