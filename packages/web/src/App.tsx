import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  api, type AnalysisResult, type BenchmarkReport, type DemoMeta, type DemoResult,
  type ProjectSummary, type RetainingWallDemo, type RoadEarthworkDemo, type SteelSection,
  type Standard, type StructuralModel,
} from "./lib/api";
import { extents, isStructuralModel } from "./lib/engineering";
import Console, { mkLog, type LogLine } from "./components/Console";
import Explorer, { type Selection } from "./components/Explorer";
import Properties from "./components/Properties";
import ResultsPanel from "./components/ResultsPanel";
import FrameViewport2D from "./components/FrameViewport2D";
import MassingViewport3D from "./components/MassingViewport3D";
import TerrainWorkspace from "./components/TerrainWorkspace";
import StandardsWorkspace from "./components/StandardsWorkspace";

type CenterView = "model2d" | "massing" | "results" | "terrain" | "standards";
type DiagMode = "none" | "deformed" | "N" | "V" | "M";
type Tab = "member" | "node" | "reaction" | "modes" | "trace";

const RIBBON_TABS = [
  "File", "Edit", "View", "Insert", "Geometry", "Structure", "Analyze",
  "Simulate", "BIM", "Survey", "Construction", "Reports", "Tools",
];

export default function App() {
  /* ---------------- state ---------------- */
  const [logs, setLogs] = useState<LogLine[]>([]);
  const [demos, setDemos] = useState<DemoMeta[]>([]);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [sections, setSections] = useState<SteelSection[]>([]);
  const [bench, setBench] = useState<BenchmarkReport | null>(null);
  const [standards, setStandards] = useState<Standard[]>([]);

  const [activeDemoId, setActiveDemoId] = useState<string | null>(null);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  const [activeProjectName, setActiveProjectName] = useState<string | null>(null);
  const [model, setModel] = useState<StructuralModel | null>(null);
  const [nonStructuralDemo, setNonStructuralDemo] = useState<RoadEarthworkDemo | RetainingWallDemo | null>(null);

  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [selection, setSelection] = useState<Selection>({ kind: null, id: null });

  const [view, setView] = useState<CenterView>("model2d");
  const [diag, setDiag] = useState<DiagMode>("none");
  const [exaggeration, setExaggeration] = useState(60);
  const [showLoads, setShowLoads] = useState(true);
  const [showGrid, setShowGrid] = useState(true);
  const [showSlabs, setShowSlabs] = useState(true);
  const [showSupports, setShowSupports] = useState(true);

  const [running, setRunning] = useState(false);
  const [includeSelfWeight, setIncludeSelfWeight] = useState(false);
  const [modal, setModal] = useState(false);
  const [numModes, setNumModes] = useState(4);
  const [solverState, setSolverState] = useState<{ status: string; dof: number | null }>({ status: "idle", dof: null });
  const [resTab, setResTab] = useState<Tab>("member");
  const [saveBusy, setSaveBusy] = useState(false);
  const [activeRibbon, setActiveRibbon] = useState("Analyze");

  const log = useCallback((level: LogLine["level"], msg: string) => {
    setLogs((l) => [...l.slice(-400), mkLog(level, msg)]);
  }, []);

  /* ---------------- bootstrap ---------------- */
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [d, p, s, b, st] = await Promise.all([api.demos(), api.projects(), api.sections(), api.benchmarks(), api.standards()]);
        if (cancelled) return;
        setDemos(d); setProjects(p); setSections(s); setBench(b); setStandards(st);
        log("ok", `API connected · ${d.length} demonstration projects · ${s.length} steel sections · ${st.length} standards registered`);
        log(b.all_passed ? "ok" : "err",
          `Solver validation suite: ${b.passed}/${b.count} analytical benchmarks ${b.all_passed ? "PASS" : "FAIL"}`);
        b.results.forEach((r) => {
          log(r.passed ? "solver" : "err",
            `  ${r.passed ? "PASS" : "FAIL"} ${r.name}: computed ${r.computed.toPrecision(6)} vs expected ${r.expected.toPrecision(6)} (rel err ${(r.rel_error * 100).toFixed(4)}%, tol ${(r.tolerance * 100).toFixed(2)}%)`);
        });
        if (p.length > 0) log("info", `${p.length} saved project(s) available in the explorer.`);
      } catch (e) {
        log("err", `Cannot reach the API: ${(e as Error).message}. Is the FastAPI service running on /api?`);
      }
    })();
    return () => { cancelled = true; };
  }, [log]);

  /* ---------------- model loading ---------------- */
  const loadDemo = useCallback(async (id: string) => {
    log("info", `Loading demonstration project '${id}'…`);
    setActiveProjectId(null); setActiveProjectName(null);
    setResult(null); setSelection({ kind: null, id: null }); setSolverState({ status: "idle", dof: null });
    try {
      const data = await api.demo(id);
      setActiveDemoId(id);
      if (isStructuralModel(data)) {
        setModel(data);
        setNonStructuralDemo(null);
        setView("model2d");
        log("ok", `Model '${data.name}' loaded: ${data.nodes.length} nodes, ${data.members.length} members, ${data.member_loads.length + data.nodal_loads.length} load entries.`);
        log("warn", `Demonstration data is SYNTHETIC / illustrative. ${data.notes ?? ""}`);
      } else {
        setModel(null);
        setNonStructuralDemo(data as RoadEarthworkDemo | RetainingWallDemo);
        setView("results");
        log("ok", `Loaded non-structural demo: ${(data as RoadEarthworkDemo).type}.`);
        log("warn", (data as RoadEarthworkDemo).notes);
      }
    } catch (e) {
      log("err", `Failed to load demo: ${(e as Error).message}`);
    }
  }, [log]);

  const openProject = useCallback(async (p: ProjectSummary) => {
    log("info", `Opening project '${p.name}' v${p.version}…`);
    try {
      const full = await api.project(p.id);
      const data = full.data as Record<string, unknown>;
      if (data && data.model && typeof data.model === "object") {
        const m = data.model as StructuralModel;
        if (Array.isArray(m.nodes) && Array.isArray(m.members)) {
          setModel(m);
          setActiveProjectId(p.id);
          setActiveProjectName(p.name);
          setActiveDemoId(null);
          setNonStructuralDemo(null);
          setResult((data.result as AnalysisResult) ?? null);
          setSelection({ kind: null, id: null });
          setView("model2d");
          log("ok", `Project loaded: ${m.nodes.length} nodes, ${m.members.length} members.`);
          return;
        }
      }
      log("warn", `Project '${p.name}' contains demo metadata only (structural model not embedded). Showing saved dataset.`);
      const demoId = (data.demoId as string) ?? null;
      if (demoId) await loadDemo(demoId);
    } catch (e) {
      log("err", `Failed to open project: ${(e as Error).message}`);
    }
  }, [loadDemo, log]);

  const saveProject = useCallback(async (kind: "new" | "version") => {
    if (!model) return;
    const base = activeProjectName ?? model.name;
    const name = kind === "new" ? window.prompt("Project name", base) : base;
    if (!name) return;
    setSaveBusy(true);
    try {
      const payload = { name, data: { model, demoId: activeDemoId, result } };
      let created: ProjectSummary;
      if (kind === "new" || !activeProjectId) {
        created = await api.createProject({ name, dimension: model.dimension ?? "2D", data: payload.data });
      } else {
        created = await api.saveVersion(activeProjectId, { name, dimension: model.dimension ?? "2D", data: payload.data });
      }
      const list = await api.projects();
      setProjects(list);
      setActiveProjectId(created.id);
      setActiveProjectName(name);
      log("ok", `Project saved: '${name}' → id ${created.id.slice(0, 12)} (v${created.version}).`);
    } catch (e) {
      log("err", `Save failed: ${(e as Error).message}`);
    } finally {
      setSaveBusy(false);
    }
  }, [model, activeProjectName, activeDemoId, result, activeProjectId, log]);

  const deleteProject = useCallback(async (id: string) => {
    if (!window.confirm("Delete this project permanently?")) return;
    try {
      await api.deleteProject(id);
      setProjects(await api.projects());
      if (activeProjectId === id) { setActiveProjectId(null); setActiveProjectName(null); }
      log("ok", `Project ${id.slice(0, 12)} deleted.`);
    } catch (e) {
      log("err", `Delete failed: ${(e as Error).message}`);
    }
  }, [activeProjectId, log]);

  const newProject = useCallback(() => {
    const template = model;
    setActiveProjectId(null);
    setActiveProjectName(null);
    if (template) {
      log("info", "New project: ready to save the current model under a new name. Use File → Save as new project.");
    } else {
      log("warn", "New project: load a demonstration model first, then File → Save as new project.");
    }
  }, [model, log]);

  /* ---------------- analysis ---------------- */
  const runAnalysis = useCallback(async (withModal: boolean) => {
    if (!model) return;
    setRunning(true);
    setSolverState({ status: "solving", dof: null });
    log("solver", `Assembling global stiffness matrix for '${model.name}' (${model.dimension}, ${model.members.length} members)…`);
    log("info", `Analysis run requested — solver: direct stiffness, options: self-weight=${includeSelfWeight}, modal=${withModal}${withModal ? `, ${numModes} modes` : ""}.`);
    try {
      let res: AnalysisResult;
      if (activeDemoId) {
        res = await api.analyzeDemo(activeDemoId);
        if (withModal) {
          const full = await api.analyze(model, { modal: true, num_modes: numModes, include_self_weight: includeSelfWeight });
          res = full;
        }
      } else {
        res = await api.analyze(model, { modal: withModal, num_modes: numModes, include_self_weight: includeSelfWeight });
      }
      setResult(res);
      setSolverState({ status: res.solver_status, dof: res.dof_count });
      setDiag("deformed");
      setView("model2d");
      log(res.solver_status === "converged" ? "ok" : "err",
        `Solver ${res.solver_status}. DOF=${res.dof_count}. Max displacement = ${(res.max_displacement * 1000).toFixed(4)} mm.`);
      log("solver", `Method: ${res.method}. ${res.notes}`);
      if (res.frequencies_hz?.length) {
        log("solver", `Natural frequencies (Hz): ${res.frequencies_hz.map((f) => f.toFixed(3)).join(", ")}`);
      }
      log("warn", "Result classification: PRELIMINARY NUMERICAL ANALYSIS. No code design checks were applied. Not for construction without qualified review.");
    } catch (e) {
      setSolverState({ status: "error", dof: null });
      log("err", `Analysis failed: ${(e as Error).message}`);
    } finally {
      setRunning(false);
    }
  }, [model, activeDemoId, includeSelfWeight, numModes, log]);

  /* ---------------- csv export ---------------- */
  const exportCsv = useCallback(() => {
    if (!model || !result) return;
    const lines: string[] = [];
    lines.push("CIVILCONSTRUCT 3D ENTERPRISE - RESULT EXPORT");
    lines.push(`Model,${model.name}`);
    lines.push(`Method,${result.method}`);
    lines.push(`Status,${result.solver_status}`);
    lines.push(`DOF,${result.dof_count}`);
    lines.push(`Generated,${new Date().toISOString()}`);
    lines.push("CLASSIFICATION,PRELIMINARY NUMERICAL ANALYSIS - NOT A CODE-COMPLIANT DESIGN");
    lines.push("");
    lines.push("MEMBER RESULTS (N, V, M in N and N.m)");
    lines.push("Member,Section,Length_m,N_i,N_j,V_i,V_j,M_i,M_j,T_i");
    for (const m of model.members) {
      const f = result.member_forces[m.id];
      if (!f) continue;
      lines.push([m.id, m.section_id, f.length, f.axial_i, f.axial_j, f.shear_y_i, f.shear_y_j, f.moment_z_i, f.moment_z_j, f.torsion_i ?? 0].join(","));
    }
    lines.push("");
    lines.push("NODAL DISPLACEMENTS (m, rad)");
    lines.push("Node,x,y,ux,uy,rz");
    for (const n of model.nodes) {
      const d = result.displacements[n.id] ?? [0, 0, 0];
      lines.push([n.id, n.x, n.y, d[0], d[1], d[2] ?? 0].join(","));
    }
    lines.push("");
    lines.push("SUPPORT REACTIONS (N, N.m)");
    lines.push("Node,Rx,Ry,Mz");
    for (const [id, r] of Object.entries(result.reactions)) {
      lines.push([id, r[0] ?? 0, r[1] ?? 0, r[2] ?? 0].join(","));
    }
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `civilconstruct_results_${Date.now()}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
    log("info", "Result tables exported as CSV (with method, status and classification header).");
  }, [model, result, log]);

  /* ---------------- derived ---------------- */
  const demoMeta = useMemo(() => demos.find((d) => d.id === activeDemoId) ?? null, [demos, activeDemoId]);
  const ext = useMemo(() => (model ? extents(model) : null), [model]);

  const handleSelect = useCallback((s: Selection) => {
    setSelection(s);
    if (s.kind === "member") setView("model2d");
  }, []);

  const selectMember = useCallback((id: string) => {
    setSelection({ kind: "member", id });
  }, []);

  /* ---------------- render ---------------- */
  return (
    <div className="shell">
      {/* ============ RIBBON ============ */}
      <header className="ribbon">
        <div className="brand">
          <div className="brand-title">
            <span className="brand-mark"><span /><span /><span /></span>
            CIVILCONSTRUCT 3D
          </div>
          <div className="brand-sub">Enterprise · engineering laboratory</div>
        </div>
        <div className="tabs">
          {RIBBON_TABS.map((t) => (
            <button key={t} className={`tab ${activeRibbon === t ? "on" : ""}`} onClick={() => {
              setActiveRibbon(t);
              if (t === "Analyze") { setView("model2d"); log("info", "Analyze ribbon: choose a model, then run the direct stiffness solver."); }
              if (t === "Reports") { setView("results"); log("info", "Reports ribbon: result tables with full traceability."); }
              if (t === "BIM") { setView("massing"); log("info", "BIM ribbon: geometry massing viewport (visualisation only, not an FEM result)."); }
              if (t === "File") { log("info", "File: use New / Save project in the explorer header, or load a demonstration model."); }
              if (t === "Survey") { setView("terrain"); log("info", "Survey ribbon: terrain / earthwork workspace (grid-based cut & fill)."); }
              if (t === "Tools") { setView("standards"); log("info", "Tools ribbon: engineering standards registry with honest validation status."); }
            }}>{t}</button>
          ))}
        </div>
        <div className="ribbon-spacer" />
        <div className="ribbon-status">
          <button className="btn sm" onClick={() => saveProject("new")} disabled={!model || saveBusy}>Save as project</button>
          <button className="btn sm" onClick={() => saveProject("version")} disabled={!model || saveBusy}>Save version</button>
          <span className={`badge ${bench?.all_passed ? "ok" : bench ? "bad" : "muted"}`}>
            {bench ? `${bench.passed}/${bench.count} benchmarks` : "checks loading"}
          </span>
        </div>
      </header>

      {/* ============ WORKSPACE ============ */}
      <div className="workspace">
        {/* left */}
        <aside className="panel" style={{ width: 268, flex: "0 0 268px" }}>
          <Explorer
            projects={projects}
            activeProjectId={activeProjectId}
            activeProjectName={activeProjectName}
            demos={demos}
            activeDemoId={activeDemoId}
            model={model}
            selection={selection}
            onSelect={handleSelect}
            onPickDemo={loadDemo}
            onOpenProject={openProject}
            onNewProject={newProject}
            onDeleteProject={deleteProject}
          />
        </aside>

        {/* center */}
        <main className="center">
          {/* viewport toolbar */}
          <div style={{
            display: "flex", alignItems: "center", gap: 8, padding: "6px 10px",
            borderBottom: "1px solid var(--line)", background: "var(--bg-1)", flex: "0 0 auto", flexWrap: "wrap",
          }}>
            <div className="seg">
              <button className={view === "model2d" ? "on" : ""} onClick={() => setView("model2d")}>Model 2D</button>
              <button className={view === "massing" ? "on" : ""} onClick={() => setView("massing")}>Massing 3D</button>
              <button className={view === "results" ? "on" : ""} onClick={() => setView("results")}>Results</button>
              <button className={view === "terrain" ? "on" : ""} onClick={() => setView("terrain")}>Terrain</button>
              <button className={view === "standards" ? "on" : ""} onClick={() => setView("standards")}>Standards</button>
            </div>

            <div className="seg" title="Viewport display mode">
              {(["none", "deformed", "N", "V", "M"] as DiagMode[]).map((d) => (
                <button key={d} className={diag === d ? "on" : ""} onClick={() => setDiag(d)}
                  disabled={(d === "deformed" || d === "N" || d === "V" || d === "M") && !result}
                  title={(d === "deformed" || d === "N" || d === "V" || d === "M") && !result ? "Run analysis first" : undefined}
                >
                  {d === "none" ? "Model" : d === "deformed" ? "Deformed" : `${d} diagram`}
                </button>
              ))}
            </div>

            <label className="row small" style={{ cursor: "pointer", gap: 5 }}>
              <input type="checkbox" checked={showLoads} onChange={(e) => setShowLoads(e.target.checked)} /> Loads
            </label>
            <label className="row small" style={{ cursor: "pointer", gap: 5 }}>
              <input type="checkbox" checked={showGrid} onChange={(e) => setShowGrid(e.target.checked)} /> Grid
            </label>

            <div className="grow" />

            {result && (
              <span className="badge info" title="Solver result loaded">
                {result.solver_status} · {(result.max_displacement * 1000).toFixed(3)} mm
              </span>
            )}
            {demoMeta?.synthetic && <span className="badge warn">synthetic demo</span>}
            <button className="btn sm primary" disabled={!model || running} onClick={() => runAnalysis(modal)}
              title="Run the direct stiffness solver on the current model">
              {running ? "Solving…" : "Run solver"}
            </button>
          </div>

          {/* viewport body */}
          <div style={{ flex: 1, minHeight: 0, position: "relative" }}>
            {view === "model2d" && (
              model && model.dimension === "3D" ? (
                <div className="empty" style={{ paddingTop: 70 }}>
                  <b>{model.name}</b> is a full <b>3D</b> model ({model.nodes.length} nodes · {model.members.length} members).<br />
                  The 2D frame viewport does not project 3D geometry.
                  <div style={{ marginTop: 14 }}>
                    <button className="btn primary" onClick={() => setView("massing")}>Open 3D massing viewport</button>
                  </div>
                  <div className="note small" style={{ maxWidth: 520, margin: "18px auto 0", textAlign: "left" }}>
                    The solver analyses all 6 DOF per node. Use <b>Results</b> for the solved
                    displacements, reactions and member forces in the full 3D system, or run the
                    analysis to inspect nodal results.
                  </div>
                </div>
              ) : model ? (
                <FrameViewport2D
                  model={model} result={result} mode={diag} exaggeration={exaggeration}
                  selected={selection.kind === "member" ? selection.id : null}
                  onSelect={(id) => (id ? selectMember(id) : setSelection({ kind: null, id: null }))}
                  showLoads={showLoads} showGrid={showGrid}
                />
              ) : (
                <div className="empty" style={{ paddingTop: 80 }}>
                  Load a structural demonstration model from the explorer to begin.<br />
                  <span className="muted small">Terrain / geotechnical demos open in the Results workspace.</span>
                </div>
              )
            )}

            {view === "massing" && (
              model ? (
                <MassingViewport3D
                  model={model}
                  selected={selection.kind === "member" ? selection.id : null}
                  onSelect={(id) => (id ? selectMember(id) : setSelection({ kind: null, id: null }))}
                  showSlabs={showSlabs} showSupports={showSupports}
                />
              ) : (
                <div className="empty" style={{ paddingTop: 80 }}>Load a structural demonstration model to view 3D massing.</div>
              )
            )}

            {view === "results" && (
              <ResultsPanel
                model={model} result={result} meta={demoMeta} tab={resTab} setTab={setResTab} onExportCsv={exportCsv}
              />
            )}

            {/* massing toggles overlay */}
            {view === "massing" && model && (
              <div style={{ position: "absolute", top: 10, right: 10, display: "flex", flexDirection: "column", gap: 6, background: "rgba(11,15,20,0.85)", border: "1px solid var(--line)", borderRadius: 4, padding: 8 }}>
                <label className="row small" style={{ cursor: "pointer", gap: 6 }}>
                  <input type="checkbox" checked={showSlabs} onChange={(e) => setShowSlabs(e.target.checked)} /> Slabs
                </label>
                <label className="row small" style={{ cursor: "pointer", gap: 6 }}>
                  <input type="checkbox" checked={showSupports} onChange={(e) => setShowSupports(e.target.checked)} /> Footings
                </label>
              </div>
            )}

            {view === "terrain" && <TerrainWorkspace log={log} />}
            {view === "standards" && <StandardsWorkspace standards={standards} />}

            {/* non-structural demo panel */}
            {nonStructuralDemo && view === "results" && (
              <NonStructuralDemoPanel demo={nonStructuralDemo} />
            )}
          </div>

          {/* console */}
          <Console lines={logs} onClear={() => setLogs([])} solverState={solverState} />
        </main>

        {/* right */}
        <aside className="panel right" style={{ width: 306, flex: "0 0 306px" }}>
          <Properties
            model={model}
            selection={selection}
            result={result}
            sections={sections}
            modal={modal}
            includeSelfWeight={includeSelfWeight}
            numModes={numModes}
            exaggeration={exaggeration}
            running={running}
            onAnalyze={() => runAnalysis(modal)}
            onModal={() => runAnalysis(true)}
            setModal={setModal}
            setSelfWeight={setIncludeSelfWeight}
            setNumModes={setNumModes}
            setExaggeration={setExaggeration}
            benchOk={bench ? bench.all_passed : null}
            benchCount={bench ? `${bench.passed}/${bench.count}` : "-"}
          />
        </aside>
      </div>

      {/* footer */}
      {ext && model && (
        <div style={{
          flex: "0 0 auto", borderTop: "1px solid var(--line)", background: "var(--bg-1)",
          padding: "3px 12px", display: "flex", gap: 18, fontSize: 10, color: "var(--txt-3)",
          fontFamily: "var(--mono)",
        }}>
          <span>MODEL {model.id}</span>
          <span>{model.nodes.length} NODES · {model.members.length} MEMBERS</span>
          <span>EXTENT {ext.size.x.toFixed(2)} × {ext.size.y.toFixed(2)} m</span>
          <span>UNITS {model.units.length}/{model.units.force}</span>
          <span>CS: LOCAL CARTESIAN</span>
          <span style={{ marginLeft: "auto", color: activeProjectName ? "var(--ok)" : "var(--warn)" }}>
            {activeProjectName ? `SAVED PROJECT: ${activeProjectName}` : "UNSAVED SESSION"}
          </span>
        </div>
      )}
    </div>
  );
}

/* ---------------- non-structural demo renderer ---------------- */
function NonStructuralDemoPanel({ demo }: { demo: RoadEarthworkDemo | RetainingWallDemo }) {
  if ("earthwork" in demo) {
    const e = demo.earthwork;
    const s = demo.existing_stats; const d = demo.design_stats;
    return (
      <div className="pad scroll-y" style={{ position: "absolute", inset: 0, background: "var(--bg-0)" }}>
        <h3 style={{ margin: "0 0 4px", fontSize: 14 }}>Road corridor earthwork (terrain engine)</h3>
        <div className="row wrap" style={{ marginBottom: 12 }}>
          <span className="badge warn">synthetic demo</span>
          <span className="badge info">{demo.status}</span>
        </div>
        <div className="kv-grid" style={{ marginBottom: 12 }}>
          <div className="kv"><div className="k">Cut volume</div><div className="v">{e.cut.toFixed(2)} m³</div></div>
          <div className="kv"><div className="k">Fill volume</div><div className="v">{e.fill.toFixed(2)} m³</div></div>
          <div className="kv"><div className="k">Net</div><div className="v">{e.net.toFixed(2)} m³</div></div>
          <div className="kv"><div className="k">Cell area</div><div className="v">{e.cell_area} m²</div></div>
          <div className="kv"><div className="k">Existing min/max</div><div className="v">{s.min.toFixed(2)} / {s.max.toFixed(2)}</div></div>
          <div className="kv"><div className="k">Design min/max</div><div className="v">{d.min.toFixed(2)} / {d.max.toFixed(2)}</div></div>
        </div>
        <table className="tbl" style={{ marginBottom: 12 }}>
          <thead><tr><th>Surface</th><th className="num">min</th><th className="num">max</th><th className="num">mean</th><th className="num">range</th></tr></thead>
          <tbody>
            <tr><td>Existing ground</td><td className="num">{s.min.toFixed(2)}</td><td className="num">{s.max.toFixed(2)}</td><td className="num">{s.mean.toFixed(2)}</td><td className="num">{s.range.toFixed(2)}</td></tr>
            <tr><td>Design surface</td><td className="num">{d.min.toFixed(2)}</td><td className="num">{d.max.toFixed(2)}</td><td className="num">{d.mean.toFixed(2)}</td><td className="num">{d.range.toFixed(2)}</td></tr>
          </tbody>
        </table>
        <div className="note small">{demo.notes}</div>
      </div>
    );
  }
  return (
    <div className="pad scroll-y" style={{ position: "absolute", inset: 0, background: "var(--bg-0)" }}>
      <h3 style={{ margin: "0 0 4px", fontSize: 14 }}>Retaining wall earth pressure (Rankine)</h3>
      <div className="row wrap" style={{ marginBottom: 12 }}>
        <span className="badge warn">synthetic demo</span>
        <span className="badge info">{demo.status}</span>
      </div>
      <div className="kv-grid" style={{ marginBottom: 12 }}>
        <div className="kv"><div className="k">Wall height H</div><div className="v">{demo.H} m</div></div>
        <div className="kv"><div className="k">Unit weight γ</div><div className="v">{demo.gamma} N/m³</div></div>
        <div className="kv"><div className="k">Friction φ</div><div className="v">{demo.phi_deg}°</div></div>
        <div className="kv"><div className="k">Backfill slope β</div><div className="v">{demo.beta_deg}°</div></div>
        <div className="kv"><div className="k">Ka (horizontal)</div><div className="v">{demo.Ka_horizontal.toFixed(4)}</div></div>
        <div className="kv"><div className="k">P_a (horizontal)</div><div className="v">{(demo.Pa_per_m_horizontal / 1000).toFixed(1)} kN/m</div></div>
        <div className="kv"><div className="k">Ka (sloped)</div><div className="v">{demo.Ka_sloped.toFixed(4)}</div></div>
        <div className="kv"><div className="k">P_a (sloped)</div><div className="v">{(demo.Pa_per_m_sloped / 1000).toFixed(1)} kN/m</div></div>
      </div>
      <div className="note small">{demo.notes}</div>
    </div>
  );
}
