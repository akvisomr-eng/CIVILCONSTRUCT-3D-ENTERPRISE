/**
 * Rekayasa Geoteknik (#11).
 *
 * Berbeda dari #12 (pondasi: telapak, tiang, grup tiang): layar ini bekerja
 * pada TANAH — tekanan tanah lateral (Rankine) dan stabilitas lereng tak
 * hingga. Keduanya dihitung server; modul tidak mengarang parameter tanah.
 */
import { useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface LateralRes {
  Ka: number;
  Kp: number;
  Pa: number;
  Pa_soil: number;
  Pa_surcharge: number;
  Pa_water: number;
  lever_arm: number;
  unit: string;
  notes: string[];
}

interface SlopeRes {
  factor_of_safety: number;
  friction_term: number;
  cohesion_term: number;
  gamma_used: number;
  notes: string[];
}

export default function GeotechWorkspace({ log }: Props) {
  const [tab, setTab] = useState<"lateral" | "slope">("lateral");

  // tekanan tanah lateral
  const [lat, setLat] = useState({ phi_deg: 30, gamma: 18, H: 4, surcharge: 10 });
  // lereng tak hingga
  const [slope, setSlope] = useState({ c: 10, phi_deg: 28, gamma: 18, beta_deg: 20, depth: 3 });

  const [latRes, setLatRes] = useState<LateralRes | null>(null);
  const [slopeRes, setSlopeRes] = useState<SlopeRes | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const num = (label: string, value: number, key: string, set: (v: number) => void, unit: string) => (
    <div className="field" style={{ margin: 0, width: 128 }} key={key}>
      <label>{label} <span className="muted">({unit})</span></label>
      <input type="number" step="any" value={value} aria-label={label}
        onChange={(e) => { set(Number(e.target.value)); setLatRes(null); setSlopeRes(null); }} />
    </div>
  );

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      if (tab === "lateral") {
        const r = await api.geotechLateral<LateralRes>(lat);
        setLatRes(r);
        log("ok", `Tekanan aktif Pa = ${r.Pa.toFixed(2)} kN/m (Ka=${r.Ka.toFixed(4)}, Kp=${r.Kp.toFixed(3)}).`);
        log("solver", `Komponen: tanah ${r.Pa_soil.toFixed(2)}, surcharge ${r.Pa_surcharge.toFixed(2)}, air ${r.Pa_water.toFixed(2)} kN/m; lengan ${r.lever_arm.toFixed(3)} m.`);
      } else {
        const r = await api.geotechSlope<SlopeRes>(slope);
        setSlopeRes(r);
        log("ok", `Lereng tak hingga: SF = ${r.factor_of_safety.toFixed(3)} (gesekan ${r.friction_term.toFixed(3)} + kohesi ${r.cohesion_term.toFixed(3)}).`);
      }
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Perhitungan geoteknik gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Rekayasa Geoteknik</h3>
        <span className="badge info">Rankine</span>
        <span className="badge warn">SPT/CPT belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Parameter tanah (c, φ, γ) adalah <b>masukan Anda dari penyelidikan tanah</b>.
        Layar ini tidak menebak nilai dari SPT — korelasi empiris berbeda-beda dan
        menyembunyikan asumsinya.
      </div>

      <div className="row wrap" style={{ gap: 8, marginBottom: 12 }}>
        <button className={`btn sm${tab === "lateral" ? " primary" : ""}`}
          onClick={() => { setTab("lateral"); setErr(null); }}>Tekanan tanah lateral</button>
        <button className={`btn sm${tab === "slope" ? " primary" : ""}`}
          onClick={() => { setTab("slope"); setErr(null); }}>Stabilitas lereng</button>
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 12 }}>
        {tab === "lateral" ? (
          <>
            {num("Sudut geser φ", lat.phi_deg, "phi", (v) => setLat({ ...lat, phi_deg: v }), "°")}
            {num("Berat volume γ", lat.gamma, "g", (v) => setLat({ ...lat, gamma: v }), "kN/m³")}
            {num("Tinggi dinding", lat.H, "H", (v) => setLat({ ...lat, H: v }), "m")}
            {num("Surcharge", lat.surcharge, "q", (v) => setLat({ ...lat, surcharge: v }), "kPa")}
          </>
        ) : (
          <>
            {num("Kohesi c", slope.c, "c", (v) => setSlope({ ...slope, c: v }), "kPa")}
            {num("Sudut geser φ", slope.phi_deg, "phi", (v) => setSlope({ ...slope, phi_deg: v }), "°")}
            {num("Berat volume γ", slope.gamma, "g", (v) => setSlope({ ...slope, gamma: v }), "kN/m³")}
            {num("Kemiringan lereng", slope.beta_deg, "s", (v) => setSlope({ ...slope, beta_deg: v }), "°")}
            {num("Kedalaman bidang", slope.depth, "d", (v) => setSlope({ ...slope, depth: v }), "m")}
          </>
        )}
        <div className="grow" />
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Hitung"}
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {tab === "lateral" && latRes && (
        <>
          <div className="kv-grid" style={{ marginBottom: 12 }}>
            <div className="kv"><div className="k">Ka (aktif)</div><div className="v mono">{latRes.Ka.toFixed(4)}</div></div>
            <div className="kv"><div className="k">Kp (pasif)</div><div className="v mono">{latRes.Kp.toFixed(4)}</div></div>
            <div className="kv"><div className="k">Pa total</div><div className="v mono">{latRes.Pa.toFixed(2)} {latRes.unit}</div></div>
            <div className="kv"><div className="k">— dari tanah</div><div className="v mono">{latRes.Pa_soil.toFixed(2)}</div></div>
            <div className="kv"><div className="k">— dari surcharge</div><div className="v mono">{latRes.Pa_surcharge.toFixed(2)}</div></div>
            <div className="kv"><div className="k">— dari air</div><div className="v mono">{latRes.Pa_water.toFixed(2)}</div></div>
            <div className="kv"><div className="k">Lengan momen</div><div className="v mono">{latRes.lever_arm.toFixed(3)} m</div></div>
          </div>
          <ul className="small muted" style={{ margin: "0 0 12px 16px" }}>
            {latRes.notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
        </>
      )}

      {tab === "slope" && slopeRes && (
        <>
          <div className="kv-grid" style={{ marginBottom: 12 }}>
            <div className="kv"><div className="k">Faktor keamanan SF</div>
              <div className="v mono" style={{ color: slopeRes.factor_of_safety >= 1.5 ? "var(--ok)" : "var(--bad)" }}>
                {slopeRes.factor_of_safety.toFixed(3)}
              </div></div>
            <div className="kv"><div className="k">Putusan</div>
              <div className="v small" style={{ color: slopeRes.factor_of_safety >= 1.5 ? "var(--ok)" : "var(--bad)" }}>
                {slopeRes.factor_of_safety >= 1.5 ? "stabil (SF ≥ 1,5)" : "tidak memenuhi SF 1,5"}
              </div></div>
          </div>
          <div className="kv-grid" style={{ marginBottom: 12 }}>
            <div className="kv"><div className="k">Suku gesekan</div><div className="v mono">{slopeRes.friction_term.toFixed(3)}</div></div>
            <div className="kv"><div className="k">Suku kohesi</div><div className="v mono">{slopeRes.cohesion_term.toFixed(3)}</div></div>
            <div className="kv"><div className="k">γ dipakai</div><div className="v mono">{slopeRes.gamma_used} kN/m³</div></div>
          </div>
          <ul className="small muted" style={{ margin: "0 0 12px 16px" }}>
            {slopeRes.notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
        </>
      )}

      <div className="note small">
        <b>Batas modul:</b> tekanan tanah memakai Rankine (dinding vertikal, permukaan datar);
        lereng memakai solusi lereng TAK HINGGA dengan bidang runtuh sejajar lereng. Lereng
        terbatas, geometri berlapis, dan irisan Bishop/Spenser <b>belum ada</b>. Konsolidasi,
        likuifaksi, dan korelasi SPT/CPT juga belum.
      </div>
    </div>
  );
}
