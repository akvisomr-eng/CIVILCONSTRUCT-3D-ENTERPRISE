/**
 * Rekayasa AR (#22) — georeferensi lapangan.
 *
 * Menampilkan registrasi bidang dari titik kontrol: matriks lokal→global,
 * residu tiap titik, dan skala terhitung. Tidak ada kamera dan tidak ada
 * render AR: layar tidak berpura-pura memiliki keduanya.
 */
import DemoDatasetWorkspace, { type LogFn } from "./DemoDatasetWorkspace";
import { api } from "../lib/api";

interface Props { log: LogFn }

interface ControlPoint {
  name: string;
  local: [number, number];
  global: [number, number];
  predicted: [number, number];
  residual_m: number;
}

interface Registration {
  matrix: number[][];
  control_points: ControlPoint[];
  count: number;
  residual_rms_m: number;
  residual_max_m: number;
  worst_point: string;
  scale_m_per_unit: number;
  scale_y_m_per_unit: number;
  exact: boolean;
  notes: string[];
}

const fmt = (v: number, d = 4) =>
  Number.isFinite(v) ? v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d }) : "—";

export default function ArWorkspace({ log }: Props) {
  return (
    <DemoDatasetWorkspace
      title="Rekayasa AR — Georeferensi Lapangan"
      badge="titik kontrol contoh sintetis"
      log={log}
      loader={api.arDemoRegistration<Registration>}
      provenance={
        <>
          Titik kontrol di bawah adalah <b>contoh sintetis</b> pada denah 8000×6000 mm.
          Registrasi dihitung server dari pasangan lokal↔global tersebut.
        </>
      }
      limitation={
        <>Tidak ada kamera, pelacakan pose, maupun render AR — dan tidak ada tombol yang
        mengaku bisa. Yang tersedia: registrasi bidang, konversi dua arah, dan daftar
        penandaan (stakeout) lewat API.</>
      }
      describe={(d: Registration) =>
        `AR: ${d.count} titik kontrol, residu RMS ${fmt(d.residual_rms_m, 6)} m` +
        (d.exact ? " (eksak)" : "") + `, skala ${fmt(d.scale_m_per_unit, 4)} m/satuan.`
      }
    >
      {(d: Registration) => (
        <>
          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Titik kontrol</div><div className="v">{d.count}</div></div>
            <div className="kv"><div className="k">Residu RMS</div>
              <div className="v mono" style={{ color: d.residual_rms_m < 0.01 ? "var(--ok)" : "var(--warn)" }}>
                {fmt(d.residual_rms_m, 6)} m
              </div></div>
            <div className="kv"><div className="k">Residu maks</div><div className="v mono">{fmt(d.residual_max_m, 6)} m</div></div>
            <div className="kv"><div className="k">Titik terburuk</div><div className="v mono">{d.worst_point}</div></div>
            <div className="kv"><div className="k">Skala X / Y</div>
              <div className="v mono">{fmt(d.scale_m_per_unit, 4)} / {fmt(d.scale_y_m_per_unit, 4)}</div></div>
            <div className="kv"><div className="k">Eksak?</div>
              <div className="v" style={{ color: d.exact ? "var(--ok)" : "var(--warn)" }}>{d.exact ? "ya" : "tidak"}</div></div>
          </div>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Matriks lokal → global (homografi 3×3)
          </div>
          <table className="table" style={{ marginBottom: 14, width: "auto" }}>
            <tbody>
              {d.matrix.map((row, i) => (
                <tr key={i}>
                  {row.map((v, j) => <td key={j} className="mono">{fmt(v, 6)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Titik kontrol &amp; residu
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>Titik</th><th>Lokal (mm)</th><th>Global ukur (m)</th>
                <th>Prediksi (m)</th><th>Residu (m)</th>
              </tr>
            </thead>
            <tbody>
              {d.control_points.map((p) => (
                <tr key={p.name}>
                  <td className="mono">{p.name}</td>
                  <td className="mono">{p.local[0]}, {p.local[1]}</td>
                  <td className="mono">{fmt(p.global[0], 3)}, {fmt(p.global[1], 3)}</td>
                  <td className="mono">{fmt(p.predicted[0], 3)}, {fmt(p.predicted[1], 3)}</td>
                  <td className="mono" style={{ color: p.residual_m < 0.01 ? "var(--ok)" : "var(--warn)" }}>
                    {fmt(p.residual_m, 6)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <ul className="small muted" style={{ margin: "10px 0 0 16px" }}>
            {d.notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
        </>
      )}
    </DemoDatasetWorkspace>
  );
}
