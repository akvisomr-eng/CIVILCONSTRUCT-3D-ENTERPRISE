/**
 * Rekayasa AR (#21) — georeferensi bidang lokal ke koordinat global.
 *
 * Dulu layar ini memuat registrasi contoh yang tidak berubah. Sekarang
 * homografi dihitung dari titik kontrol yang Anda ukur di lapangan.
 *
 * Aturan yang ditegakkan server dan dicerminkan di sini: minimal 4 titik
 * kontrol. Dengan 3 titik, bidang tidak dapat diverifikasi silang, dan server
 * menolak — bukan mengembalikan hasil yang tampak sah.
 */
import { useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface Cp { name: string; lx: string; ly: string; gE: string; gN: string }
interface RegResult {
  matrix: number[][];
  count: number;
  residual_rms_m: number;
  residual_max_m: number;
  worst_point: string;
  scale_m_per_unit: number;
  scale_y_m_per_unit: number;
  exact: boolean;
  notes?: string[];
}

const DEMO: Cp[] = [
  { name: "BM1", lx: "0", ly: "0", gE: "700000", gN: "9100000" },
  { name: "BM2", lx: "100", ly: "0", gE: "700100", gN: "9100000" },
  { name: "BM3", lx: "100", ly: "80", gE: "700100", gN: "9100080" },
  { name: "BM4", lx: "0", ly: "80", gE: "700000", gN: "9100080" },
];

const n = (s: string, label: string): number => {
  const v = Number(s.replace(",", "."));
  if (!Number.isFinite(v)) throw new Error(`${label} bukan angka`);
  return v;
};

export default function ArWorkspace({ log }: Props) {
  const [cps, setCps] = useState<Cp[]>(DEMO);
  const [res, setRes] = useState<RegResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const set = (i: number, patch: Partial<Cp>) =>
    setCps((c) => c.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const control_points = cps.map((c) => ({
        name: c.name,
        local: [n(c.lx, `${c.name} lokal X`), n(c.ly, `${c.name} lokal Y`)] as [number, number],
        global: [n(c.gE, `${c.name} global E`), n(c.gN, `${c.name} global N`)] as [number, number],
      }));
      const r = await api.arRegister<RegResult>({ control_points });
      setRes(r);
      log("ok", `Registrasi: ${control_points.length} titik kontrol.`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Registrasi AR gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Rekayasa AR</h3>
        <span className="badge info">georeferensi lapangan</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Titik kontrol di bawah <b>hasil pengukuran Anda</b>: koordinat lokal (x,y) dan
        koordinat global (E,N). Minimal <b>4 titik</b> — dengan 3 titik, bidang tidak
        dapat diverifikasi silang dan server menolak.
      </div>

      <table className="table small" style={{ marginBottom: 12 }}>
        <thead>
          <tr><th>Nama</th><th>Lokal X (m)</th><th>Lokal Y (m)</th><th>Global E (m)</th><th>Global N (m)</th></tr>
        </thead>
        <tbody>
          {cps.map((c, i) => (
            <tr key={i}>
              <td><input value={c.name} aria-label="nama titik" onChange={(e) => set(i, { name: e.target.value })} style={{ width: 70 }} /></td>
              <td><input value={c.lx} aria-label="lokal x" onChange={(e) => set(i, { lx: e.target.value })} style={{ width: 90, fontFamily: "var(--mono)" }} /></td>
              <td><input value={c.ly} aria-label="lokal y" onChange={(e) => set(i, { ly: e.target.value })} style={{ width: 90, fontFamily: "var(--mono)" }} /></td>
              <td><input value={c.gE} aria-label="global e" onChange={(e) => set(i, { gE: e.target.value })} style={{ width: 100, fontFamily: "var(--mono)" }} /></td>
              <td><input value={c.gN} aria-label="global n" onChange={(e) => set(i, { gN: e.target.value })} style={{ width: 110, fontFamily: "var(--mono)" }} /></td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="row wrap" style={{ gap: 10, marginBottom: 12 }}>
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Hitung homografi"}
        </button>
        <button className="btn" onClick={() => setCps((c) => [...c, { name: "", lx: "", ly: "", gE: "", gN: "" }])}>
          Tambah titik kontrol
        </button>
      </div>

      {cps.length > 0 && cps.length < 4 && (
        <div className="note small" style={{ borderColor: "var(--warn)", marginBottom: 12 }}>
          Baru {cps.length} titik kontrol. Server menuntut minimal 4; tombol di bawah
          akan ditolak sampai jumlahnya cukup.
        </div>
      )}

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {res && (
        <>
          <div className="kv-grid" style={{ marginBottom: 12 }}>
            <div className="kv"><div className="k">Titik kontrol</div><div className="v mono">{res.count}</div></div>
            <div className="kv"><div className="k">Residu RMS</div><div className="v mono">{res.residual_rms_m.toFixed(4)} m</div></div>
            <div className="kv"><div className="k">Residu maksimum</div><div className="v mono">{res.residual_max_m.toFixed(4)} m</div></div>
            <div className="kv"><div className="k">Titik terburuk</div><div className="v mono">{res.worst_point || "—"}</div></div>
            <div className="kv"><div className="k">Skala X / Y</div><div className="v mono">{res.scale_m_per_unit.toFixed(5)} / {res.scale_y_m_per_unit.toFixed(5)}</div></div>
          </div>
          {Array.isArray(res.matrix) && (
            <table className="table small" style={{ marginBottom: 10 }}>
              <thead><tr><th colSpan={3}>Matriks homografi (lokal → global)</th></tr></thead>
              <tbody>
                {res.matrix.map((row, i) => (
                  <tr key={i}>{row.map((v, j) => <td key={j} className="mono">{Number(v).toFixed(6)}</td>)}</tr>
                ))}
              </tbody>
            </table>
          )}
          {res.notes && res.notes.length > 0 && (
            <ul className="small muted" style={{ margin: "0 0 8px 18px" }}>
              {res.notes.map((x, i) => <li key={i}>{String(x)}</li>)}
            </ul>
          )}
          <p className="small muted">
            {res.exact
              ? "Residu nol: bidang melewati setiap titik kontrol tepat (jumlah titik = derajat kebebasan homografi)."
              : "Residu bukan nol: ada sisa selisih terhadap titik kontrol — bukan berarti salah, tetapi periksa skalanya."}
            {" "}Skala X dan Y yang berbeda menandakan titik kontrol tidak membentuk bujur
            sangkar sempurna; itu nyata di lapangan dan tidak dirapikan diam-diam.
          </p>
        </>
      )}
    </div>
  );
}
