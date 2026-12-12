/**
 * Survey / Terrain workspace.
 *
 * Live earthwork calculator driven by the real terrain engine (averaging method).
 * The user edits the two elevation grids; every statistic and volume is computed
 * server-side by cengine.terrain and labelled with its method and data provenance.
 */
import { useMemo, useState } from "react";
import { api, type Earthwork, type TerrainStats } from "../lib/api";

type Grid = number[][];

const makeGrid = (n: number, fn: (i: number, j: number) => number): Grid =>
  Array.from({ length: n }, (_, i) => Array.from({ length: n }, (_, j) => fn(i, j)));

/** Synthetic corridor: gentle natural slope. Labelled synthetic in the UI. */
const defaultExisting = (): Grid =>
  makeGrid(9, (i, j) => +(2.4 + 0.42 * i + 0.18 * j + Math.sin(i * 0.9) * 0.25).toFixed(3));

/** Design platform: flat pad at +3.50 m with a road ramp rising along i. */
const defaultDesign = (): Grid =>
  makeGrid(9, (i) => +(3.5 + 0.28 * i).toFixed(3));

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

export default function TerrainWorkspace({ log }: Props) {
  const [n, setN] = useState(9);
  const [spacing, setSpacing] = useState(10);
  const [existing, setExisting] = useState<Grid>(defaultExisting);
  const [design, setDesign] = useState<Grid>(defaultDesign);
  const [result, setResult] = useState<{ earthwork: Earthwork; existing_stats: TerrainStats; design_stats: TerrainStats; note: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const gridPayload = (z: Grid) => ({ x0: 0, y0: 0, dx: spacing, dy: spacing, z });

  const compute = async () => {
    setBusy(true);
    try {
      const res = await api.earthwork(gridPayload(existing), gridPayload(design));
      setResult(res);
      log("ok", `Earthwork computed: cut ${res.earthwork.cut.toFixed(1)} m³, fill ${res.earthwork.fill.toFixed(1)} m³ (cell area ${res.earthwork.cell_area} m²).`);
      log("solver", `Method: averaging method over ${n}×${n} aligned grid cells at ${spacing} m spacing.`);
    } catch (e) {
      log("err", `Earthwork computation failed: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const resetGrids = (size: number, sp: number) => {
    setN(size); setSpacing(sp); setExisting(defaultExisting()); setDesign(defaultDesign()); setResult(null);
  };

  const heat = useMemo(() => {
    const flat = existing.flat();
    const lo = Math.min(...flat); const hi = Math.max(...flat);
    return (v: number) => {
      const t = (v - lo) / (hi - lo || 1);
      const r = Math.round(20 + t * 120);
      const g = Math.round(52 + t * 120);
      const b = Math.round(78 + t * 110);
      return `rgb(${r},${g},${b})`;
    };
  }, [existing]);

  const diff = useMemo(
    () => existing.map((row, i) => row.map((z, j) => +(design[i][j] - z).toFixed(3))),
    [existing, design],
  );

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Survei &amp; pekerjaan tanah</h3>
        <span className="badge warn">terain sintetis</span>
        <span className="badge info">mesin terain</span>
      </div>
      <div className="note small" style={{ marginBottom: 12 }}>
        Permukaan grid di bawah adalah <b>data demonstrasi sintetis</b> yang dibangkitkan dengan rumus
        deterministik — bukan hasil survei nyata. Volume dihitung oleh mesin terain sebenarnya (metode
        rata-rata) dari grid yang Anda lihat. Ganti nilai grid dengan elevasi survei/DTM untuk data nyata.
      </div>

      <div className="row wrap" style={{ gap: 14, marginBottom: 12 }}>
        <div className="field" style={{ margin: 0, width: 110 }}>
          <label>Ukuran grid</label>
          <select value={n} onChange={(e) => resetGrids(Number(e.target.value), spacing)}>
            {[5, 7, 9, 11, 13].map((k) => <option key={k} value={k}>{k} × {k}</option>)}
          </select>
        </div>
        <div className="field" style={{ margin: 0, width: 110 }}>
          <label>Jarak (m)</label>
          <select value={spacing} onChange={(e) => resetGrids(n, Number(e.target.value))}>
            {[2, 5, 10, 20, 25].map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </div>
        <div className="field" style={{ margin: 0, width: 110 }}>
          <label>Cakupan</label>
          <div className="mono" style={{ paddingTop: 5 }}>{(n - 1) * spacing} × {(n - 1) * spacing} m</div>
        </div>
        <div className="grow" />
        <button className="btn primary" onClick={compute} disabled={busy}>
          {busy ? "Menghitung…" : "Hitung galian & timbunan"}
        </button>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, marginBottom: 12 }}>
        {[
          { title: "Tanah eksisting (survei sintetis)", data: existing, colour: (z: number) => heat(z), unit: "m" },
          { title: "Permukaan rencana (sintetis)", data: design, colour: () => "#1b3550", unit: "m" },
          { title: "Δ rencana − eksisting", data: diff, colour: (z: number) => (z >= 0 ? "#1e4d3a" : "#5a2424"), unit: "m" },
        ].map((g) => (
          <div key={g.title}>
            <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>{g.title}</div>
            <div style={{ display: "grid", gridTemplateColumns: `repeat(${g.data[0].length}, 1fr)`, border: "1px solid var(--line)", borderTop: "none" }}>
              {g.data.flat().map((v, k) => (
                <div key={k} title={`${v} ${g.unit}`} style={{
                  background: g.colour(v), aspectRatio: "1", borderRight: "1px solid #0a0f14", borderBottom: "1px solid #0a0f14",
                  display: "grid", placeItems: "center", fontSize: 8.5, color: "#c9d6e4", fontFamily: "var(--mono)",
                }}>
                  {v.toFixed(1)}
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      {result && (
        <>
          <div className="kv-grid" style={{ marginBottom: 12 }}>
            <div className="kv"><div className="k">Volume galian</div><div className="v">{result.earthwork.cut.toFixed(2)} m³</div></div>
            <div className="kv"><div className="k">Volume timbunan</div><div className="v">{result.earthwork.fill.toFixed(2)} m³</div></div>
            <div className="kv"><div className="k">Neraca bersih</div><div className="v">{result.earthwork.net.toFixed(2)} m³</div></div>
            <div className="kv"><div className="k">Luas sel</div><div className="v">{result.earthwork.cell_area} m²</div></div>
            <div className="kv"><div className="k">Eksisting min / maks</div><div className="v">{result.existing_stats.min.toFixed(2)} / {result.existing_stats.max.toFixed(2)}</div></div>
            <div className="kv"><div className="k">Eksisting rata-rata</div><div className="v">{result.existing_stats.mean.toFixed(2)} m</div></div>
            <div className="kv"><div className="k">Rencana rata-rata</div><div className="v">{result.design_stats.mean.toFixed(2)} m</div></div>
            <div className="kv"><div className="k">Beda tinggi</div><div className="v">{result.existing_stats.range.toFixed(2)} m</div></div>
          </div>
          <div className="note small">{result.note}</div>
        </>
      )}

      {!result && (
        <div className="note small">
          Tekan <b>Hitung galian &amp; timbunan</b> untuk menjalankan mesin terain pada grid yang ditampilkan.
          Neraca tanah dan impor DTM/point cloud nyata adalah kapabilitas terpisah
          (impor survei: hubungkan kumpulan data resmi).
        </div>
      )}
    </div>
  );
}
