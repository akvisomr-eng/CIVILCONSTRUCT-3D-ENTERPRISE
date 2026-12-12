/**
 * Rekayasa Jalan & Raya (#16).
 *
 * Satu-satunya kapabilitas nyata saat ini adalah pekerjaan tanah KORIDOR:
 * profil memanjang jalan dibandingkan dengan tanah asli, lalu galian/timbunan
 * dihitung per stasiun. Alinyemen horizontal, superelevasi, dan perkerasan
 * BELUM ada — dan layar menyatakan itu, bukan menampilkan tombol palsu.
 */
import { useMemo, useState } from "react";
import { api, type Earthwork, type RoadAlignment } from "../lib/api";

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

  // --- alinyemen ---
  const [points, setPoints] = useState("0,0; 200,0; 200,150");
  const [radius, setRadius] = useState(300);
  const [speed, setSpeed] = useState(60);
  const [align, setAlign] = useState<RoadAlignment | null>(null);
  const [alignBusy, setAlignBusy] = useState(false);
  const [alignErr, setAlignErr] = useState<string | null>(null);

  const runAlignment = async () => {
    setAlignBusy(true); setAlignErr(null);
    try {
      const r = await api.roadAlignment({
        points, radius, speed_kmh: speed, e_max: 0.08,
        g1_pct: gradePct, g2_pct: -1,
      });
      setAlign(r);
      const h = r.horizontal;
      log("ok", `Alinyemen ${h.points.length} titik: panjang ${h.total_length.toFixed(1)} m, ${h.curves.length} tikungan.`);
      log("solver", `R_min ${r.min_radius.radius_min.toFixed(1)} m · e ${(r.superelevation.e_used * 100).toFixed(2)}% · SSD ${r.sight_distance.ssd.toFixed(1)} m (${r.sight_distance.governed_by}).`);
      if (r.vertical) {
        log("info", r.vertical.satisfied_by_grades
          ? `Lengkung vertikal A=${r.vertical.A}%: kelandaian sudah memenuhi jarak pandang (L=0).`
          : `Lengkung vertikal ${r.vertical.type} A=${r.vertical.A}%: L=${r.vertical.length.toFixed(1)} m, K=${r.vertical.K === null ? "—" : r.vertical.K.toFixed(1)} m/%.`);
      }
      const bad = r.checks.filter((c) => !c.ok);
      if (bad.length) log("warn", `Pemeriksaan GAGAL: ${bad.map((c) => c.name).join(", ")}.`);
    } catch (e) {
      setAlignErr((e as Error).message);
      log("err", `Alinyemen gagal: ${(e as Error).message}`);
    } finally { setAlignBusy(false); }
  };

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
        <span className="badge info">alinyemen + pekerjaan tanah</span>
        <span className="badge warn">perkerasan &amp; drainase belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Yang dapat dihitung hari ini: <b>alinyemen horizontal</b> (tikungan, superelevasi,
        jarak pandang henti, lengkung vertikal) dari koordinat titik yang Anda masukkan, dan
        <b> galian/timbunan sepanjang koridor</b> dari profil rencana vs tanah asli.
        Lapis perkerasan, drainase jalan, dan penampang melintang belum ada.
      </div>

      {/* ---- alinyemen ---- */}
      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Alinyemen — tikungan, superelevasi, jarak pandang
      </div>
      <div style={{ border: "1px solid var(--line)", borderTop: "none", padding: 10, marginBottom: 12 }}>
        <div className="row wrap" style={{ gap: 12, marginBottom: 10 }}>
          <div className="field grow" style={{ margin: 0, minWidth: 220 }}>
            <label>Titik alinyemen <span className="muted">(x,y dipisah titik koma)</span></label>
            <input value={points} aria-label="Titik alinyemen" className="mono"
              onChange={(e) => { setPoints(e.target.value); setAlign(null); }} />
          </div>
          <div className="field" style={{ margin: 0, width: 120 }}>
            <label>Radius <span className="muted">(m)</span></label>
            <input type="number" step="any" value={radius} aria-label="Radius tikungan"
              onChange={(e) => { setRadius(Number(e.target.value)); setAlign(null); }} />
          </div>
          <div className="field" style={{ margin: 0, width: 130 }}>
            <label>Kecepatan <span className="muted">(km/j)</span></label>
            <input type="number" step="any" value={speed} aria-label="Kecepatan rencana"
              onChange={(e) => { setSpeed(Number(e.target.value)); setAlign(null); }} />
          </div>
          <button className="btn primary" onClick={runAlignment} disabled={alignBusy}>
            {alignBusy ? "Menghitung…" : "Hitung alinyemen"}
          </button>
        </div>

        {alignErr && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)" }}>{alignErr}</div>}

        {align && (
          <>
            <div className="kv-grid" style={{ marginBottom: 10 }}>
              <div className="kv"><div className="k">Panjang alinyemen</div><div className="v mono">{align.horizontal.total_length.toFixed(1)} m</div></div>
              <div className="kv"><div className="k">Garis lurus (chord)</div><div className="v mono">{align.horizontal.chord.toFixed(1)} m</div></div>
              <div className="kv"><div className="k">Jumlah tikungan</div><div className="v mono">{align.horizontal.curves.length}</div></div>
              <div className="kv"><div className="k">R minimum</div><div className="v mono">{align.min_radius.radius_min.toFixed(1)} m</div></div>
              <div className="kv"><div className="k">Superelevasi dipakai</div><div className="v mono">{(align.superelevation.e_used * 100).toFixed(2)}%</div></div>
              <div className="kv"><div className="k">Jarak pandang henti</div><div className="v mono">{align.sight_distance.ssd.toFixed(1)} m</div></div>
            </div>

            {align.superelevation.limited_by_e_max && (
              <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 6 }}>
                Superelevasi dibutuhkan <b>{(align.superelevation.e_required * 100).toFixed(2)}%</b>,
                melebihi batas {(align.superelevation.e_used * 100).toFixed(0)}%. Radius terlalu kecil
                untuk kecepatan ini — perbesar radius atau turunkan kecepatan rencana.
              </div>
            )}

            <div className="small muted" style={{ marginBottom: 6 }}>
              SSD {align.sight_distance.ssd.toFixed(1)} m ditentukan oleh{" "}
              <b>{align.sight_distance.governed_by}</b> (rumus {align.sight_distance.ssd_computed.toFixed(1)} m,
              tabel {align.sight_distance.ssd_table.toFixed(1)} m) — nilai yang lebih panjang selalu dipakai.
            </div>

            <table className="tbl small" style={{ marginBottom: 10 }}>
              <thead>
                <tr><th>Titik</th><th>Azimut masuk</th><th>Defleksi</th><th>Arah</th></tr>
              </thead>
              <tbody>
                {align.horizontal.curves.map((c, i) => (
                  <tr key={i}>
                    <td className="mono">({c.at[0].toFixed(0)}, {c.at[1].toFixed(0)})</td>
                    <td className="mono">{c.azimuth_in.toFixed(1)}°</td>
                    <td className="mono">{c.deflection_deg.toFixed(2)}°</td>
                    <td>{c.side}</td>
                  </tr>
                ))}
                {align.horizontal.curves.length === 0 && (
                  <tr><td colSpan={4} className="muted">Alinyemen lurus — tidak ada tikungan.</td></tr>
                )}
              </tbody>
            </table>

            {align.vertical && (
              <div className="small" style={{ marginBottom: 8 }}>
                <b>Lengkung vertikal</b> ({align.vertical.type}, A = {align.vertical.A}%):{" "}
                {align.vertical.satisfied_by_grades ? (
                  <span className="muted">
                    kelandaian sudah memenuhi jarak pandang — panjang untuk jarak pandang nol.
                    Panjang untuk kenyamanan ditetapkan perencana.
                  </span>
                ) : (
                  <span className="mono">
                    L = {align.vertical.length.toFixed(1)} m, K ={" "}
                    {align.vertical.K === null ? "— (tidak ada lengkung)" : `${align.vertical.K.toFixed(1)} m/%`}
                  </span>
                )}
              </div>
            )}

            <table className="tbl small">
              <thead><tr><th>Pemeriksaan</th><th>Dasar</th><th>Rasio</th><th>Status</th></tr></thead>
              <tbody>
                {align.checks.map((c, i) => (
                  <tr key={i}>
                    <td>{c.name}</td>
                    <td className="muted small">{c.clause}</td>
                    <td className="mono">{c.ratio.toFixed(2)}</td>
                    <td style={{ color: c.ok ? "var(--ok)" : "var(--bad)" }}>{c.ok ? "lulus" : "GAGAL"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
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
        <b>Batas modul:</b> lapis perkerasan dan tebal struktur jalan, drainase jalan,
        penampang melintang (bahu/median/saluran), keselarasan alinyemen horizontal–vertikal 3D,
        dan kuantitas jalan <b>belum ada</b>. Jarak pandang memakai gesek pengereman AASHTO
        dengan tabel sebagai lantai; tikungan dihitung dari radius tunggal, bukan radius
        per tikungan. Volume di atas adalah pekerjaan tanah koridor selebar satu sel grid —
        bukan volume jalan lengkap.
      </div>
    </div>
  );
}
