/**
 * Keselamatan, Kesehatan & Lingkungan (#26).
 *
 * Matriks risiko 5×5 dengan skor = kemungkinan × keparahan. Penanda stop-work
 * muncul bila ada risiko ekstrem. Modul tidak pernah menyatakan "aman" —
 * hanya mengklasifikasikan dan menyebut tindakan yang disyaratkan.
 */
import DemoDatasetWorkspace, { type LogFn } from "./DemoDatasetWorkspace";
import { api, type HazardRegister } from "../lib/api";

interface Props { log: LogFn }

const LEVEL_COLOR: Record<string, string> = {
  rendah: "var(--txt-3)",
  sedang: "var(--accent)",
  tinggi: "var(--warn)",
  ekstrem: "var(--bad)",
};

export default function HseWorkspace({ log }: Props) {
  return (
    <DemoDatasetWorkspace
      title="Keselamatan, Kesehatan & Lingkungan"
      badge="register contoh sintetis"
      log={log}
      loader={api.hseHazards}
      provenance={
        <>
          Daftar bahaya di bawah adalah <b>contoh sintetis</b>. Register sebenarnya harus
          berasal dari observasi lapangan (JSA/HIRA) oleh personel yang berwenang.
        </>
      }
      limitation={
        <>Modul mengklasifikasikan risiko dan menyebut tindakan yang disyaratkan. Ia tidak
        mengukur paparan nyata, tidak menggantikan JSA, dan tidak pernah menyatakan
        pekerjaan aman. Pengendalian mengikuti urutan eliminasi → substitusi → rekayasa →
        administratif → APD.</>
      }
      describe={(d: HazardRegister) =>
        `K3: ${d.count} bahaya, tertinggi "${d.highest.description}" (skor ${d.highest.score}, ${d.highest.level}).` +
        (d.stop_work_required ? " STOP WORK disyaratkan." : " Tidak ada risiko ekstrem.")
      }
    >
      {(d: HazardRegister) => (
        <>
          {d.stop_work_required && (
            <div className="note small" style={{ marginBottom: 12, borderColor: "var(--bad)", color: "var(--bad)" }}>
              <b>STOP WORK</b> — ada risiko ekstrem. Pekerjaan tidak boleh dimulai sebelum pengendalian terpasang.
            </div>
          )}

          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Bahaya</div><div className="v">{d.count}</div></div>
            {Object.entries(d.by_level).map(([lv, n]) => (
              <div className="kv" key={lv}>
                <div className="k">Tingkat {lv}</div>
                <div className="v" style={{ color: LEVEL_COLOR[lv] ?? "var(--txt)" }}>{n}</div>
              </div>
            ))}
            <div className="kv"><div className="k">Stop work</div>
              <div className="v" style={{ color: d.stop_work_required ? "var(--bad)" : "var(--ok)" }}>
                {d.stop_work_required ? "disyaratkan" : "tidak"}
              </div></div>
          </div>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Register bahaya
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>ID</th><th>Bahaya</th><th>L</th><th>S</th><th>Skor</th>
                <th>Tingkat</th><th>Pengendalian</th>
              </tr>
            </thead>
            <tbody>
              {d.hazards.map((h) => (
                <tr key={h.id}>
                  <td className="mono">{h.id}</td>
                  <td>{h.description}</td>
                  <td className="mono">{h.likelihood}</td>
                  <td className="mono">{h.severity}</td>
                  <td className="mono">{h.score}</td>
                  <td style={{ color: LEVEL_COLOR[h.level], fontWeight: 600 }}>{h.level}</td>
                  <td className="small">{h.control}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="small muted" style={{ marginTop: 8 }}>
            Skor = kemungkinan × keparahan (skala 1–5). Tindakan untuk risiko tertinggi:{" "}
            <b>{d.highest.required_action}</b>.
          </div>

          <ul className="small muted" style={{ margin: "10px 0 0 16px" }}>
            {d.notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
        </>
      )}
    </DemoDatasetWorkspace>
  );
}
