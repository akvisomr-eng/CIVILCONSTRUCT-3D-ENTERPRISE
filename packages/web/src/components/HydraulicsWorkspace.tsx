/**
 * Infrastruktur Hidraulik & Air (#17).
 *
 * Kapasitas saluran Manning untuk penampang persegi, trapesium, dan lingkaran.
 * Debit dihitung server; layar hanya mengirim bentuk penampang dan parameter.
 */
import { useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface Check {
  name: string; clause: string; demand: number; capacity: number;
  unit: string; ratio: number; ok: boolean; detail: string;
}

interface DesignResult {
  checks: Check[];
  summary: { ok: boolean; governing: Check; max_ratio: number; min_capacity: number; count: number };
  A?: number; R?: number; v?: number; P?: number; T?: number;
  [key: string]: unknown;
}

const fmt = (v: number, d = 3) =>
  v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });

type Shape = "rect" | "trap" | "circle";

export default function HydraulicsWorkspace({ log }: Props) {
  const [shape, setShape] = useState<Shape>("rect");
  const [n, setN] = useState(0.015);
  const [slope, setSlope] = useState(0.001);
  const [depth, setDepth] = useState(1.0);
  const [b, setB] = useState(2.0);
  const [z, setZ] = useState(1.0);
  const [diameter, setDiameter] = useState(1.0);

  const [res, setRes] = useState<DesignResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const payload: Record<string, number | string> = { shape, n, slope, depth };
      if (shape === "rect") payload.b = b;
      if (shape === "trap") { payload.b = b; payload.z = z; }
      if (shape === "circle") payload.diameter = diameter;
      const r = await api.hydraulicsCapacity(payload);
      setRes(r as DesignResult);
      const g = (r as DesignResult).summary.governing;
      log("ok", `Manning: kapasitas ${fmt(g.capacity)} ${g.unit} pada kedalaman ${fmt(depth, 2)} m.`);
      log("solver", g.detail);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Perhitungan hidraulika gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const num = (label: string, value: number, set: (v: number) => void, unit: string) => (
    <div className="field" style={{ margin: 0, width: 130 }}>
      <label>{label} <span className="muted">({unit})</span></label>
      <input type="number" step="any" value={value}
        onChange={(e) => { set(Number(e.target.value)); setRes(null); }} aria-label={label} />
    </div>
  );

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Infrastruktur Hidraulik &amp; Air</h3>
        <span className="badge info">Manning (SI)</span>
        <span className="badge warn">hidrograf &amp; routing belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Kapasitas aliran seragam (steady uniform flow) dihitung server dengan Manning.
        Koefisien kekasaran <span className="mono">n</span> dan kemiringan harus dari desain
        Anda — layar ini tidak memilihkannya.
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 12 }}>
        <div className="field" style={{ margin: 0, width: 150 }}>
          <label>Bentuk penampang</label>
          <select value={shape} onChange={(e) => { setShape(e.target.value as Shape); setRes(null); }}>
            <option value="rect">Persegi (rect)</option>
            <option value="trap">Trapesium (trap)</option>
            <option value="circle">Lingkaran (circle)</option>
          </select>
        </div>
        {num("Kedalaman air", depth, setDepth, "m")}
        {shape !== "circle" && num("Lebar dasar", b, setB, "m")}
        {shape === "trap" && num("Kemiringan sisi z", z, setZ, "H:V")}
        {shape === "circle" && num("Diameter", diameter, setDiameter, "m")}
        {num("Kekasaran n", n, setN, "—")}
        {num("Kemiringan S", slope, setSlope, "m/m")}
        <div className="grow" />
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Hitung kapasitas"}
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)" }}>{err}</div>}

      {res && (
        <>
          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Debit Q</div>
              <div className="v mono">{fmt(res.summary.governing.capacity)} {res.summary.governing.unit}</div></div>
            {res.A !== undefined && <div className="kv"><div className="k">Luas A</div><div className="v mono">{fmt(res.A)} m²</div></div>}
            {res.R !== undefined && <div className="kv"><div className="k">Jari-jari hidraulis R</div><div className="v mono">{fmt(res.R)} m</div></div>}
            {res.v !== undefined && <div className="kv"><div className="k">Kecepatan v</div><div className="v mono">{fmt(res.v)} m/s</div></div>}
          </div>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Pemeriksaan
          </div>
          <table className="table" style={{ marginBottom: 14 }}>
            <thead>
              <tr><th>Pemeriksaan</th><th>Acuan</th><th>Kapasitas</th><th>Sat.</th><th>Rincian</th></tr>
            </thead>
            <tbody>
              {res.checks.map((c) => (
                <tr key={c.name}>
                  <td>{c.name}</td>
                  <td className="small muted">{c.clause}</td>
                  <td className="mono">{fmt(c.capacity)}</td>
                  <td className="mono">{c.unit}</td>
                  <td className="small">{c.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="note small" style={{ borderColor: "var(--warn)" }}>
            <b>Batas:</b> hanya aliran seragam. Aliran tidak seragam, transisi, hidrograf,
            routing banjir, gorong-gorong, dan drainase jaringan belum tersambung ke layar ini
            (gorong-gorong &amp; kolam retensi tersedia lewat API).
          </div>
        </>
      )}
    </div>
  );
}
