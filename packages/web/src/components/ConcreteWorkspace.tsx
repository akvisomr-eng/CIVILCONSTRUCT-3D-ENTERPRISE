/**
 * Rekayasa Beton Bertulang (#10) — SNI 2847:2019.
 *
 * Desain balok tulangan tunggal (22.2), tulangan minimum, dan geser (22.5).
 * Luas tulangan dihitung server dari jumlah & diameter batang — bukan diketik.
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
  summary: { ok: boolean; governing: Check; max_ratio: number; count: number };
  [key: string]: unknown;
}

const fmt = (v: number, d = 2) =>
  Number.isFinite(v) ? v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d }) : "—";

export default function ConcreteWorkspace({ log }: Props) {
  const [fc, setFc] = useState(25);
  const [fy, setFy] = useState(420);
  const [b, setB] = useState(300);
  const [h, setH] = useState(500);
  const [cover, setCover] = useState(40);
  const [barDia, setBarDia] = useState(19);
  const [nBars, setNBars] = useState(4);
  const [M, setM] = useState(120);

  const [res, setRes] = useState<DesignResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const As = nBars * Math.PI * (barDia / 2) ** 2;   // informasi, dihitung server juga

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const r = await api.designConcrete({
        fc, fy, b, h, cover, bar_diameter: barDia, n_bars: nBars, M: M * 1e6,
      });
      setRes(r as DesignResult);
      const g = (r as DesignResult).summary.governing;
      log("ok", `Beton: penentu ${g.clause} — rasio ${fmt(g.ratio, 3)}.`);
      log("solver", g.detail);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Desain beton gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const num = (label: string, v: number, set: (x: number) => void, unit: string) => (
    <div className="field" style={{ margin: 0, width: 124 }}>
      <label>{label} <span className="muted">({unit})</span></label>
      <input type="number" step="any" value={v} aria-label={label}
        onChange={(e) => { set(Number(e.target.value)); setRes(null); }} />
    </div>
  );

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Rekayasa Beton Bertulang</h3>
        <span className="badge info">SNI 2847:2019 · 22.2 / 22.5</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Balok persegi bertulangan tunggal. Luas baja <b>As</b> dihitung dari jumlah × diameter
        batang; tinggi efektif dari selimut + sengkang. Penulangan otomatis (pilih batang
        terbaik) belum ada — Anda menentukan jumlah &amp; diameter.
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 12 }}>
        {num("fc'", fc, setFc, "MPa")}
        {num("fy", fy, setFy, "MPa")}
        {num("b", b, setB, "mm")}
        {num("h", h, setH, "mm")}
        {num("Selimut", cover, setCover, "mm")}
        {num("Ø tulangan", barDia, setBarDia, "mm")}
        {num("Jumlah", nBars, setNBars, "buah")}
        {num("M", M, setM, "kN·m")}
        <div className="grow" />
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Periksa SNI"}
        </button>
      </div>

      <div className="kv-grid" style={{ marginBottom: 12 }}>
        <div className="kv"><div className="k">As terpasang</div><div className="v mono">{fmt(As, 0)} mm²</div></div>
        <div className="kv"><div className="k">Luas penampang</div><div className="v mono">{fmt(b * h, 0)} mm²</div></div>
        <div className="kv"><div className="k">ρ terpasang</div><div className="v mono">{fmt((As / (b * h)) * 100, 3)} %</div></div>
        <div className="kv"><div className="k">Momen rencana</div><div className="v mono">{fmt(M, 1)} kN·m</div></div>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)" }}>{err}</div>}

      {res && (
        <>
          <div className="note small" style={{ marginBottom: 12, borderColor: res.summary.ok ? "var(--ok)" : "var(--bad)" }}>
            <b>Rasio penentu {fmt(res.summary.max_ratio, 3)}</b> pada {res.summary.governing.clause} —{" "}
            {res.summary.governing.name}.{" "}
            <span className="muted">Memenuhi persamaan SNI untuk masukan ini; bukan pernyataan aman.</span>
          </div>

          <table className="table">
            <thead>
              <tr><th>Pemeriksaan</th><th>Pasal</th><th>Gaya</th><th>Kapasitas</th><th>Rasio</th><th>Rincian</th></tr>
            </thead>
            <tbody>
              {res.checks.map((c) => (
                <tr key={c.name}>
                  <td>{c.name}</td>
                  <td className="mono">{c.clause}</td>
                  <td className="mono">{fmt(c.demand)}</td>
                  <td className="mono">{fmt(c.capacity)}</td>
                  <td className="mono" style={{ color: c.ok ? "var(--ok)" : "var(--bad)" }}>{fmt(c.ratio, 3)}</td>
                  <td className="small muted">{c.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
