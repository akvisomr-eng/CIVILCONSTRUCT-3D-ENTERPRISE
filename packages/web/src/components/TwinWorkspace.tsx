/**
 * Digital Twin (#20).
 *
 * Membandingkan as-built terhadap desain. Dulu layar ini memakai deviasi
 * contoh; sekarang titik ukur berasal dari pengguna. Tidak ada sensor
 * terhubung — modul tidak berpura-pura memilikinya, dan layar menyatakan itu
 * sebelum menampilkan angka apa pun.
 */
import { useState } from "react";
import { api, type TwinAsBuilt } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface Pt { element_id: string; design: string; as_built: string; point_label: string }

const DEMO: Pt[] = [
  { element_id: "K1", design: "0,0,0", as_built: "3,2,1", point_label: "kepala kolom" },
  { element_id: "K2", design: "6000,0,0", as_built: "6004,-3,2", point_label: "kepala kolom" },
  { element_id: "B1", design: "0,0,3000", as_built: "2,1,2985", point_label: "tengah balok" },
];

const SEVERITY: Record<string, string> = {
  sesuai: "var(--ok)", perhatian: "var(--warn)", menyimpang: "var(--bad)",
};

const vec = (s: string): [number, number, number] => {
  const p = s.split(/[,;\s]+/).map(Number);
  if (p.length !== 3 || p.some((v) => !Number.isFinite(v))) {
    throw new Error(`"${s}" bukan tiga angka x,y,z (mm)`);
  }
  return [p[0], p[1], p[2]];
};

export default function TwinWorkspace({ log }: Props) {
  const [rows, setRows] = useState<Pt[]>(DEMO);
  const [tol, setTol] = useState(10);
  const [res, setRes] = useState<TwinAsBuilt | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const setRow = (i: number, patch: Partial<Pt>) =>
    setRows((r) => r.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const points = rows.map((r) => ({
        element_id: r.element_id,
        design: vec(r.design),
        as_built: vec(r.as_built),
        point_label: r.point_label,
      }));
      const r = await api.twinAsBuilt<TwinAsBuilt>({ points, tolerance: tol });
      setRes(r);
      log("ok", `Twin: ${points.length} titik, toleransi ${tol} mm.`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Perbandingan as-built gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Digital Twin</h3>
        <span className="badge info">tanpa sensor terhubung</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Titik di bawah <b>data survei Anda</b> (mm). Deviasi dihitung mesin dari selisih
        as-built terhadap desain. Modul ini <b>tidak</b> terhubung ke sensor lapangan —
        pembacaan monitoring dimasukkan manual bila ada.
      </div>

      <table className="table small" style={{ marginBottom: 12 }}>
        <thead>
          <tr><th>Elemen</th><th>Titik</th><th>Desain x,y,z (mm)</th><th>As-built x,y,z (mm)</th></tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td><input value={r.element_id} aria-label="elemen" onChange={(e) => setRow(i, { element_id: e.target.value })} style={{ width: 70 }} /></td>
              <td><input value={r.point_label} aria-label="label titik" onChange={(e) => setRow(i, { point_label: e.target.value })} style={{ width: 120 }} /></td>
              <td><input value={r.design} aria-label="desain" onChange={(e) => setRow(i, { design: e.target.value })} style={{ width: 130, fontFamily: "var(--mono)" }} /></td>
              <td><input value={r.as_built} aria-label="as built" onChange={(e) => setRow(i, { as_built: e.target.value })} style={{ width: 130, fontFamily: "var(--mono)" }} /></td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="row wrap" style={{ marginBottom: 12, gap: 10, alignItems: "center" }}>
        <label className="small muted">Toleransi (mm)&nbsp;
          <input type="number" value={tol} aria-label="toleransi" onChange={(e) => setTol(Number(e.target.value))} style={{ width: 72 }} />
        </label>
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Membandingkan…" : "Bandingkan as-built"}
        </button>
        <button className="btn" onClick={() => setRows((r) => [...r, { element_id: "", design: "0,0,0", as_built: "0,0,0", point_label: "" }])}>
          Tambah titik
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {res && (
        <>
          <div className="kv-grid" style={{ marginBottom: 12 }}>
            <div className="kv"><div className="k">Titik diperiksa</div><div className="v mono">{res.count}</div></div>
            <div className="kv"><div className="k">Toleransi</div><div className="v mono">{tol} mm</div></div>
            {res.by_severity && Object.entries(res.by_severity).map(([k, v]) => (
              <div className="kv" key={k}>
                <div className="k">{k}</div>
                <div className="v mono" style={{ color: SEVERITY[k] ?? "inherit" }}>{String(v)}</div>
              </div>
            ))}
          </div>

          <table className="table small">
            <thead><tr><th>Elemen</th><th>Titik</th><th>Deviasi planar</th><th>Deviasi total</th><th>Status</th></tr></thead>
            <tbody>
              {(res.points ?? []).map((p, i) => (
                <tr key={i}>
                  <td className="mono">{p.element_id}</td>
                  <td>{p.point}</td>
                  <td className="mono">{p.deviation_mm.planar.toFixed(2)} mm</td>
                  <td className="mono">{p.deviation_mm.total.toFixed(2)} mm</td>
                  <td style={{ color: SEVERITY[p.severity] ?? "inherit" }}>{p.severity}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="small muted" style={{ marginTop: 8 }}>
            Status dinilai mesin terhadap toleransi yang Anda isi — bukan ambang yang dikarang layar.
          </p>
        </>
      )}
    </div>
  );
}
