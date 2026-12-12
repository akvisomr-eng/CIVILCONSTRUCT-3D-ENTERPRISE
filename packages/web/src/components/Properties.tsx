/**
 * Right properties panel. Four sections:
 *  - object parameters for the current selection (from the real model)
 *  - analysis settings that are passed to the solver
 *  - live section property calculator (server-side, same engine as analysis)
 *  - solver validation badges (benchmark + convergence), never a fake "safe" state
 */
import type { AnalysisResult, Section, SteelSection, StructuralModel } from "../lib/api";
import { fmt, fmtForce, fmtHz, fmtLength } from "../lib/engineering";
import type { Selection } from "./Explorer";

interface Props {
  model: StructuralModel | null;
  selection: Selection;
  result: AnalysisResult | null;
  sections: SteelSection[];
  modal: boolean;
  includeSelfWeight: boolean;
  numModes: number;
  exaggeration: number;
  running: boolean;
  onAnalyze: () => void;
  onModal: () => void;
  setModal: (v: boolean) => void;
  setSelfWeight: (v: boolean) => void;
  setNumModes: (n: number) => void;
  setExaggeration: (n: number) => void;
  benchOk: boolean | null;
  benchCount: string;
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="prop-row"><span className="k">{k}</span><span className="v">{v}</span></div>;
}

export default function Properties(p: Props) {
  const m = p.model;
  const sel = p.selection;
  const member = m && sel.kind === "member" ? m.members.find((x) => x.id === sel.id) : undefined;
  const node = m && sel.kind === "node" ? m.nodes.find((x) => x.id === sel.id) : undefined;
  const sec: Section | undefined = member ? m!.sections.find((s) => s.id === member.section_id) : undefined;
  const mat = member ? m!.materials.find((x) => x.id === member.material_id) : undefined;
  const f = member && p.result ? p.result.member_forces[member.id] : undefined;

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", minHeight: 0 }}>
      <div className="panel-head">
        <span>Properties</span>
        {p.result && <span className="badge info">result loaded</span>}
      </div>

      <div className="panel-scroll">
        {/* ---------- selection ---------- */}
        <div className="section-label">Selection</div>
        {!member && !node && <div className="empty" style={{ padding: "12px" }}>Select a member or support in the explorer / viewport.</div>}

        {member && (
          <>
            <Row k="Member ID" v={member.id} />
            <Row k="Type" v={member.type} />
            <Row k="Node i → j" v={`${member.ni} → ${member.nj}`} />
            <Row k="Section" v={member.section_id} />
            <Row k="Material" v={member.material_id} />

            <div className="section-label">Section properties</div>
            {sec ? (
              <>
                <Row k="Area A" v={`${sec.A.toFixed(5)} m²`} />
                <Row k="I_z" v={`${sec.Iz.toExponential(3)} m⁴`} />
                <Row k="I_y" v={sec.Iy ? `${sec.Iy.toExponential(3)} m⁴` : "-"} />
                <Row k="J" v={sec.J ? `${sec.J.toExponential(3)} m⁴` : "-"} />
                <Row k="Radius r_z" v={sec.rz ? `${(sec.rz * 1000).toFixed(1)} mm` : "-"} />
                <Row k="Self weight" v={sec.weight_per_m ? `${sec.weight_per_m.toFixed(1)} N/m` : "-"} />
                <Row k="Source" v={<span style={{ color: sec.verified ? "var(--ok)" : "var(--warn)" }}>{sec.source ?? "computed"}</span>} />
              </>
            ) : <div className="empty">No section data.</div>}

            <div className="section-label">Material</div>
            {mat ? (
              <>
                <Row k="Name" v={mat.name} />
                <Row k="E" v={`${(mat.E / 1e9).toFixed(2)} GPa`} />
                <Row k="ν" v={mat.nu.toFixed(3)} />
                <Row k="ρ" v={`${mat.rho} kg/m³`} />
                {mat.fy ? <Row k="f_y" v={`${(mat.fy / 1e6).toFixed(0)} MPa`} /> : null}
              </>
            ) : <div className="empty">No material data.</div>}

            <div className="section-label">Solved forces (local axes)</div>
            {f ? (
              <>
                <Row k="Length" v={fmtLength(f.length)} />
                <Row k="N i / j" v={`${fmtForce(f.axial_i)} / ${fmtForce(f.axial_j)}`} />
                <Row k="V_y i / j" v={`${fmtForce(f.shear_y_i)} / ${fmtForce(f.shear_y_j)}`} />
                <Row k="M_z i / j" v={`${fmtForce(f.moment_z_i)} / ${fmtForce(f.moment_z_j)}`} />
                {(f.torsion_i ?? 0) !== 0 && <Row k="T" v={fmtForce(f.torsion_i)} />}
              </>
            ) : <div className="note">Not analysed in the current result set. Run analysis to obtain solved end forces.</div>}
          </>
        )}

        {node && (
          <>
            <Row k="Node ID" v={node.id} />
            <Row k="X" v={`${fmt(node.x, 4)} m`} />
            <Row k="Y" v={`${fmt(node.y, 4)} m`} />
            <Row k="Z" v={`${fmt(node.z, 4)} m`} />
            <Row k="Restraints" v={`[${node.restraint.map((r) => (r ? "1" : "0")).join(" ")}]`} />
            {p.result?.displacements?.[node.id] && (
              <>
                <div className="section-label">Solved displacement</div>
                <Row k="u_x" v={`${(p.result.displacements[node.id][0] * 1000).toFixed(4)} mm`} />
                <Row k="u_y" v={`${(p.result.displacements[node.id][1] * 1000).toFixed(4)} mm`} />
                {p.result.displacements[node.id][2] !== undefined && (
                  <Row k="θ_z" v={`${p.result.displacements[node.id][2].toExponential(3)} rad`} />
                )}
                {p.result.reactions?.[node.id] && (
                  <>
                    <div className="section-label">Support reaction</div>
                    <Row k="R_x" v={fmtForce(p.result.reactions[node.id][0])} />
                    <Row k="R_y" v={fmtForce(p.result.reactions[node.id][1])} />
                    {p.result.reactions[node.id][2] !== undefined && <Row k="M_z" v={`${(p.result.reactions[node.id][2] / 1000).toFixed(2)} kN·m`} />}
                  </>
                )}
              </>
            )}
          </>
        )}

        {/* ---------- analysis ---------- */}
        <div className="section-label">Analysis settings</div>
        <div className="pad">
          <div className="field">
            <label>Displaced-shape exaggeration</label>
            <input type="range" min={1} max={400} value={p.exaggeration}
              onChange={(e) => p.setExaggeration(Number(e.target.value))} />
            <span className="mono small muted">×{p.exaggeration} (visual only)</span>
          </div>
          <label className="row" style={{ cursor: "pointer", marginBottom: 8 }}>
            <input type="checkbox" checked={p.includeSelfWeight} onChange={(e) => p.setSelfWeight(e.target.checked)} />
            <span className="small">Include self-weight (from section &amp; density)</span>
          </label>
          <label className="row" style={{ cursor: "pointer", marginBottom: 8 }}>
            <input type="checkbox" checked={p.modal} onChange={(e) => p.setModal(e.target.checked)} />
            <span className="small">Modal (eigenvalue) analysis</span>
          </label>
          {p.modal && (
            <div className="field">
              <label>Number of modes</label>
              <input type="number" min={1} max={12} value={p.numModes}
                onChange={(e) => p.setNumModes(Math.max(1, Math.min(12, Number(e.target.value))))} />
            </div>
          )}
          <div className="row" style={{ gap: 6 }}>
            <button className="btn primary grow" disabled={!m || p.running} onClick={p.onAnalyze}>
              {p.running ? "Solving…" : "Run analysis"}
            </button>
            <button className="btn" disabled={!m || p.running} onClick={p.onModal} title="Run with modal analysis">
              Modal
            </button>
          </div>
        </div>

        {/* ---------- result summary ---------- */}
        {p.result && (
          <>
            <div className="section-label">Result summary</div>
            <Row k="Method" v={p.result.method} />
            <Row k="Status" v={<span style={{ color: p.result.solver_status === "converged" ? "var(--ok)" : "var(--bad)" }}>{p.result.solver_status}</span>} />
            <Row k="DOF" v={p.result.dof_count} />
            <Row k="Max displacement" v={`${(p.result.max_displacement * 1000).toFixed(4)} mm`} />
            {p.result.frequencies_hz?.length > 0 && (
              <>
                <div className="section-label">Natural frequencies</div>
                {p.result.frequencies_hz.map((fq, i) => (
                  <Row key={i} k={`Mode ${i + 1}`} v={fmtHz(fq)} />
                ))}
              </>
            )}
          </>
        )}

        {/* ---------- sect library ---------- */}
        <div className="section-label">Section library ({p.sections.length})</div>
        <div style={{ maxHeight: 150, overflowY: "auto" }}>
          <table className="tbl">
            <thead><tr><th>Profile</th><th className="num">A mm²</th><th className="num">I_z 10⁶</th></tr></thead>
            <tbody>
              {p.sections.map((s) => (
                <tr key={s.name}>
                  <td>{s.name}</td>
                  <td className="num">{s.A_mm2.toFixed(0)}</td>
                  <td className="num">{(s.Iz_mm4 / 1e6).toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* ---------- validation ---------- */}
        <div className="section-label">Validation</div>
        <div style={{ padding: "9px 11px" }}>
          <div className="row" style={{ marginBottom: 6 }}>
            <span className={p.benchOk === true ? "badge ok" : p.benchOk === false ? "badge bad" : "badge muted"}>
              benchmarks {p.benchOk === true ? "passing" : p.benchOk === false ? "failing" : "not loaded"}
            </span>
            <span className="mono small muted">{p.benchCount}</span>
          </div>
          <div className="note small">
            A converged solver run is <b>preliminary numerical analysis</b>, not a code-compliant design.
            Design checks (strength/stability) and engineer review are separate, pending modules.
          </div>
        </div>
      </div>
    </div>
  );
}
