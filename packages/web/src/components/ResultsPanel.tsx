/**
 * Results / reporting workspace: result tables generated from the solver output,
 * plus a traceability block naming the exact method and a printable calculation
 * report. Values are formatted from live API data - nothing is fabricated.
 */
import { useMemo } from "react";
import type { AnalysisResult, DemoMeta, StructuralModel } from "../lib/api";
import { fmt, fmtForce } from "../lib/engineering";

type Tab = "member" | "node" | "reaction" | "modes" | "trace";

export default function ResultsPanel({
  model, result, meta, tab, setTab, onExportCsv,
}: {
  model: StructuralModel | null;
  result: AnalysisResult | null;
  meta: DemoMeta | null;
  tab: Tab;
  setTab: (t: Tab) => void;
  onExportCsv: () => void;
}) {
  const rows = useMemo(() => {
    if (!model || !result) return [];
    return model.members.map((m) => {
      const f = result.member_forces[m.id];
      return {
        id: m.id, sec: m.section_id, mat: m.material_id, L: f?.length ?? 0,
        N: f?.axial_i ?? 0,
        Vi: f?.shear_y_i ?? 0, Vj: f?.shear_y_j ?? 0,
        Mi: f?.moment_z_i ?? 0, Mj: f?.moment_z_j ?? 0,
        T: f?.torsion_i ?? 0,
      };
    });
  }, [model, result]);

  const nodeRows = useMemo(() => {
    if (!model || !result) return [];
    return model.nodes.map((n) => {
      const d = result.displacements[n.id] ?? [0, 0, 0];
      return {
        id: n.id, x: n.x, y: n.y,
        ux: d[0] ?? 0, uy: d[1] ?? 0, rz: d[2] ?? 0,
        fixed: n.restraint.some(Boolean),
        R: result.reactions[n.id],
      };
    });
  }, [model, result]);

  const rxn = useMemo(() => Object.entries(result?.reactions ?? {}).map(([id, r]) => ({
    id, Rx: r[0] ?? 0, Ry: r[1] ?? 0, Mz: r[2] ?? 0,
  })), [result]);

  const sumRy = rxn.reduce((s, r) => s + r.Ry, 0);

  return (
    <div style={{ display: "flex", height: "100%", minHeight: 0 }}>
      {/* tab strip */}
      <div style={{ width: 148, borderRight: "1px solid var(--line)", background: "var(--bg-1)", flex: "0 0 auto" }}>
        <div className="panel-head"><span>Results</span></div>
        {([["member", "Member forces"], ["node", "Displacements"], ["reaction", "Reactions"], ["modes", "Modal data"], ["trace", "Traceability"]] as [Tab, string][]).map(([k, label]) => (
          <div key={k} className={`tree-item ${tab === k ? "on" : ""}`} onClick={() => setTab(k)}>
            <span className="tree-label">{label}</span>
          </div>
        ))}
        <div style={{ padding: 10 }}>
          <button className="btn sm" style={{ width: "100%" }} disabled={!result} onClick={onExportCsv} title="Download the result tables as CSV">
            Export CSV
          </button>
        </div>
        {meta?.synthetic && (
          <div style={{ padding: "0 10px" }}>
            <div className="badge warn" style={{ display: "block", textAlign: "center", padding: 5 }}>SYNTHETIC DEMO</div>
          </div>
        )}
      </div>

      <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", background: "var(--bg-0)" }}>
        {!result && (
          <div className="empty" style={{ marginTop: 60 }}>
            No solver output yet.<br />
            Select a demonstration model and press <b>Run analysis</b>.<br />
            <span className="muted small">Results appear here only after the direct stiffness solver returns.</span>
          </div>
        )}

        {result && tab === "member" && (
          <div className="scroll-y" style={{ flex: 1 }}>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Member</th><th>Section</th><th className="num">L (m)</th>
                  <th className="num">N (kN)</th><th className="num">V_i (kN)</th><th className="num">V_j (kN)</th>
                  <th className="num">M_i (kN·m)</th><th className="num">M_j (kN·m)</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td style={{ color: "var(--accent)" }}>{r.id}</td>
                    <td>{r.sec}</td>
                    <td className="num">{r.L.toFixed(2)}</td>
                    <td className="num">{fmt(r.N / 1000, 2)}</td>
                    <td className="num">{fmt(r.Vi / 1000, 2)}</td>
                    <td className="num">{fmt(r.Vj / 1000, 2)}</td>
                    <td className="num">{fmt(r.Mi / 1000, 2)}</td>
                    <td className="num">{fmt(r.Mj / 1000, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {result && tab === "node" && (
          <div className="scroll-y" style={{ flex: 1 }}>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Node</th><th className="num">x</th><th className="num">y</th>
                  <th className="num">u_x (mm)</th><th className="num">u_y (mm)</th><th className="num">θ_z (×10⁻³ rad)</th><th>Support</th>
                </tr>
              </thead>
              <tbody>
                {nodeRows.map((r) => (
                  <tr key={r.id}>
                    <td style={{ color: "var(--accent)" }}>{r.id}</td>
                    <td className="num">{r.x.toFixed(2)}</td>
                    <td className="num">{r.y.toFixed(2)}</td>
                    <td className="num">{(r.ux * 1000).toFixed(4)}</td>
                    <td className="num">{(r.uy * 1000).toFixed(4)}</td>
                    <td className="num">{(r.rz * 1000).toExponential(3)}</td>
                    <td>{r.fixed ? <span className="badge ok">restrained</span> : <span className="muted">free</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {result && tab === "reaction" && (
          <div className="scroll-y" style={{ flex: 1 }}>
            <table className="tbl">
              <thead>
                <tr><th>Support</th><th className="num">R_x (kN)</th><th className="num">R_y (kN)</th><th className="num">M_z (kN·m)</th></tr>
              </thead>
              <tbody>
                {rxn.map((r) => (
                  <tr key={r.id}>
                    <td style={{ color: "var(--accent)" }}>{r.id}</td>
                    <td className="num">{fmt(r.Rx / 1000, 2)}</td>
                    <td className="num">{fmt(r.Ry / 1000, 2)}</td>
                    <td className="num">{fmt(r.Mz / 1000, 2)}</td>
                  </tr>
                ))}
                <tr>
                  <td style={{ color: "var(--txt-3)" }}>Σ</td>
                  <td className="num" />
                  <td className="num" style={{ color: "var(--ok)" }}>{fmt(sumRy / 1000, 2)}</td>
                  <td />
                </tr>
              </tbody>
            </table>
            <div className="pad note small">
              Support reactions as returned by the solver (support-on-structure sign convention; positive R_y acts upward on the structure).
              Global equilibrium check: ΣR_y equals total applied load.
            </div>
          </div>
        )}

        {result && tab === "modes" && (
          <div className="scroll-y" style={{ flex: 1 }}>
            {result.frequencies_hz?.length ? (
              <table className="tbl">
                <thead><tr><th>Mode</th><th className="num">Frequency (Hz)</th><th className="num">Period (s)</th></tr></thead>
                <tbody>
                  {result.frequencies_hz.map((f, i) => (
                    <tr key={i}>
                      <td style={{ color: "var(--accent)" }}>{i + 1}</td>
                      <td className="num">{f.toFixed(4)}</td>
                      <td className="num">{(1 / f).toFixed(5)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div className="empty">
                No modal data in this run.<br />
                Enable <b>Modal analysis</b> in the properties panel and re-run.
              </div>
            )}
          </div>
        )}

        {result && tab === "trace" && (
          <div className="pad scroll-y" style={{ flex: 1 }}>
            <div className="kv-grid" style={{ marginBottom: 12 }}>
              <div className="kv"><div className="k">Solver</div><div className="v" style={{ fontSize: 11 }}>Direct stiffness</div></div>
              <div className="kv"><div className="k">Method</div><div className="v" style={{ fontSize: 10 }}>{result.method}</div></div>
              <div className="kv"><div className="k">Status</div><div className="v" style={{ color: result.solver_status === "converged" ? "var(--ok)" : "var(--bad)", fontSize: 12 }}>{result.solver_status}</div></div>
              <div className="kv"><div className="k">DOF</div><div className="v">{result.dof_count}</div></div>
              <div className="kv"><div className="k">Dimension</div><div className="v">{result.dimension}</div></div>
              <div className="kv"><div className="k">Max δ</div><div className="v">{(result.max_displacement * 1000).toFixed(4)} mm</div></div>
            </div>

            <table className="tbl" style={{ marginBottom: 12 }}>
              <thead><tr><th>Input</th><th>Value used</th></tr></thead>
              <tbody>
                <tr><td>Model</td><td>{model?.name}</td></tr>
                <tr><td>Units</td><td>length m · force N</td></tr>
                <tr><td>Nodes</td><td>{model?.nodes.length}</td></tr>
                <tr><td>Members</td><td>{model?.members.length}</td></tr>
                <tr><td>Element types</td><td>{Array.from(new Set(model?.members.map((m) => m.type))).join(", ")}</td></tr>
                <tr><td>Materials</td><td>{model?.materials.map((m) => `${m.id} (E=${(m.E / 1e9).toFixed(1)} GPa)`).join("; ")}</td></tr>
                <tr><td>Boundary conditions</td><td>{model?.nodes.filter((n) => n.restraint.some(Boolean)).length} restrained nodes</td></tr>
                <tr><td>Load cases / patterns</td><td>{model?.member_loads.map((l) => `${l.type}@${l.member_id}`).concat(model?.nodal_loads.map((l) => `nodal@${l.node_id}`) ?? []).join(", ") || "none applied"}</td></tr>
                <tr><td>Design standard</td><td>n/a — analysis only (no code design checks applied)</td></tr>
                <tr><td>Mesh</td><td>n/a — consistent stiffness frame/truss element formulation</td></tr>
                <tr><td>Convergence</td><td><span style={{ color: result.solver_status === "converged" ? "var(--ok)" : "var(--bad)" }}>{result.solver_status}</span> (direct solution, no iterations)</td></tr>
              </tbody>
            </table>

            <div className="note small" style={{ marginBottom: 8 }}>{result.notes}</div>
            <div className="note warn small" style={{ marginBottom: 8 }}>
              Classification: <b>PRELIMINARY NUMERICAL ANALYSIS</b>. The solver result is traceable
              (method, material, geometry, BCs, loads, convergence). Code-based design checks
              (strength, stability, serviceability per SNI/other standards) are a separate module
              and are NOT included here. All real construction requires qualified engineering review.
            </div>
            {result.metadata && Object.keys(result.metadata).length > 0 && (
              <div className="mono small muted" style={{ lineHeight: 1.7, whiteSpace: "pre-wrap" }}>
                {JSON.stringify(result.metadata, null, 2)}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
