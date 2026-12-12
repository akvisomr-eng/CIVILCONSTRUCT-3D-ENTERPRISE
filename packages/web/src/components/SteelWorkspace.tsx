/**
 * Rekayasa Struktur Baja (#9) — SNI 1729:2020 (D2/E3/F2/G2).
 *
 * Properti penampang diambil dari library server (17 profil) beserta DIMENSI
 * nominalnya. Dari dimensi itu tinggi bersih badan `h = d − 2·tf` dan luas
 * badan `Aw = d·tw` ... dihitung di sini memakai rumus, bukan ditebak.
 *
 * Yang TIDAK tersedia di library: modulus plastis `Zx`. Layar meminta `Zx`
 * diisi pengguna dari tabel profil yang berlaku. Modul tidak mengarangnya
 * (menyamakan Zx = Sz akan terlalu konservatif tanpa memberi tahu siapa pun).
 */
import { useEffect, useMemo, useState } from "react";
import { api, type SteelSection } from "../lib/api";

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

export default function SteelWorkspace({ log }: Props) {
  const [sections, setSections] = useState<SteelSection[]>([]);
  const [pick, setPick] = useState("");
  const [Fy, setFy] = useState(250);
  const [Fu, setFu] = useState(400);
  const [Zx, setZx] = useState(0);
  const [Lc, setLc] = useState(6000);
  const [Lb, setLb] = useState(6000);
  const [P, setP] = useState(0);
  const [M, setM] = useState(0);
  const [V, setV] = useState(0);

  const [res, setRes] = useState<DesignResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api.sections()
      .then((list) => {
        setSections(list);
        if (list.length) setPick(list[0].name);
        log("ok", `Baja: ${list.length} profil + dimensi nominal dimuat dari server.`);
      })
      .catch((e) => log("err", `Library profil gagal dimuat: ${(e as Error).message}`));
  }, [log]);

  const section = sections.find((s) => s.name === pick);
  const dims = section?.dims ?? {};

  /** Tinggi bersih badan & luas badan, dari dimensi nominal — bukan tebakan. */
  const derived = useMemo(() => {
    const d = dims.d ?? 0;
    const tf = dims.tf ?? 0;
    const tw = dims.tw ?? 0;
    return {
      h: d - 2 * tf,          // tinggi bersih badan
      tw,
      Aw: Math.max(0, d - 2 * tf) * tw,   // luas badan untuk geser (G2)
    };
  }, [dims]);

  const canRun = !!section && Zx > 0;

  const run = async () => {
    if (!section || Zx <= 0) return;
    setBusy(true); setErr(null);
    try {
      const r = await api.designSteel({
        Fy, Fu,
        Ag: section.A_mm2,
        Sx: section.Sz_mm3,
        Zx,
        Iy: section.Iy_mm4,
        ry: section.ry_mm,
        r: section.rz_mm,
        Lc, Lb,
        Aw: derived.Aw,
        h: derived.h,
        tw: derived.tw,
        P, M: M * 1e6, V: V * 1e3,
      });
      setRes(r as DesignResult);
      const g = (r as DesignResult).summary.governing;
      log("ok", `Baja ${section.name}: penentu ${g.clause} — rasio ${fmt(g.ratio, 3)}.`);
      log("solver", g.detail);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Desain baja gagal: ${(e as Error).message}`);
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
        <h3 style={{ margin: 0, fontSize: 14 }}>Rekayasa Struktur Baja</h3>
        <span className="badge info">SNI 1729:2020 · D2/E3/F2/G2</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        <b>A, Sz, Iy, ry, rz</b> dari library server; <b>h</b> dan <b>Aw</b> dihitung dari
        dimensi nominal (<span className="mono">h = d − 2·tf</span>,{" "}
        <span className="mono">Aw = h · tw</span>). <b>Zx</b> tidak ada di library — isi dari
        tabel profil yang berlaku; modul tidak mengarangnya.
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 12 }}>
        <div className="field" style={{ margin: 0, width: 170 }}>
          <label>Profil</label>
          <select value={pick} onChange={(e) => { setPick(e.target.value); setRes(null); }}>
            {sections.map((s) => <option key={s.name} value={s.name}>{s.name}</option>)}
          </select>
        </div>
        {num("Fy", Fy, setFy, "MPa")}
        {num("Fu", Fu, setFu, "MPa")}
        {num("Zx (isi)", Zx, setZx, "mm³")}
        {num("Lc = K·L", Lc, setLc, "mm")}
        {num("Lb", Lb, setLb, "mm")}
        {num("P", P, setP, "N")}
        {num("M", M, setM, "kN·m")}
        {num("V", V, setV, "kN")}
        <div className="grow" />
        <button className="btn primary" onClick={run} disabled={busy || !canRun}
          title={canRun ? "Jalankan pemeriksaan" : "Isi Zx terlebih dahulu"}>
          {busy ? "Menghitung…" : "Periksa SNI"}
        </button>
      </div>

      {section && (
        <div className="kv-grid" style={{ marginBottom: 12 }}>
          <div className="kv"><div className="k">A</div><div className="v mono">{fmt(section.A_mm2, 0)} mm²</div></div>
          <div className="kv"><div className="k">Sz (elastis)</div><div className="v mono">{fmt(section.Sz_mm3, 0)} mm³</div></div>
          <div className="kv"><div className="k">d · bf · tw · tf</div>
            <div className="v mono">{dims.d ?? "—"} · {dims.bf ?? "—"} · {dims.tw ?? "—"} · {dims.tf ?? "—"}</div></div>
          <div className="kv"><div className="k">h = d − 2tf</div><div className="v mono">{fmt(derived.h, 1)} mm</div></div>
          <div className="kv"><div className="k">Aw = h · tw</div><div className="v mono">{fmt(derived.Aw, 0)} mm²</div></div>
          <div className="kv"><div className="k">rz / ry</div><div className="v mono">{fmt(section.rz_mm, 1)} / {fmt(section.ry_mm, 1)}</div></div>
        </div>
      )}

      {!canRun && section && (
        <div className="note small" style={{ marginBottom: 12, borderColor: "var(--warn)", color: "var(--warn)" }}>
          Isi <b>Zx</b> untuk mengaktifkan pemeriksaan. Tanpa Zx, pasal F2 tidak dapat diperiksa
          dengan benar.
        </div>
      )}

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)" }}>{err}</div>}

      {res && (
        <>
          <div className="note small" style={{ marginBottom: 12, borderColor: res.summary.ok ? "var(--ok)" : "var(--bad)" }}>
            <b>Rasio penentu {fmt(res.summary.max_ratio, 3)}</b> pada {res.summary.governing.clause} —{" "}
            {res.summary.governing.name}.{" "}
            <span className="muted">Rasio ≤ 1 berarti memenuhi persamaan SNI yang diterapkan pada
            masukan ini — bukan pernyataan struktur aman.</span>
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
