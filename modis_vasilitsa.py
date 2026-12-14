"""
MOD10A1F Version 7 (MODIS/Terra, χιόνι χωρίς κενά από σύννεφα, 500 m)
για την περιοχή του χιονοδρομικού κέντρου Βασιλίτσας.

Για κάθε μήνα: βρίσκει τα αρχεία, τα κατεβάζει σε προσωρινό φάκελο,
κρατάει μόνο τα pixel της Βασιλίτσας και σβήνει τα αρχεία.
Αν διακοπεί, το ξανατρέχεις και συνεχίζει από τον μήνα που σταμάτησε.

Έξοδος (στον φάκελο data/):
  modis/months/YYYY-MM.parquet      ενδιάμεσα αρχεία ανά μήνα
  modis_vasilitsa_pixels.parquet    κάθε pixel, κάθε μέρα
  modis_vasilitsa_pixel_list.csv    τα pixel με lat/lon (για χάρτη στο Power BI)
  modis_vasilitsa_daily.parquet     μία γραμμή ανά μέρα (για Power BI)
  modis_vasilitsa_daily.csv         το ίδιο σε CSV

Πακέτα: pip install earthaccess h5py numpy pandas pyarrow
"""

import math
import shutil
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import earthaccess
import h5py
import numpy as np
import pandas as pd

# ------------------------------------------------------------------
# ΡΥΘΜΙΣΕΙΣ
# ------------------------------------------------------------------
# Πλήρεις σεζόν από 2000-01. Η Version 7 φτάνει προς το παρόν ως 7/3/2026.
START = date(2000, 10, 1)
END = date(2026, 2, 28)
WINTER_MONTHS_ONLY = True  # μόνο Οκτώβριος έως Ιούνιος

# Πλαίσιο γύρω από το χιονοδρομικό (μοίρες). Βόρεια του 40,00° = πλακίδιο h19v04.
LAT_MIN, LAT_MAX = 40.005, 40.080
LON_MIN, LON_MAX = 21.050, 21.110
TILE = "h19v04"

SNOW_THRESHOLD = 10   # NDSI >= 40 μετράει ως «χιόνι» σε ένα pixel
SNOW_DAY_PCT = 50     # «μέρα με χιόνι» αν >= 50% των pixel έχουν χιόνι
STALE_DAYS = 7        # τιμή παλαιότερη από 7 μέρες σύννεφα = λιγότερο αξιόπιστη

# ------------------------------------------------------------------
BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
MODIS_DIR = DATA / "modis"
MONTHS_DIR = MODIS_DIR / "months"
PIXEL_LIST = DATA / "modis_vasilitsa_pixel_list.csv"

R = 6371007.181  # ακτίνα της σφαίρας του ημιτονοειδούς πλέγματος MODIS
GRID = "HDFEOS/GRIDS/MOD_Grid_Snow_500m"
FIELDS = f"{GRID}/Data Fields"

_window = None  # (rows slice, cols slice), υπολογίζεται από το πρώτο αρχείο


def iter_months(start, end):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        if not WINTER_MONTHS_ONLY or m in (10, 11, 12, 1, 2, 3, 4, 5, 6):
            first = max(start, date(y, m, 1))
            nxt = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
            last = min(end, nxt - timedelta(days=1))
            yield y, m, first, last
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def pick_granules(results):
    """Μόνο το πλακίδιο h19v04, ένα αρχείο ανά μέρα (το πιο πρόσφατα επεξεργασμένο)."""
    best = {}
    for g in results:
        parts = g["umm"]["GranuleUR"].split(".")
        if len(parts) < 5 or parts[2] != TILE:
            continue
        day, produced = parts[1], parts[4]
        if day not in best or produced > best[day][0]:
            best[day] = (produced, g)
    return [best[d][1] for d in sorted(best)]


def compute_window(f):
    """Βρίσκει ποιες γραμμές/στήλες του πλακιδίου πέφτουν μέσα στο πλαίσιο."""
    xs = f[f"{GRID}/XDim"][:]
    ys = f[f"{GRID}/YDim"][:]
    ymin, ymax = R * math.radians(LAT_MIN), R * math.radians(LAT_MAX)
    corners_x = [R * math.radians(lon) * math.cos(math.radians(lat))
                 for lon in (LON_MIN, LON_MAX) for lat in (LAT_MIN, LAT_MAX)]
    xmin, xmax = min(corners_x), max(corners_x)
    rows = np.where((ys >= ymin) & (ys <= ymax))[0]
    cols = np.where((xs >= xmin) & (xs <= xmax))[0]
    if len(rows) == 0 or len(cols) == 0:
        raise RuntimeError("Το πλαίσιο δεν πέφτει μέσα σε αυτό το πλακίδιο. Έλεγξε TILE/συντεταγμένες.")
    rs = slice(int(rows[0]), int(rows[-1]) + 1)
    cs = slice(int(cols[0]), int(cols[-1]) + 1)

    # Κατάλογος pixel με το κέντρο τους σε lat/lon
    recs = []
    for r in range(rs.start, rs.stop):
        lat = math.degrees(ys[r] / R)
        for c in range(cs.start, cs.stop):
            lon = math.degrees(xs[c] / (R * math.cos(math.radians(lat))))
            if LAT_MIN <= lat <= LAT_MAX and LON_MIN <= lon <= LON_MAX:
                recs.append({"pixel_id": f"r{r}_c{c}", "row": r, "col": c,
                             "lat": round(lat, 5), "lon": round(lon, 5)})
    pd.DataFrame(recs).to_csv(PIXEL_LIST, index=False)
    print(f"Πλαίσιο: {len(recs)} pixel των 500 m (λίστα στο {PIXEL_LIST.name})")
    return rs, cs, {p["pixel_id"] for p in recs}


def read_file(path):
    global _window
    day = datetime.strptime(Path(path).name.split(".")[1][1:], "%Y%j")
    with h5py.File(path, "r") as f:
        if _window is None:
            _window = compute_window(f)
        rs, cs, keep = _window
        ndsi = f[f"{FIELDS}/CGF_NDSI_Snow_Cover"][rs, cs]
        cloud = f[f"{FIELDS}/Cloud_Persistence"][rs, cs]
        qa = f[f"{FIELDS}/Basic_QA"][rs, cs]
    rr, cc = np.meshgrid(np.arange(rs.start, rs.stop), np.arange(cs.start, cs.stop), indexing="ij")
    df = pd.DataFrame({
        "date": day,
        "pixel_id": [f"r{r}_c{c}" for r, c in zip(rr.ravel(), cc.ravel())],
        "ndsi": ndsi.ravel(),
        "cloud_days": cloud.ravel(),
        "basic_qa": qa.ravel(),
    })
    return df[df["pixel_id"].isin(keep)].reset_index(drop=True)


def process_month(y, m, first, last):
    out = MONTHS_DIR / f"{y}-{m:02d}.parquet"
    if out.exists():
        print(f"{y}-{m:02d}: υπάρχει ήδη, παραλείπεται")
        return
    t0 = time.time()
    results = earthaccess.search_data(
        short_name="MOD10A1F", version="7",
        bounding_box=(LON_MIN, LAT_MIN, LON_MAX, LAT_MAX),
        temporal=(first.isoformat(), last.isoformat()),
    )
    granules = pick_granules(results)
    if not granules:
        print(f"{y}-{m:02d}: δεν υπάρχουν ακόμα δεδομένα Version 7")
        return

    tmp = Path(tempfile.mkdtemp(prefix="dl_", dir=MODIS_DIR))
    try:
        paths = earthaccess.download(granules, local_path=str(tmp))
        frames = []
        # Μερικά παλιά αρχεία έρχονται μαζί με ένα .h5.xml (μεταδεδομένα): το αγνοούμε
        for p in sorted(str(x) for x in paths if str(x).endswith(".h5")):
            try:
                frames.append(read_file(p))
            except Exception as e:  # ένα χαλασμένο αρχείο δεν σταματά τον μήνα
                print(f"   προσοχή: δεν διαβάστηκε {Path(p).name}: {e}")
        if frames:
            pd.concat(frames, ignore_index=True).to_parquet(out, index=False)
        expected = (last - first).days + 1
        print(f"{y}-{m:02d}: {len(frames)}/{expected} μέρες σε {time.time() - t0:.0f} δευτ.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def season_label(d):
    y = d.year if d.month >= 7 else d.year - 1
    return f"{y}-{(y + 1) % 100:02d}"


def combine():
    files = sorted(MONTHS_DIR.glob("*.parquet"))
    if not files:
        print("Δεν υπάρχουν δεδομένα για συνδυασμό.")
        return
    px = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    # Κρατάμε μόνο το διάστημα START–END (π.χ. αγνοούμε μισές σεζόν που κατέβηκαν παλιότερα)
    px = px[(px["date"] >= pd.Timestamp(START)) & (px["date"] <= pd.Timestamp(END))].reset_index(drop=True)
    px.to_parquet(DATA / "modis_vasilitsa_pixels.parquet", index=False)

    valid = px["ndsi"] <= 100
    px["ndsi_valid"] = px["ndsi"].where(valid)
    px["is_valid"] = valid
    px["is_snow"] = valid & (px["ndsi"] >= SNOW_THRESHOLD)
    px["cloud_days_valid"] = px["cloud_days"].where(px["cloud_days"] < 255)

    daily = px.groupby("date").agg(
        pixels=("ndsi", "size"),
        valid_pixels=("is_valid", "sum"),
        snow_pixels=("is_snow", "sum"),
        mean_ndsi=("ndsi_valid", "mean"),
        mean_cloud_days=("cloud_days_valid", "mean"),
        max_cloud_days=("cloud_days_valid", "max"),
    ).reset_index()
    daily["pct_snow"] = (100 * daily["snow_pixels"] / daily["valid_pixels"].where(daily["valid_pixels"] > 0)).round(1)
    daily["snow_day"] = daily["pct_snow"] >= SNOW_DAY_PCT
    daily["stale"] = daily["mean_cloud_days"] > STALE_DAYS
    daily["season"] = daily["date"].map(season_label)
    daily["mean_ndsi"] = daily["mean_ndsi"].round(1)
    daily["mean_cloud_days"] = daily["mean_cloud_days"].round(1)

    daily.to_parquet(DATA / "modis_vasilitsa_daily.parquet", index=False)
    daily.to_csv(DATA / "modis_vasilitsa_daily.csv", index=False, encoding="utf-8-sig")

    print(f"\nΣύνολο: {len(daily)} μέρες, {daily['date'].min():%d/%m/%Y} έως {daily['date'].max():%d/%m/%Y}")
    summary = daily.groupby("season").agg(days=("date", "size"), snow_days=("snow_day", "sum"))
    print(summary.to_string())


def main():
    MONTHS_DIR.mkdir(parents=True, exist_ok=True)
    earthaccess.login()
    for y, m, first, last in iter_months(START, END):
        process_month(y, m, first, last)
    combine()


if __name__ == "__main__":
    main()
