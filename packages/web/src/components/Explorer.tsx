/**
 * Left project explorer: the persisted project model as a tree, with the
 * structural/terrain data the solver actually consumes. Selecting a node drives
 * the properties panel and the viewport highlight.
 */
import type { DemoMeta, ProjectSummary, StructuralModel } from "../lib/api";

export type SelectionKind = "member" | "node" | "demo" | null;
export interface Selection { kind: SelectionKind; id: string | null }

interface Props {
  projects: ProjectSummary[];
  activeProjectId: string | null;
  activeProjectName: string | null;
  demos: DemoMeta[];
  activeDemoId: string | null;
  model: StructuralModel | null;
  selection: Selection;
  onSelect: (s: Selection) => void;
  onPickDemo: (id: string) => void;
  onOpenProject: (p: ProjectSummary) => void;
  onNewProject: () => void;
  onDeleteProject: (id: string) => void;
}

export default function Explorer(p: Props) {
  const m = p.model;
  const levels = m ? Array.from(new Set(m.nodes.map((n) => Math.round(n.y * 100) / 100))).sort((a, b) => a - b) : [];
  const restraintCount = m ? m.nodes.filter((n) => n.restraint.some(Boolean)).length : 0;
  const supports = m ? m.nodes.filter((n) => n.restraint.some(Boolean)) : [];

  return (
    <>
      <div className="panel-head">
        <span>Project Explorer</span>
        <button className="btn sm" onClick={p.onNewProject}>+ New</button>
      </div>
      <div className="panel-scroll">
        {/* ---- project tree ---- */}
        <div className="section-label">Saved projects</div>
        {p.projects.length === 0 && <div className="empty" style={{ padding: "12px 14px" }}>No saved projects yet.</div>}
        {p.projects.map((pr) => (
          <div
            key={pr.id}
            className={`tree-item ${p.activeProjectId === pr.id ? "on" : ""}`}
            onClick={() => p.onOpenProject(pr)}
            title={`${pr.name} · v${pr.version} · ${pr.dimension}`}
          >
            <span className="dot" style={{ background: "#38bdf8" }} />
            <span className="tree-label">{pr.name}</span>
            <span className="tree-count">v{pr.version}</span>
            <button
              className="btn sm ghost"
              style={{ padding: "0 4px", lineHeight: 1 }}
              onClick={(e) => { e.stopPropagation(); p.onDeleteProject(pr.id); }}
              title="Delete project"
            >×</button>
          </div>
        ))}

        <div className="section-label">Demonstration library (synthetic)</div>
        {p.demos.map((d) => (
          <div
            key={d.id}
            className={`tree-item ${p.activeDemoId === d.id ? "on" : ""}`}
            onClick={() => p.onPickDemo(d.id)}
            title={`${d.title} — ${d.domain}. SYNTHETIC demonstration data.`}
          >
            <span className="dot" style={{ background: d.dimension === "terrain" ? "#a78bfa" : "#22c55e" }} />
            <span className="tree-label">{d.title}</span>
            <span className="tree-count">{d.dimension}</span>
          </div>
        ))}

        {/* ---- active model tree ---- */}
        {m && (
          <>
            <div className="section-label">Model · {m.name}</div>
            <div className="tree-group">
              <div className="tree-item" style={{ cursor: "default" }}>
                <span className="dot" style={{ background: "#64748b" }} />
                <span className="tree-label">Levels &amp; grids</span>
                <span className="tree-count">{levels.length}</span>
              </div>
              {levels.map((y) => (
                <div key={y} className="tree-item tree-sub" style={{ cursor: "default" }}>
                  <span className="tree-label">Level +{y.toFixed(2)} m</span>
                  <span className="tree-count">{m.nodes.filter((n) => Math.abs(n.y - y) < 1e-6).length} nodes</span>
                </div>
              ))}
            </div>

            <div className="tree-group">
              <div className="tree-item" style={{ cursor: "default" }}>
                <span className="dot" style={{ background: "#94a3b8" }} />
                <span className="tree-label">Structural members</span>
                <span className="tree-count">{m.members.length}</span>
              </div>
              {m.members.map((mm) => (
                <div
                  key={mm.id}
                  className={`tree-item tree-sub ${p.selection.kind === "member" && p.selection.id === mm.id ? "on" : ""}`}
                  onClick={() => p.onSelect({ kind: "member", id: mm.id })}
                >
                  <span className="dot" style={{ background: mm.type.startsWith("frame") ? "#38bdf8" : "#c084fc" }} />
                  <span className="tree-label">{mm.id}</span>
                  <span className="tree-count" style={{ maxWidth: 96, overflow: "hidden", textOverflow: "ellipsis" }}>{mm.section_id}</span>
                </div>
              ))}
            </div>

            <div className="tree-group">
              <div className="tree-item" style={{ cursor: "default" }}>
                <span className="dot" style={{ background: "#22c55e" }} />
                <span className="tree-label">Supports</span>
                <span className="tree-count">{restraintCount}</span>
              </div>
              {supports.map((n) => (
                <div
                  key={n.id}
                  className={`tree-item tree-sub ${p.selection.kind === "node" && p.selection.id === n.id ? "on" : ""}`}
                  onClick={() => p.onSelect({ kind: "node", id: n.id })}
                >
                  <span className="tree-label">{n.id}</span>
                  <span className="tree-count">{n.restraint.filter(Boolean).length}DOF</span>
                </div>
              ))}
            </div>

            <div className="tree-group">
              <div className="tree-item" style={{ cursor: "default" }}>
                <span className="dot" style={{ background: "#f472b6" }} />
                <span className="tree-label">Load cases</span>
                <span className="tree-count">{m.member_loads.length + m.nodal_loads.length}</span>
              </div>
              {m.member_loads.map((l, i) => (
                <div key={`ml-${i}`} className="tree-item tree-sub" style={{ cursor: "default" }}>
                  <span className="tree-label">{l.type} · {l.member_id}</span>
                  <span className="tree-count">{(l as { w?: number; p?: number }).w !== undefined
                    ? `${(((l as { w: number }).w) / 1000).toFixed(2)} kN/m`
                    : `${(((l as { p: number }).p) / 1000).toFixed(1)} kN`}</span>
                </div>
              ))}
              {m.nodal_loads.map((l, i) => (
                <div key={`nl-${i}`} className="tree-item tree-sub" style={{ cursor: "default" }}>
                  <span className="tree-label">Nodal · {l.node_id}</span>
                  <span className="tree-count">{((l.fy ?? 0) / 1000).toFixed(1)} kN</span>
                </div>
              ))}
            </div>

            <div className="tree-group">
              <div className="tree-item" style={{ cursor: "default" }}>
                <span className="dot" style={{ background: "#f59e0b" }} />
                <span className="tree-label">Materials</span>
                <span className="tree-count">{m.materials.length}</span>
              </div>
              {m.materials.map((mat) => (
                <div key={mat.id} className="tree-item tree-sub" style={{ cursor: "default" }}>
                  <span className="tree-label">{mat.name}</span>
                  <span className="tree-count">E {(mat.E / 1e9).toFixed(0)} GPa</span>
                </div>
              ))}
            </div>

            <div className="tree-group">
              <div className="tree-item" style={{ cursor: "default" }}>
                <span className="dot" style={{ background: "#a78bfa" }} />
                <span className="tree-label">Section profiles</span>
                <span className="tree-count">{m.sections.length}</span>
              </div>
              {m.sections.map((s) => (
                <div key={s.id} className="tree-item tree-sub" style={{ cursor: "default" }} title={`A=${s.A} m², Iz=${s.Iz} m⁴`}>
                  <span className="tree-label">{s.name}</span>
                  <span className="tree-count">A {s.A.toFixed(3)}</span>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </>
  );
}
