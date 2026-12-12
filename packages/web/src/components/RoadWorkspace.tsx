/**
 * Rekayasa Jalan & Raya (#16).
 *
 * Satu-satunya kapabilitas nyata saat ini adalah pekerjaan tanah KORIDOR:
 * profil memanjang jalan dibandingkan dengan tanah asli, lalu galian/timbunan
 * dihitung per stasiun. Alinyemen horizontal, superelevasi, dan perkerasan
 * BELUM ada — dan layar menyatakan itu, bukan menampilkan tombol palsu.
 */
import { useMemo, useState } from "react";
import { api, type Earthwork } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface CorridorRes {
  earthwork: Earthwork;
  existing_stats: { min: number; max: number; mean: number; range: number };
  design_stats: { min: number; max: number; mean: number; range: number };
  note: string;
}

/** Profil memanjang dibentuk sebagai grid 1 baris × n stasiun. */
const makeProfile = (n: number, fn: (i: number) => number): number[][] => [
  Array.from({ length: n }, (_, i) => +fn(i).toFixed(3)),
];

export default function RoadWorkspace({ log }: Props) {
  const [stations, setStations] = useState(9);
  const [stationLen, setStationLen] = useState(25); // m antar stasiun
  const [gradePct, setGradePct] = useState(2.5); // kelandaian rencana
  const [startElev, setStartElev] = useState(42.0);
  const [res, setRes] = useState<CorridorRes | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  /** Tanah asli: bergelombang di sepanjang koridor. */
  const existing = useMemo(
    () => makeProfile(stations, (i) => 42.0 + 1.8 * Math.sin(i / 2.2) - 0.25 * i),
    [stations],
  );

  /** Rencana: kelandaian tetap dari elevasi awal. */
  const design = useMemo(() => {
    const rise = (gradePct / 100) * stationLen;
    return makeProfile(stations, (i) => startElev + i * rise);
  }, [stations, stationLen, gradePct, startElev]);

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const payload = (z: number[][]) => ({ x0: 0, y0: 0, dx: stationLen, dy: 1, z });
      const r = await api.earthwork(payload(existing), payload(design)) as unknown as CorridorRes;
      setRes(r);
      const e = r.earthwork;
      log("ok", `Koridor ${stations} stasiun: galian ${e.cut.toFixed(0)} m³, timbunan ${e.fill.toFixed(0)} m³.`);
      log("solver", `Kelandaian rencana ${gradePct}% pada ${stationLen} m/stasiun; metode rata-rata per sel.`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Pekerjaan tanah koridor gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const profile = useMemo(() => {
    const ex = existing[0], de = design[0];
    const lo = Math.min(...ex, ...de) - 0.5;
    const hi = Math.max(...ex, ...de) + 0.5;
    return { ex, de, lo, hi };
  }, [existing, design]);

  const pct = (z: number) => `${100 - ((z - profile.lo) / (profile.hi - profile.lo)) * 100}%`;

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Rekayasa Jalan &amp; Raya</h3>
        <span className="badge info">pekerjaan tanah koridor</span>
        <span className="badge warn">alinyemen &amp; perkerasan belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Yang dapat dihitung hari ini: <b>galian/timbunan sepanjang koridor</b> dari profil
        memanjang rencana vs tanah asli. Ini bukan desain jalan — belum ada alinyemen
        horizontal, superelevasi, atau lapis perkerasan.
      </div>

      <div className="row wrap" style={{ gap: 12, marginBottom: 12 }}>
        <div className="field" style={{ margin: 0, width: 120 }}>
          <label>Jumlah stasiun</label>
          <select value={stations} onChange={(e) => { setStations(Number(e.target.value)); setRes(null); }}>
            {[5, 7, 9, 11, 15].map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </div>
        <div className="field" style={{ margin: 0, width: 130 }}>
          <label>Jarak stasiun <span className="muted">(m)</span></label>
          <input type="number" step="any" value={stationLen} aria-label="Jarak stasiun"
            onChange={(e) => { setStationLen(Number(e.target.value)); setRes(null); }} />
        </div>
        <div className="field" style={{ margin: 0, width: 130 }}>
          <label>Kelandaian <span className="muted">(%)</span></label>
          <input type="number" step="any" value={gradePct} aria-label="Kelandaian"
            onChange={(e) => { setGradePct(Number(e.target.value)); setRes(null); }} />
        </div>
        <div className="field" style={{ margin: 0, width: 140 }}>
          <label>Elevasi awal <span className="muted">(m)</span></label>
          <input type="number" step="any" value={startElev} aria-label="Elevasi awal"
            onChange={(e) => { setStartElev(Number(e.target.value)); setRes(null); }} />
        </div>
        <div className="grow" />
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Hitung pekerjaan tanah"}
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {/* profil memanjang: sumbu vertikal = elevasi */}
      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Profil memanjang — tanah asli vs rencana
      </div>
      <div style={{
        position: "relative", height: 190, border: "1px solid var(--line)", borderTop: "none",
        background: "linear-gradient(#0d1620, #101c28)", marginBottom: 6,
      }}>
        {profile.ex.map((z, i) => {
          const x = `${(i / Math.max(1, profile.ex.length - 1)) * 100}%`;
          const z2 = profile.ex[i + 1];
          if (z2 === undefined) return null;
          const len = Math.hypot(
            ((1 / Math.max(1, profile.ex.length - 1)) * 100) * 3.4,
            ((z2 - z) / (profile.hi - profile.lo)) * 180,
          );
          const ang = Math.atan2(-(z2 - z) / (profile.hi - profile.lo) * 180, (100 / Math.max(1, profile.ex.length - 1)) * 3.4) * 180 / Math.PI;
          return <div key={`ex${i}`} style={{
            position: "absolute", left: x, top: pct(z), width: len, height: 2,
            background: "#c98b5a", transform: `rotate(${ang}deg)`, transformOrigin: "0 0",
          }} />;
        })}
        {profile.de.map((z, i) => {
          const z2 = profile.de[i + 1];
          if (z2 === undefined) return null;
          const len = Math.hypot(
            ((1 / Math.max(1, profile.de.length - 1)) * 100) * 3.4,
            ((z2 - z) / (profile.hi - profile.lo)) * 180,
          );
          const ang = Math.atan2(-(z2 - z) / (profile.hi - profile.lo) * 180, (100 / Math.max(1, profile.de.length - 1)) * 3.4) * 180 / Math.PI;
          return <div key={`de${i}`} style={{
            position: "absolute", left: `${(i / Math.max(1, profile.de.length - 1)) * 100}%`,
            top: pct(z), width: len, height: 2.5, background: "var(--accent)",
            transform: `rotate(${ang}deg)`, transformOrigin: "0 0",
          }} />;
        })}
        <div style={{ position: "absolute", right: 8, top: 6, fontSize: 10 }} className="muted mono">
          <span style={{ color: "#c98b5a" }}>— tanah asli</span>{" "}
          <span style={{ color: "var(--accent)" }}>— rencana</span>
        </div>
      </div>
      <div className="small muted mono" style={{ marginBottom: 12 }}>
        Elevasi {profile.lo.toFixed(2)}–{profile.hi.toFixed(2)} m · panjang koridor {(stations - 1) * stationLen} m
      </div>

      {res && (
        <div className="kv-grid" style={{ marginBottom: 12 }}>
          <div className="kv"><div className="k">Volume galian</div><div className="v mono">{res.earthwork.cut.toFixed(1)} m³</div></div>
          <div className="kv"><div className="k">Volume timbunan</div><div className="v mono">{res.earthwork.fill.toFixed(1)} m³</div></div>
          <div className="kv"><div className="k">Neraca bersih</div><div className="v mono">{res.earthwork.net.toFixed(1)} m³</div></div>
          <div className="kv"><div className="k">Beda tinggi rencana</div><div className="v mono">{res.design_stats.range.toFixed(2)} m</div></div>
        </div>
      )}

      <div className="note small">
        <b>Batas modul:</b> alinyemen horizontal/vertikal, superelevasi, penampang melintang,
        lapis perkerasan, drainase jalan, dan kuantitas jalan <b>belum ada</b>. Volume di atas
        adalah pekerjaan tanah koridor selebar satu sel grid — bukan volume jalan lengkap.
      </div>
    </div>
  );
}
