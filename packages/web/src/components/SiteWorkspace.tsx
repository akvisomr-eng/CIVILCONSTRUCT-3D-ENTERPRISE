/**
 * Rekayasa Sipil & Pengembangan Lahan (#04).
 *
 * Fokus layar ini adalah NERACA TANAH dan perataan elevasi tapak — bukan
 * pembentukan DTM (#03) maupun batas lahan (#02). Galian/timbunan dihitung
 * mesin terain (metode rata-rata) dari grid eksisting vs rencana yang dapat
 * Anda ubah lewat elevasi rencana dan kemiringan lereng.
 */
import { useMemo, useState } from "react";
import { api, type Earthwork } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

type Grid = number[][];

interface SiteRes {
  earthwork: Earthwork;
  existing_stats: { min: number; max: number; mean: number; range: number };
  design_stats: { min: number; max: number; mean: number; range: number };
  note: string;
}

const makeGrid = (n: number, fn: (i: number, j: number) => number): Grid =>
  Array.from({ length: n }, (_, i) => Array.from({ length: n }, (_, j) => +fn(i, j).toFixed(3)));

export default function SiteWorkspace({ log }: Props) {
  const [n, setN] = useState(9);
  const [spacing, setSpacing] = useState(10);
  const [padElev, setPadElev] = useState(3.5);
  const [gradeFall, setGradeFall] = useState(1.5); // % kemiringan tapak
  const [res, setRes] = useState<SiteRes | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  /** Tanah asli: miring alami. */
  const existing = useMemo(
    () => makeGrid(n, (i, j) => 2.4 + 0.42 * i + 0.18 * j + Math.sin(i * 0.9) * 0.25),
    [n],
  );

  /** Rencana: pad datar di padElev, lalu jatuh merata sesuai gradeFall. */
  const design = useMemo(() => {
    const drop = (gradeFall / 100) * spacing; // per baris
    return makeGrid(n, (i) => padElev + i * drop);
  }, [n, padElev, gradeFall, spacing]);

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const payload = (z: Grid) => ({ x0: 0, y0: 0, dx: spacing, dy: spacing, z });
      const r = await api.earthwork(payload(existing), payload(design)) as unknown as SiteRes;
      setRes(r);
      const e = r.earthwork;
      log("ok", `Neraca tanah: galian ${e.cut.toFixed(1)} m³, timbunan ${e.fill.toFixed(1)} m³, net ${e.net.toFixed(1)} m³.`);
      log("solver", `Metode rata-rata pada ${n}×${n} grid, jarak ${spacing} m, luas sel ${e.cell_area} m².`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Neraca tanah gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const diff = useMemo(
    () => existing.map((row, i) => row.map((z, j) => +(design[i][j] - z).toFixed(3))),
    [existing, design],
  );

  const totalBalance = res ? res.earthwork.net : null;

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Rekayasa Sipil &amp; Pengembangan Lahan</h3>
        <span className="badge info">neraca tanah</span>
        <span className="badge warn">drainase belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Tapak di bawah <b>dibentuk dari parameter Anda</b>: elevasi pad dan kemiringan rencana.
        Galian/timbunan dihitung server terhadap tanah asli sintetis. Ubah parameternya untuk
        melihat neraca berubah — inilah yang membedakan layar ini dari DTM (#03) dan batas lahan (#02).
      </div>

      <div className="row wrap" style={{ gap: 14, marginBottom: 12 }}>
        <div className="field" style={{ margin: 0, width: 110 }}>
          <label>Ukuran grid</label>
          <select value={n} onChange={(e) => { setN(Number(e.target.value)); setRes(null); }}>
            {[5, 7, 9, 11, 13].map((k) => <option key={k} value={k}>{k} × {k}</option>)}
          </select>
        </div>
        <div className="field" style={{ margin: 0, width: 110 }}>
          <label>Jarak (m)</label>
          <select value={spacing} onChange={(e) => { setSpacing(Number(e.target.value)); setRes(null); }}>
            {[5, 10, 20, 25].map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </div>
        <div className="field" style={{ margin: 0, width: 130 }}>
          <label>Elevasi pad (m)</label>
          <input type="number" step="0.1" value={padElev}
            onChange={(e) => { setPadElev(Number(e.target.value)); setRes(null); }} />
        </div>
        <div className="field" style={{ margin: 0, width: 150 }}>
          <label>Kemiringan tapak (%)</label>
          <input type="number" step="0.1" min={0} value={gradeFall}
            onChange={(e) => { setGradeFall(Number(e.target.value)); setRes(null); }} />
        </div>
        <div className="grow" />
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Hitung neraca tanah"}
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, marginBottom: 12 }}>
        {[
          { title: "Tanah asli (sintetis)", data: existing, colour: (z: number) => `hsl(${200 + z * 8}, 35%, ${28 + z * 4}%)` },
          { title: "Rencana tapak (dari parameter)", data: design, colour: () => "#1b3550" },
          { title: "Δ rencana − asli (m)", data: diff, colour: (z: number) => (z >= 0 ? "#1e4d3a" : "#5a2424") },
        ].map((g) => (
          <div key={g.title}>
            <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>{g.title}</div>
            <div style={{ display: "grid", gridTemplateColumns: `repeat(${g.data[0].length}, 1fr)`, border: "1px solid var(--line)", borderTop: "none" }}>
              {g.data.flat().map((v, k) => (
                <div key={k} title={`${v} m`} style={{
                  background: g.colour(v), aspectRatio: "1",
                  borderRight: "1px solid #0a0f14", borderBottom: "1px solid #0a0f14",
                  display: "grid", placeItems: "center", fontSize: 8, color: "#c9d6e4",
                  fontFamily: "var(--mono)",
                }}>{v.toFixed(1)}</div>
              ))}
            </div>
          </div>
        ))}
      </div>

      {res && (
        <>
          <div className="kv-grid" style={{ marginBottom: 12 }}>
            <div className="kv"><div className="k">Volume galian</div><div className="v mono">{res.earthwork.cut.toFixed(2)} m³</div></div>
            <div className="kv"><div className="k">Volume timbunan</div><div className="v mono">{res.earthwork.fill.toFixed(2)} m³</div></div>
            <div className="kv"><div className="k">Neraca bersih</div>
              <div className="v mono" style={{ color: totalBalance !== null && totalBalance > 0 ? "var(--warn)" : "var(--ok)" }}>
                {res.earthwork.net.toFixed(2)} m³
              </div></div>
            <div className="kv"><div className="k">Asli rata-rata</div><div className="v mono">{res.existing_stats.mean.toFixed(2)} m</div></div>
            <div className="kv"><div className="k">Rencana rata-rata</div><div className="v mono">{res.design_stats.mean.toFixed(2)} m</div></div>
            <div className="kv"><div className="k">Luas sel</div><div className="v mono">{res.earthwork.cell_area} m²</div></div>
          </div>
          <div className="note small" style={{ marginBottom: 12 }}>
            Neraca <b>positif berarti timbunan lebih besar</b> — tanah harus didatangkan.
            Neraca negatif berarti galian berlebih yang harus dibuang atau ditimbun di tempat lain.
          </div>
        </>
      )}

      <div className="note small">
        <b>Batas modul:</b> yang dihitung hanya galian/timbunan bersih pada grid sejajar.
        Jaringan drainase, jalan masuk, pekerjaan tanah bertahap, pemadatan/penurunan, dan
        penentuan lokasi borrow/disposal <b>belum ada</b>. Tanah asli adalah permukaan sintetis,
        bukan hasil survei.
      </div>
    </div>
  );
}
