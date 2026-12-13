/**
 * Integrasi Drone & Point Cloud (#22).
 *
 * Dulu layar ini memuat kualitas point cloud contoh. Sekarang rencana terbang
 * dihitung dari luas area dan spesifikasi kamera yang Anda masukkan.
 *
 * Catatan yang ikut tercetak, bukan disembunyikan: model kamera pinhole tanpa
 * koreksi distorsi lensa, dan belum termasuk waktu transit, baterai, serta angin.
 * Rencana terbang yang mengabaikan tiga hal itu gagal di lapangan.
 */
import { useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface Plan {
  footprint_width_m: number;
  line_spacing_m: number;
  line_count: number;
  flight_length_m: number;
  photo_spacing_m: number;
  photos_per_line: number;
  total_photos: number;
  area_m2: number;
  area_hectare: number;
  notes: string[];
}

export default function DroneWorkspace({ log }: Props) {
  const [w, setW] = useState(200);
  const [l, setL] = useState(300);
  const [alt, setAlt] = useState(80);
  const [hfov, setHfov] = useState(84);
  const [overlap, setOverlap] = useState(70);
  const [sidelap, setSidelap] = useState(60);
  const [plan, setPlan] = useState<Plan | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const r = await api.flightPlan<Plan>({
        area_width_m: w, area_length_m: l, altitude_m: alt,
        camera_hfov_deg: hfov, overlap_percent: overlap, sidelap_percent: sidelap,
      });
      setPlan(r);
      log("ok", `Rencana terbang: ${r.line_count} jalur, ${r.total_photos} foto, ${r.area_hectare} ha.`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Rencana terbang gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Integrasi Drone &amp; Point Cloud</h3>
        <span className="badge info">rencana terbang</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Luas area dan spesifikasi kamera di bawah <b>milik Anda</b>. Modul menghitung
        jarak jalur, jumlah foto, dan panjang terbang — bukan menerbangkan drone.
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 10, marginBottom: 12 }}>
        <label className="field" style={{ margin: 0 }}><span>Lebar area (m)</span>
          <input type="number" value={w} aria-label="lebar area" onChange={(e) => setW(Number(e.target.value))} /></label>
        <label className="field" style={{ margin: 0 }}><span>Panjang area (m)</span>
          <input type="number" value={l} aria-label="panjang area" onChange={(e) => setL(Number(e.target.value))} /></label>
        <label className="field" style={{ margin: 0 }}><span>Tinggi terbang (m)</span>
          <input type="number" value={alt} aria-label="tinggi terbang" onChange={(e) => setAlt(Number(e.target.value))} /></label>
        <label className="field" style={{ margin: 0 }}><span>Sudut pandang kamera (°)</span>
          <input type="number" value={hfov} aria-label="hfov kamera" onChange={(e) => setHfov(Number(e.target.value))} /></label>
        <label className="field" style={{ margin: 0 }}><span>Overlap depan (%)</span>
          <input type="number" value={overlap} aria-label="overlap" onChange={(e) => setOverlap(Number(e.target.value))} /></label>
        <label className="field" style={{ margin: 0 }}><span>Overlap samping (%)</span>
          <input type="number" value={sidelap} aria-label="sidelap" onChange={(e) => setSidelap(Number(e.target.value))} /></label>
      </div>

      <button className="btn primary" onClick={run} disabled={busy} style={{ marginBottom: 12 }}>
        {busy ? "Menghitung…" : "Hitung rencana terbang"}
      </button>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {plan && (
        <>
          <div className="kv-grid" style={{ marginBottom: 12 }}>
            <div className="kv"><div className="k">Luas area</div><div className="v mono">{plan.area_hectare} ha</div></div>
            <div className="kv"><div className="k">Lebar bidik per foto</div><div className="v mono">{plan.footprint_width_m} m</div></div>
            <div className="kv"><div className="k">Jarak antar jalur</div><div className="v mono">{plan.line_spacing_m} m</div></div>
            <div className="kv"><div className="k">Jumlah jalur</div><div className="v mono">{plan.line_count}</div></div>
            <div className="kv"><div className="k">Jarak antar foto</div><div className="v mono">{plan.photo_spacing_m} m</div></div>
            <div className="kv"><div className="k">Foto per jalur</div><div className="v mono">{plan.photos_per_line}</div></div>
            <div className="kv"><div className="k">Total foto</div><div className="v mono"><b>{plan.total_photos}</b></div></div>
            <div className="kv"><div className="k">Panjang terbang</div><div className="v mono">{plan.flight_length_m} m</div></div>
          </div>
          <div className="note small">
            <b>Batas rencana ini:</b>
            <ul style={{ margin: "6px 0 0 18px", padding: 0 }}>
              {plan.notes.map((n, i) => <li key={i}>{n}</li>)}
            </ul>
          </div>
        </>
      )}
    </div>
  );
}
