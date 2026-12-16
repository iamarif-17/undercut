import json, time
from functools import lru_cache
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import numpy as np, pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Undercut")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://localhost:3001"], allow_methods=["*"])

def openf1(path: str, **params):
    time.sleep(0.4)  # stay under the free rate limit
    url = f"https://api.openf1.org/v1/{path}?{urlencode(params)}"
    with urlopen(Request(url, headers={"User-Agent": "undercut"}), timeout=30) as r:
        return json.load(r)

@lru_cache(maxsize=8)
def load(year: int, gp: str):
    try:
        q = gp.strip().lower()
        found = [s for s in openf1("sessions", year=year, session_name="Race")
                 if q and q in f"{s['country_name']} {s['location']} {s['circuit_short_name']}".lower()]
        if not found:
            raise ValueError(f"No race matches '{gp}' in {year}")
        s = found[-1]
        key = s["session_key"]
        names = {d["driver_number"]: d["name_acronym"] for d in openf1("drivers", session_key=key)}
        laps = openf1("laps", session_key=key)
        stints = openf1("stints", session_key=key)
        rows = []
        for l in laps:
            n, lap = l["driver_number"], l["lap_number"]
            st = next((x for x in stints if x["driver_number"] == n and x["lap_start"] <= lap <= x["lap_end"]), None)
            if not st or not l["lap_duration"] or not st["compound"] or n not in names:
                continue
            rows.append({"Driver": names[n], "LapNumber": lap, "t": l["lap_duration"],
                         "Stint": st["stint_number"], "Compound": st["compound"],
                         "TyreLife": (st["tyre_age_at_start"] or 0) + lap - st["lap_start"] + 1,
                         "pit": bool(l["is_pit_out_lap"]) or lap == st["lap_end"]})
        df = pd.DataFrame(rows)
    except Exception as e:
        raise HTTPException(502, f"Could not load that race: {e}")
    if df.empty:
        raise HTTPException(404, "No lap data for that race")
    # Racing laps only: no in/out laps, lap 1 or slow outliers (safety cars)
    clean = df[~df.pit & (df.LapNumber > 1) & (df.t < df.t.median() * 1.07)]
    return f"{year} {s['country_name']} ({s['circuit_short_name']})", df, clean

def design(laps, age, comp, drv, comps, drivers):
    # driver pace + fuel burn + compound offset + compound wear
    cols = [(drv == d).astype(float) for d in drivers] + [laps]
    cols += [(comp == c).astype(float) for c in comps[1:]]
    cols += [(comp == c) * age for c in comps]
    return np.column_stack(cols).astype(float)

def arrays(d):
    return d.LapNumber.to_numpy(float), d.TyreLife.to_numpy(float), d.Compound.to_numpy(str), d.Driver.to_numpy(str)

@lru_cache(maxsize=8)
def fit(year: int, gp: str):
    _, _, c = load(year, gp)
    comps, drivers = sorted(c.Compound.unique()), sorted(c.Driver.unique())
    X, y = design(*arrays(c), comps, drivers), c.t.to_numpy()
    # Honest test: train on the first 75% of the race, score the rest
    tr = c.LapNumber.to_numpy() <= c.LapNumber.quantile(.75)
    w = np.linalg.lstsq(X[tr], y[tr], rcond=None)[0]
    mae = np.abs(X[~tr] @ w - y[~tr]).mean()
    means = c[tr].groupby("Driver").t.mean()
    base = np.abs(c[~tr].Driver.map(means).fillna(y[tr].mean()) - y[~tr]).mean()
    rng = np.random.default_rng(7)
    boots = [np.linalg.lstsq(X[i], y[i], rcond=None)[0]
             for i in (rng.integers(0, len(y), len(y)) for _ in range(200))]
    return comps, drivers, np.array(boots), float(mae), float(base)

@app.get("/race")
def race(year: int, gp: str):
    name, df, _ = load(year, gp)
    out = {}
    for d, g in df.groupby("Driver"):
        out[d] = [{"lap": int(r.LapNumber), "t": round(r.t, 3), "c": r.Compound, "stint": int(r.Stint)} for r in g.itertuples()]
    return {"name": name, "drivers": out}

@app.get("/whatif")
def whatif(year: int, gp: str, driver: str, pit: int):
    _, df, _ = load(year, gp)
    d = df[df.Driver == driver].sort_values("LapNumber")
    stints = [g for _, g in d.groupby("Stint")]
    if len(stints) < 2:
        raise HTTPException(400, "This driver made no pit stop to move")
    a, b = stints[0], stints[1]
    actual = int(a.LapNumber.max())
    both = d[d.Stint.isin([a.Stint.iloc[0], b.Stint.iloc[0]])]
    end = int(both.LapNumber.max())
    if not 2 <= pit <= end - 2:
        raise HTTPException(400, f"Choose a pit lap from 2 to {end - 2}")
    comps, drivers, boots, mae, base = fit(year, gp)
    ca, cb = a.Compound.iloc[0], b.Compound.iloc[0]
    if driver not in drivers or ca not in comps or cb not in comps:
        raise HTTPException(400, "Not enough clean laps to model this driver")
    laps = both.LapNumber.to_numpy(float)
    def plan(p):
        first = laps <= p
        age = np.where(first, laps - laps[0] + a.TyreLife.iloc[0], laps - p - 1 + b.TyreLife.iloc[0])
        return design(laps, age, np.where(first, ca, cb), np.full(len(laps), driver), comps, drivers)
    gain = boots @ (plan(actual) - plan(pit)).sum(axis=0)
    lo, mid, hi = np.percentile(gain, [10, 50, 90])
    return {"actual": actual, "pit": pit, "gain": mid, "low": lo, "high": hi,
            "from": ca, "to": cb, "mae": mae, "baseline": base}