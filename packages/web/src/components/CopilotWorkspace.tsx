/**
 * Kopilot AI Teknik (#27).
 *
 * Berbasis ATURAN deterministik, bukan model bahasa. Setiap temuan menyebut
 * dasar ("basis") dan saran. Kopilot tidak pernah menyatakan struktur aman —
 * layar menampilkan penutup itu apa adanya.
 */
import DemoDatasetWorkspace, { type LogFn } from "./DemoDatasetWorkspace";
import { api } from "../lib/api";

interface Props { log: LogFn }

interface Finding {
  code: string;
  severity: "info" | "saran" | "peringatan" | "kritis";
  message: string;
  basis: string;
  suggestion: string;
}

interface CheckBlock {
  findings: Finding[];
  count: number;
  by_severity: Record<string, number>;
  requires_review: boolean;
  closing: string;
  notes: string[];
  context: Record<string, number>;
}

interface CopilotDemo {
  check: CheckBlock;
  review: CheckBlock;
  suggestions: string[];
  rule: string;
}

const SEV_COLOR: Record<string, string> = {
  info: "var(--txt-3)",
  saran: "var(--accent)",
  peringatan: "var(--warn)",
  kritis: "var(--bad)",
};

export default function CopilotWorkspace({ log }: Props) {
  return (
    <DemoDatasetWorkspace
      title="Kopilot AI Teknik"
      badge="aturan deterministik"
      log={log}
      loader={api.copilotDemo<CopilotDemo>}
      provenance={
        <>
          Temuan di bawah dihasilkan <b>aturan deterministik</b> atas model contoh — bukan model
          bahasa, dan bukan penilaian atas proyek Anda kecuali Anda mengirim model Anda sendiri
          lewat <span className="mono">POST /api/copilot/review</span>.
        </>
      }
      limitation={
        <>Kopilot hanya menyarankan. Ia tidak pernah menyatakan struktur aman atau layak pakai,
        tidak menetapkan faktor beban &amp; kombinasi, dan tidak menggantikan insinyur penanggung
        jawab. Setiap keluaran yang menyatakan "aman" ditolak oleh modul.</>
      }
      describe={(d: CopilotDemo) =>
        `Kopilot: ${d.check.count} temuan pemeriksaan model, ${d.suggestions.length} saran; ` +
        `${d.check.requires_review ? "perlu tinjauan" : "tanpa temuan kritis"}.`
      }
    >
      {(d: CopilotDemo) => (
        <>
          <div className="note small" style={{ marginBottom: 14, borderColor: "var(--accent)" }}>
            <b>{d.rule}</b>
          </div>

          {([["Pemeriksaan model", d.check], ["Tinjauan hasil analisis", d.review]] as const).map(([title, blk]) => (
            <div key={title} style={{ marginBottom: 18 }}>
              <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
                {title}
              </div>
              <div style={{ padding: 10, border: "1px solid var(--line)", borderTop: "none" }}>
                <div className="row wrap" style={{ gap: 8, marginBottom: 8 }}>
                  <span className="badge info">{blk.count} temuan</span>
                  {Object.entries(blk.by_severity).map(([sev, n]) => (
                    <span key={sev} className="badge" style={{ color: SEV_COLOR[sev] ?? "var(--txt)" }}>
                      {sev}: {n}
                    </span>
                  ))}
                  {blk.requires_review && <span className="badge warn">perlu tinjauan insinyur</span>}
                </div>

                {blk.findings.length === 0 && (
                  <div className="small muted">Tidak ada temuan pada bagian ini.</div>
                )}

                {blk.findings.map((f) => (
                  <div key={f.code} style={{ marginBottom: 10, paddingLeft: 8, borderLeft: `2px solid ${SEV_COLOR[f.severity] ?? "var(--line)"}` }}>
                    <div className="small">
                      <span className="mono" style={{ color: SEV_COLOR[f.severity] }}>{f.code}</span>{" "}
                      <b>{f.severity}</b> — {f.message}
                    </div>
                    <div className="small muted">Dasar: {f.basis}</div>
                    <div className="small">Saran: {f.suggestion}</div>
                  </div>
                ))}

                <div className="small muted" style={{ marginTop: 8, fontStyle: "italic" }}>
                  {blk.closing}
                </div>

                {blk.notes.length > 0 && (
                  <ul className="small muted" style={{ margin: "8px 0 0 16px" }}>
                    {blk.notes.map((n) => <li key={n}>{n}</li>)}
                  </ul>
                )}
              </div>
            </div>
          ))}

          {d.suggestions.length > 0 && (
            <>
              <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
                Saran
              </div>
              <ul className="small" style={{ margin: "8px 0 0 16px" }}>
                {d.suggestions.map((s) => <li key={s}>{s}</li>)}
              </ul>
            </>
          )}
        </>
      )}
    </DemoDatasetWorkspace>
  );
}
