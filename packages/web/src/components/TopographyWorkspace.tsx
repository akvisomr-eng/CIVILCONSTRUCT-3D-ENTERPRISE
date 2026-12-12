/**
 * Topografi & Pemodelan Terrain Digital (#03).
 *
 * Berbeda dari #02 (batas & elevasi titik ukur) dan #04 (neraca tanah):
 * layar ini bekerja pada PERMUKAAN grid — kontur per level, peta kemiringan,
 * dan statistik DTM. Kontur dihitung mesin terain (marching squares),
 * kemiringan dari gradien terpusat.
 */
import { useMemo, useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

type Grid = number[][];

interface ContourRes {
  level: number;
  segments: [number, number, number, number][];
  count: number;
}

interface DtmRes {
  levels: ContourRes[];
  stats: { min: number; max: number; mean: number; range: number };
  slope: { max_deg: number; mean_deg: number; grid: number[][] };
  nx: number;
  ny: number;
  dx: number;
  dy: number;
}

const makeGrid = (n: number, fn: (i: number, j: number) => number): Grid =>
  Array.from({ length: n }, (_, i) => Array.from({ length: n }, (_, j) => +fn(i, j).toFixed(3)));

/** Bukit sintetis: jelas non-datar supaya kontur & kemiringan bermakna. */
const demoTerrain = (): Grid =>
  makeGrid(11, (i, j) => 40 + 6 * Math.sin(i / 2.6) * Math.cos(j / 3.1) + 0.35 * i);

export default function TopographyWorkspace({ log }: Props) {
  const [n, setN] = useState(11);
  const [spacing, setSpacing] = useState(10);
  const [levelCount, setLevelCount] = useState(6);
  const [grid, setGrid] = useState<Grid>(demoTerrain);
  const [res, setRes] = useState<DtmRes | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const payload = (z: Grid) => ({ x0: 0, y0: 0, dx: spacing, dy: spacing, z });

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const r = await api.dtm<DtmRes>({ ...payload(grid), levels: levelCount });
      setRes(r);
      const totalSegs = r.levels.reduce((s, l) => s + l.count, 0);
      log("ok", `DTM ${r.nx}×${r.ny}: ${r.levels.length} kontur, ${totalSegs} segmen; kemiringan rata-rata ${r.slope.mean_deg.toFixed(2)}°.`);
      log("solver", `Elevasi ${r.stats.min.toFixed(2)}–${r.stats.max.toFixed(2)} m; kemiringan maks ${r.slope.max_deg.toFixed(2)}°.`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Perhitungan DTM gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const regenerate = (size: number, sp: number) => {
    setN(size); setSpacing(sp); setGrid(demoTerrain()); setRes(null);
  };

  /** Peta warna kontur: satu warna per pita elevasi. */
  const bandColor = useMemo(() => {
    if (!res || res.levels.length === 0) return () => "#1b3550";
    const levels = res.levels.map((l) => l.level);
    const lo = Math.min(...levels), hi = Math.max(...levels);
    return (z: number) => {
      const t = (z - lo) / (hi - lo || 1);
      const r = Math.round(30 + t * 190);
      const g = Math.round(90 + (1 - t) * 80);
      const b = Math.round(150 - t * 120);
      return `rgb(${r},${g},${b})`;
    };
  }, [res]);

  const slopeColor = (deg: number) => {
    const t = Math.min(1, deg / 45);
    const r = Math.round(40 + t * 200);
    const g = Math.round(160 - t * 120);
    const b = Math.round(90 - t * 60);
    return `rgb(${r},${g},${b})`;
  };

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Topografi &amp; Pemodelan Terrain Digital</h3>
        <span className="badge info">DTM grid</span>
        <span className="badge warn">TIN/LAS belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Permukaan di bawah adalah <b>demo sintetis</b> (bukit deterministik). Kontur dihitung
        marching squares dan kemiringan dari gradien terpusat — keduanya di server, dari grid ini.
      </div>

      <div className="row wrap" style={{ gap: 14, marginBottom: 12 }}>
        <div className="field" style={{ margin: 0, width: 110 }}>
          <label>Ukuran grid</label>
          <select value={n} onChange={(e) => regenerate(Number(e.target.value), spacing)}>
            {[7, 9, 11, 13, 15].map((k) => <option key={k} value={k}>{k} × {k}</option>)}
          </select>
        </div>
        <div className="field" style={{ margin: 0, width: 110 }}>
          <label>Jarak (m)</label>
          <select value={spacing} onChange={(e) => regenerate(n, Number(e.target.value))}>
            {[2, 5, 10, 20].map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </div>
        <div className="field" style={{ margin: 0, width: 110 }}>
          <label>Jumlah kontur</label>
          <input type="number" min={2} max={15} value={levelCount}
            onChange={(e) => { setLevelCount(Number(e.target.value)); setRes(null); }} />
        </div>
        <div className="grow" />
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Bentuk kontur & kemiringan"}
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {/* permukaan elevasi */}
      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Permukaan elevasi (m)
      </div>
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${grid[0].length}, 1fr)`, border: "1px solid var(--line)", borderTop: "none", marginBottom: 14 }}>
        {grid.flat().map((v, k) => (
          <div key={k} title={`${v} m`} style={{
            background: res ? bandColor(v) : "#1b3550",
            aspectRatio: "1", borderRight: "1px solid #0a0f14", borderBottom: "1px solid #0a0f14",
            display: "grid", placeItems: "center", fontSize: 8, color: "#c9d6e4",
            fontFamily: "var(--mono)",
          }}>{v.toFixed(0)}</div>
        ))}
      </div>

      {res && (
        <>
          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Elevasi min / maks</div><div className="v mono">{res.stats.min.toFixed(2)} / {res.stats.max.toFixed(2)} m</div></div>
            <div className="kv"><div className="k">Beda tinggi</div><div className="v mono">{res.stats.range.toFixed(2)} m</div></div>
            <div className="kv"><div className="k">Kemiringan rata-rata</div><div className="v mono">{res.slope.mean_deg.toFixed(2)}°</div></div>
            <div className="kv"><div className="k">Kemiringan maks</div><div className="v mono">{res.slope.max_deg.toFixed(2)}°</div></div>
          </div>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Kontur per level ({res.levels.length} level)
          </div>
          <table className="table" style={{ marginBottom: 14 }}>
            <thead><tr><th>Level (m)</th><th>Segmen</th><th>Panjang total (m)</th></tr></thead>
            <tbody>
              {res.levels.map((l) => {
                const len = l.segments.reduce((s, [x1, y1, x2, y2]) => s + Math.hypot(x2 - x1, y2 - y1), 0);
                return (
                  <tr key={l.level}>
                    <td className="mono">{l.level.toFixed(2)}</td>
                    <td className="mono">{l.count}</td>
                    <td className="mono">{len.toFixed(1)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Peta kemiringan (derajat)
          </div>
          <div style={{ display: "grid", gridTemplateColumns: `repeat(${res.slope.grid[0]?.length ?? 1}, 1fr)`, border: "1px solid var(--line)", borderTop: "none", marginBottom: 14 }}>
            {res.slope.grid.flat().map((v, k) => (
              <div key={k} title={`${v.toFixed(2)}°`} style={{
                background: slopeColor(v), aspectRatio: "1",
                borderRight: "1px solid #0a0f14", borderBottom: "1px solid #0a0f14",
                display: "grid", placeItems: "center", fontSize: 7.5, color: "#0a0f14",
                fontFamily: "var(--mono)", fontWeight: 600,
              }}>{v.toFixed(0)}</div>
            ))}
          </div>
        </>
      )}

      <div className="note small">
        <b>Batas modul:</b> kontur dihitung dari grid teratur. DSM/TIN tak teratur, impor
        point cloud (LAS/LAZ), profil memanjang, dan analisis pandangan <b>belum ada</b>.
        Kemiringan memakai gradien terpusat sehingga tepi grid kurang akurat daripada bagian tengah.
      </div>
    </div>
  );
}
