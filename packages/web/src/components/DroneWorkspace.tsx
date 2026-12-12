/**
 * Integrasi Drone & Point Cloud (#21).
 *
 * Indikator kualitas point cloud yang dihitung server: kerapatan, cakupan,
 * klasifikasi tanah, dan putusan kelayakan. Tidak ada kendali drone maupun
 * penerbangan — layar menyatakan itu.
 */
import DemoDatasetWorkspace, { type LogFn } from "./DemoDatasetWorkspace";
import { api } from "../lib/api";

interface Props { log: LogFn }

interface Quality {
  point_count: number;
  bbox: { min: number[]; max: number[] };
  footprint_area_m2: number;
  density_per_m2: number;
  min_density: number;
  adequate_density: boolean;
  verdict: string;
  classification_counts: Record<string, number>;
  ground_class: number;
  ground_points: number;
  unclassified_points: number;
  notes: string[];
}

const fmt = (v: number, d = 2) =>
  Number.isFinite(v) ? v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d }) : "—";

export default function DroneWorkspace({ log }: Props) {
  return (
    <DemoDatasetWorkspace
      title="Integrasi Drone & Point Cloud"
      badge="point cloud contoh sintetis"
      log={log}
      loader={api.pointcloudDemo<Quality>}
      provenance={
        <>
          Indikator di bawah dihitung dari <b>point cloud contoh sintetis</b> yang dibangkitkan
          deterministik — bukan hasil terbang. Kirim point cloud Anda lewat API untuk angka nyata.
        </>
      }
      limitation={
        <>Tidak ada kendali drone, perencanaan misi otomatis, maupun penerbangan. Modul
        memproses titik yang Anda berikan: kualitas, DTM (IDW), dan rencana terbang dihitung,
        bukan dieksekusi.</>
      }
      describe={(d: Quality) =>
        `Point cloud: ${d.point_count} titik, kerapatan ${fmt(d.density_per_m2, 1)}/m² — ${d.verdict}.`
      }
    >
      {(d: Quality) => (
        <>
          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Jumlah titik</div><div className="v">{d.point_count}</div></div>
            <div className="kv"><div className="k">Luas cakupan</div><div className="v mono">{fmt(d.footprint_area_m2, 1)} m²</div></div>
            <div className="kv"><div className="k">Kerapatan</div><div className="v mono">{fmt(d.density_per_m2, 2)} /m²</div></div>
            <div className="kv"><div className="k">Minimum</div><div className="v mono">{fmt(d.min_density, 2)} /m²</div></div>
            <div className="kv"><div className="k">Kerapatan cukup?</div>
              <div className="v" style={{ color: d.adequate_density ? "var(--ok)" : "var(--bad)" }}>
                {d.adequate_density ? "ya" : "tidak"}
              </div></div>
            <div className="kv"><div className="k">Titik tanah</div><div className="v">{d.ground_points}</div></div>
            <div className="kv"><div className="k">Belum terklasifikasi</div><div className="v">{d.unclassified_points}</div></div>
          </div>

          <div className="note small" style={{ marginBottom: 14, borderColor: d.adequate_density ? "var(--ok)" : "var(--warn)" }}>
            <b>Putusan:</b> {d.verdict}
          </div>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Sebaran klasifikasi
          </div>
          <table className="table" style={{ marginBottom: 14 }}>
            <thead><tr><th>Kelas</th><th>Jumlah titik</th><th>Porsi</th></tr></thead>
            <tbody>
              {Object.entries(d.classification_counts).map(([k, v]) => (
                <tr key={k}>
                  <td className="mono">{k}{Number(k) === d.ground_class ? " (tanah)" : ""}</td>
                  <td className="mono">{v}</td>
                  <td className="mono">{fmt((v / (d.point_count || 1)) * 100, 1)}%</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="small mono muted">
            BBox: X {d.bbox.min[0]}…{d.bbox.max[0]} · Y {d.bbox.min[1]}…{d.bbox.max[1]} ·
            Z {d.bbox.min[2]}…{d.bbox.max[2]}
          </div>

          <ul className="small muted" style={{ margin: "10px 0 0 16px" }}>
            {d.notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
        </>
      )}
    </DemoDatasetWorkspace>
  );
}
