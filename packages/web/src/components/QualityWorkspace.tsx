/**
 * Kendali Mutu & Inspeksi (#25).
 *
 * Aturan produk yang ditampilkan apa adanya: butir "belum" tidak pernah
 * dihitung lulus, dan checklist tidak bisa ditutup selama masih ada butir
 * gagal/terbuka. Keputusan akhir tetap milik pengawas — layar ini hanya
 * merangkum status yang dihitung server.
 */
import DemoDatasetWorkspace, { type LogFn } from "./DemoDatasetWorkspace";
import { api, type QcSummary } from "../lib/api";

interface Props { log: LogFn }

const STATUS_COLOR: Record<string, string> = {
  lulus: "var(--ok)",
  gagal: "var(--bad)",
  belum: "var(--warn)",
};

export default function QualityWorkspace({ log }: Props) {
  return (
    <DemoDatasetWorkspace
      title="Kendali Mutu & Inspeksi"
      badge="checklist contoh sintetis"
      log={log}
      loader={api.qualityInspection}
      provenance={
        <>
          Checklist di bawah adalah <b>contoh sintetis</b> untuk memperagakan mesin
          penilaian, bukan hasil inspeksi lapangan. Ganti dengan butir dan bukti Anda
          sendiri lewat API agar statusnya bermakna.
        </>
      }
      limitation={
        <>Modul merangkum status butir (lulus / gagal / belum) beserta buktinya. Ia tidak
        menilai mutu beton terpasang, tidak membaca hasil uji lab, dan tidak berwenang
        menutup pekerjaan — keputusan ada pada pengawas/ahli.</>
      }
      describe={(d: QcSummary) =>
        `Mutu: ${d.passed}/${d.total} lulus, ${d.failed} gagal, ${d.open} terbuka — ${d.verdict}.`
      }
    >
      {(d: QcSummary) => (
        <>
          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Butir</div><div className="v">{d.total}</div></div>
            <div className="kv"><div className="k">Lulus</div><div className="v" style={{ color: "var(--ok)" }}>{d.passed}</div></div>
            <div className="kv"><div className="k">Gagal</div><div className="v" style={{ color: "var(--bad)" }}>{d.failed}</div></div>
            <div className="kv"><div className="k">Belum</div><div className="v" style={{ color: "var(--warn)" }}>{d.open}</div></div>
            <div className="kv"><div className="k">Progres</div><div className="v">{d.completion_percent.toFixed(1)}%</div></div>
            <div className="kv"><div className="k">Dapat ditutup?</div>
              <div className="v" style={{ color: d.closed ? "var(--ok)" : "var(--bad)" }}>{d.closed ? "ya" : "belum"}</div></div>
          </div>

          <div className="note small" style={{
            marginBottom: 14,
            borderColor: d.failed > 0 || d.open > 0 ? "var(--bad)" : "var(--ok)",
            color: d.failed > 0 || d.open > 0 ? "var(--bad)" : "var(--ok)",
          }}>
            <b>Putusan mesin:</b> {d.verdict}
          </div>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Butir pemeriksaan
          </div>
          <table className="table">
            <thead>
              <tr><th>ID</th><th>Butir</th><th>Status</th><th>Bukti</th><th>Saksi</th></tr>
            </thead>
            <tbody>
              {d.items.map((it) => (
                <tr key={it.id}>
                  <td className="mono">{it.id}</td>
                  <td>{it.description}</td>
                  <td style={{ color: STATUS_COLOR[it.status], fontWeight: 600 }}>{it.status}</td>
                  <td className="mono small">{it.evidence ?? "—"}</td>
                  <td className="small">{it.witness ?? "—"}</td>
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
