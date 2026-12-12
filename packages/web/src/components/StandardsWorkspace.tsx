/**
 * Code registry workspace. Shows exactly what is implemented, partial or planned
 * so nobody can mistake a planned standard for an active design check.
 */
import type { Standard } from "../lib/api";

const statusOrder: Record<string, number> = { implemented: 0, partial: 1, planned: 2, "visualization-only": 3 };

export default function StandardsWorkspace({ standards }: { standards: Standard[] }) {
  const sorted = [...standards].sort(
    (a, b) => (statusOrder[a.validation_status] ?? 9) - (statusOrder[b.validation_status] ?? 9),
  );

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Register standar teknik</h3>
        <span className="badge info">{standards.length} terdaftar</span>
      </div>
      <div className="note small" style={{ marginBottom: 12 }}>
        Tidak ada standar atau kombinasi beban yang diaktifkan otomatis. Setiap entri mencantumkan edisi,
        domain, modul yang merujuk, dan status validasi secara jujur. Modul <b>planned</b> dan <b>partial</b>
        bukan pemeriksaan desain yang memenuhi kode. Bila edisi belum berlisensi di sini, sediakan
        referensi resmi sebelum melakukan desain produksi.
      </div>

      <table className="tbl" style={{ background: "var(--bg-1)", border: "1px solid var(--line)" }}>
        <thead>
          <tr>
            <th>Standar</th><th>Judul</th><th>Edisi</th><th>Domain</th><th>Klausul</th><th>Status</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((s) => (
            <tr key={s.code}>
              <td style={{ color: "var(--accent)", fontWeight: 600, whiteSpace: "nowrap" }}>{s.code}</td>
              <td style={{ whiteSpace: "normal", minWidth: 240, maxWidth: 320 }}>{s.title}</td>
              <td style={{ whiteSpace: "normal", maxWidth: 190 }}>{s.edition}</td>
              <td style={{ whiteSpace: "normal", maxWidth: 190 }}>{s.domain}</td>
              <td style={{ whiteSpace: "normal", maxWidth: 130 }}>{s.reference_clauses}</td>
              <td>
                <span className={`badge ${s.validation_status === "implemented" ? "ok" : s.validation_status === "partial" ? "warn" : "muted"}`}>
                  {s.validation_status}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <div style={{ marginTop: 14 }}>
        {sorted.map((s) => (
          <div key={`n-${s.code}`} className="prop-row" style={{ borderBottom: "1px solid #101720" }}>
            <span className="k" style={{ flex: "0 0 84px" }}>{s.code}</span>
            <span className="v" style={{ textAlign: "left", color: "var(--txt-2)", whiteSpace: "normal", fontFamily: "inherit" }}>
              {s.notes || "—"}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
