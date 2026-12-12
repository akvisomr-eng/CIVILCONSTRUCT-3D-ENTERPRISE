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
        <h3 style={{ margin: 0, fontSize: 14 }}>Engineering standards registry</h3>
        <span className="badge info">{standards.length} registered</span>
      </div>
      <div className="note small" style={{ marginBottom: 12 }}>
        No standard or load combination is assumed active. Each entry states its edition, domain, the
        modules that reference it and the honest validation status. <b>planned</b> and <b>partial</b>
        modules are not code-compliant design checks. Where an edition is not licensed here, supply an
        authorised reference before performing production design.
      </div>

      <table className="tbl" style={{ background: "var(--bg-1)", border: "1px solid var(--line)" }}>
        <thead>
          <tr>
            <th>Standard</th><th>Edition</th><th>Domain</th><th>Modules</th><th>Clauses</th><th>Status</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((s) => (
            <tr key={s.code}>
              <td style={{ color: "var(--accent)", fontWeight: 600 }}>{s.code}</td>
              <td style={{ whiteSpace: "normal", maxWidth: 220 }}>{s.edition}</td>
              <td style={{ whiteSpace: "normal", maxWidth: 220 }}>{s.domain}</td>
              <td style={{ whiteSpace: "normal", maxWidth: 260 }}>{s.modules.join(", ")}</td>
              <td>{s.reference_clauses}</td>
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
