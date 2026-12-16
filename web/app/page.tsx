"use client";
import { useState } from "react";
type Lap = { lap: number; t: number; c: string; stint: number };
const API = "http://localhost:8001";
const COLOR: Record<string, string> = { SOFT: "#e8494f", MEDIUM: "#f2c94c", HARD: "#eeeeee", INTERMEDIATE: "#43b05c", WET: "#3b82f6" };

export default function Home() {
  const [year, setYear] = useState("2024");
  const [gp, setGp] = useState("Italy");
  const [race, setRace] = useState<{ name: string; drivers: Record<string, Lap[]> } | null>(null);
  const [driver, setDriver] = useState("");
  const [pit, setPit] = useState(15);
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function get(path: string, extra = "") {
    setBusy(true); setError("");
    try {
      const r = await fetch(`${API}${path}?year=${year}&gp=${encodeURIComponent(gp)}${extra}`);
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail);
      return j;
    } catch (e: any) { setError(e.message); return null; }
    finally { setBusy(false); }
  }
  async function loadRace() {
    setRes(null); setRace(null);
    const j = await get("/race");
    if (j) { setRace(j); setDriver(j.drivers.LEC ? "LEC" : Object.keys(j.drivers)[0]); }
  }

  const laps = race?.drivers[driver] ?? [];
  const ts = laps.map(l => l.t).sort((a, b) => a - b);
  const min = ts[0] ?? 0, max = (ts[Math.floor(ts.length * .93)] ?? 1) + .5;
  const last = laps.at(-1)?.lap ?? 1;
  const x = (n: number) => 50 + (n / last) * 730;
  const y = (t: number) => 20 + (1 - (Math.min(t, max) - min) / (max - min)) * 300;

  return (
    <main>
      <header>
        <div><h1>Undercut</h1><p>Move a pit stop and see what it was worth.</p></div>
        <div className="row">
          <select aria-label="Season" value={year} onChange={e => { setYear(e.target.value); setRace(null); setRes(null); }}>
            {[2022, 2023, 2024, 2025].map(v => <option key={v}>{v}</option>)}
          </select>
          <input aria-label="Grand Prix" value={gp} onChange={e => { setGp(e.target.value); setRace(null); setRes(null); }} />
          <button onClick={loadRace} disabled={busy}>{busy ? "Working…" : "Load race"}</button>
        </div>
      </header>
      {error && <p role="alert">{error}</p>}
      {!race && <p>Pick a season and Grand Prix, then load the race. The first load can take a minute.</p>}
      {race && <div className="grid">
        <section>
          <h2>{race.name} lap times</h2>
          <select aria-label="Driver" value={driver} onChange={e => { setDriver(e.target.value); setRes(null); }}>
            {Object.keys(race.drivers).sort().map(d => <option key={d}>{d}</option>)}
          </select>
          <svg viewBox="0 0 800 350" role="img" aria-label="Lap times coloured by tyre compound">
            {[0, .5, 1].map(f => { const t = min + f * (max - min); return <g key={f}><line x1="50" x2="780" y1={y(t)} y2={y(t)} stroke="#3a3431" /><text x="0" y={y(t) + 4}>{t.toFixed(1)}s</text></g>; })}
            {laps.map(l => <circle key={l.lap} cx={x(l.lap)} cy={y(l.t)} r="4" fill={COLOR[l.c] ?? "#888"}><title>{`Lap ${l.lap}: ${l.t}s, ${l.c}`}</title></circle>)}
            {res && [[res.actual, "#a8a098"], [res.pit, "#C8A96E"]].map(([n, c], i) => <line key={i} x1={x(n as number)} x2={x(n as number)} y1="20" y2="320" stroke={c as string} strokeWidth="2" strokeDasharray={i ? "0" : "5 5"} />)}
            <text x="50" y="345">Lap 1</text><text x="735" y="345">Lap {last}</text>
          </svg>
        </section>
        <section>
          <h2>What if they pitted on lap {pit}?</h2>
          <input type="range" aria-label="Pit lap" min="2" max={Math.max(2, last - 3)} value={pit} onChange={e => setPit(+e.target.value)} />
          <button disabled={busy} onClick={async () => setRes(await get("/whatif", `&driver=${driver}&pit=${pit}`))}>Simulate stop</button>
          {res && <>
            <p className="big" style={{ color: res.gain >= 0 ? "#C8A96E" : "#e8494f" }}>{res.gain >= 0 ? "+" : ""}{res.gain.toFixed(1)}s</p>
            <p>{res.gain >= 0 ? "Time gained" : "Time lost"} by pitting on lap {res.pit} instead of lap {res.actual} ({res.from} to {res.to}).</p>
            <p>80% model range: {res.low.toFixed(1)}s to {res.high.toFixed(1)}s</p>
            <p>Lap time error on unseen laps: {res.mae.toFixed(2)}s (simple average: {res.baseline.toFixed(2)}s)</p>
            <p>Ignores traffic, safety cars and tyre cliffs.</p>
          </>}
        </section>
      </div>}
    </main>
  );
}
