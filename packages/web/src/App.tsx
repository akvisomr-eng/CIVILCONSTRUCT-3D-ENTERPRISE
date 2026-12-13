import { Suspense, lazy, useCallback, useEffect, useMemo, useState } from "react";
import {
  api, type AnalysisResult, type BenchmarkReport, type DemoMeta, type ProjectSummary,
  type RetainingWallDemo, type RoadEarthworkDemo, type Standard, type SteelSection,
  type StructuralModel,
} from "./lib/api";
import { extents, isStructuralModel } from "./lib/engineering";
import { fmtID } from "./lib/calc";
import {
  WORKSPACES, STATUS_LABEL, workspaceStats, type CenterView, type Workspace,
} from "./lib/workspaces";
import Console, { mkLog, type LogLine } from "./components/Console";
import Properties from "./components/Properties";
import ResultsPanel from "./components/ResultsPanel";
import FrameViewport2D from "./components/FrameViewport2D";
import Explorer, { type Selection } from "./components/Explorer";

// three.js is ~880 kB and is only needed when the 3D massing view is opened.
// Loading it lazily keeps it off the critical path for every other screen.
const MassingViewport3D = lazy(() => import("./components/MassingViewport3D"));
const DesignImportWorkspace = lazy(() => import("./components/DesignImportWorkspace"));
// Layar biaya baru dimuat saat dibuka: keduanya berat (tabel + editor JSON)
// dan tidak dipakai pada tampilan awal. Entry chunk dijaga di bawah 400 kB.
const PriceMasterWorkspace = lazy(() => import("./components/PriceMasterWorkspace"));
const RabGeneratorWorkspace = lazy(() => import("./components/RabGeneratorWorkspace"));
const TerrainWorkspace = lazy(() => import("./components/TerrainWorkspace"));
const BimImportWorkspace = lazy(() => import("./components/BimImportWorkspace"));
const CadExportWorkspace = lazy(() => import("./components/CadExportWorkspace"));
const FoundationWorkspace = lazy(() => import("./components/FoundationWorkspace"));
const HydraulicsWorkspace = lazy(() => import("./components/HydraulicsWorkspace"));
const ScheduleWorkspace = lazy(() => import("./components/ScheduleWorkspace"));
const FabricationWorkspace = lazy(() => import("./components/FabricationWorkspace"));
const TwinWorkspace = lazy(() => import("./components/TwinWorkspace"));
const QualityWorkspace = lazy(() => import("./components/QualityWorkspace"));
const HseWorkspace = lazy(() => import("./components/HseWorkspace"));
const SteelWorkspace = lazy(() => import("./components/SteelWorkspace"));
const ConcreteWorkspace = lazy(() => import("./components/ConcreteWorkspace"));
const ArWorkspace = lazy(() => import("./components/ArWorkspace"));
const DroneWorkspace = lazy(() => import("./components/DroneWorkspace"));
const CopilotWorkspace = lazy(() => import("./components/CopilotWorkspace"));
const SapWorkspace = lazy(() => import("./components/SapWorkspace"));
const ProcurementWorkspace = lazy(() => import("./components/ProcurementWorkspace"));
const SeismicWorkspace = lazy(() => import("./components/SeismicWorkspace"));
const EpmWorkspace = lazy(() => import("./components/EpmWorkspace"));
const SurveyWorkspace = lazy(() => import("./components/SurveyWorkspace"));
const TopographyWorkspace = lazy(() => import("./components/TopographyWorkspace"));
const SiteWorkspace = lazy(() => import("./components/SiteWorkspace"));
const GeotechWorkspace = lazy(() => import("./components/GeotechWorkspace"));
const RoadWorkspace = lazy(() => import("./components/RoadWorkspace"));
const BridgeWorkspace = lazy(() => import("./components/BridgeWorkspace"));
const StructuralWorkspace = lazy(() => import("./components/StructuralWorkspace"));
const BoqWorkspace = lazy(() => import("./components/BoqWorkspace"));
const EstimationWorkspace = lazy(() => import("./components/EstimationWorkspace"));
const StandardsWorkspace = lazy(() => import("./components/StandardsWorkspace"));
const WorkspaceCatalog = lazy(() => import("./components/WorkspaceCatalog"));
const PrintCenter = lazy(() => import("./components/PrintCenter"));

type DiagMode = "none" | "deformed" | "N" | "V" | "M";
type Tab = "member" | "node" | "reaction" | "modes" | "trace";
type View = CenterView;

const RIBBON: { key: string; view: View }[] = [
  { key: "Berkas", view: "proyek" },
  { key: "Ruang Kerja", view: "proyek" },
  { key: "Geometri", view: "massing" },
  { key: "Struktur", view: "model2d" },
  { key: "Analisis", view: "results" },
  { key: "Survei", view: "terrain" },
  { key: "Standar", view: "standards" },
  { key: "Laporan", view: "results" },
  { key: "Cetak", view: "cetak" },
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

  const [view, setView] = useState<View>("proyek");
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
  const [activeRibbon, setActiveRibbon] = useState("Ruang Kerja");
  const [selectedWorkspace, setSelectedWorkspace] = useState<Workspace | null>(null);

  const log = useCallback((level: LogLine["level"], msg: string) => {
    setLogs((l) => [...l.slice(-400), mkLog(level, msg)]);
  }, []);

  /* ---------------- bootstrap ---------------- */
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        // Setiap sumber dimuat TERPISAH. Sebelumnya `Promise.all` dipakai, dan
        // konsekuensinya satu kegagalan tunggal — misalnya penyimpanan proyek
        // belum dikonfigurasi di deployment (503) — membatalkan seluruh
        // bootstrap, sehingga pustaka demo, penampang, benchmark, dan standar
        // ikut kosong meski layanannya sehat. Data yang gagal dimuat kini
        // dilaporkan sendiri, sisanya tetap tampil.
        const ambil = async <T,>(label: string, fn: () => Promise<T>, fallback: T): Promise<T> => {
          try {
            return await fn();
          } catch (err) {
            if (!cancelled) log("err", `${label} gagal dimuat: ${(err as Error).message}`);
            return fallback;
          }
        };
        const [d, p, s, b, st] = await Promise.all([
          ambil("Pustaka demonstrasi", api.demos, [] as Awaited<ReturnType<typeof api.demos>>),
          ambil("Daftar proyek tersimpan", api.projects, [] as Awaited<ReturnType<typeof api.projects>>),
          ambil("Pustaka penampang", api.sections, [] as Awaited<ReturnType<typeof api.sections>>),
          ambil("Uji benchmark", api.benchmarks, null),
          ambil("Register standar", api.standards, [] as Awaited<ReturnType<typeof api.standards>>),
        ]);
        if (cancelled) return;
        setDemos(d); setProjects(p); setSections(s); setStandards(st);
        log("ok", `API terhubung · ${d.length} proyek demonstrasi · ${s.length} profil baja · ${st.length} standar terdaftar`);
        if (b) {
          setBench(b);
          log(b.all_passed ? "ok" : "err",
            `Uji validasi solver: ${b.passed}/${b.count} benchmark analitik ${b.all_passed ? "LULUS" : "GAGAL"}`);
          b.results.forEach((r) => {
            log(r.passed ? "solver" : "err",
              `  ${r.passed ? "LULUS" : "GAGAL"} ${r.name}: dihitung ${r.computed.toPrecision(6)} vs analitik ${r.expected.toPrecision(6)} (galat relatif ${(r.rel_error * 100).toFixed(4)}%)`);
          });
        }
        if (p.length > 0) log("info", `${p.length} proyek tersimpan tersedia di penjelajah.`);
        log("info", "Selamat datang. Buka menu 'Ruang Kerja' untuk melihat 28 workspace dan statusnya.");
      } catch (e) {
        log("err", `Tidak dapat menghubungi API: ${(e as Error).message}. Pastikan layanan FastAPI berjalan di /api.`);
      }
    })();
    return () => { cancelled = true; };
  }, [log]);

  /* ---------------- pemuatan model ---------------- */
  const loadDemo = useCallback(async (id: string) => {
    log("info", `Memuat proyek demonstrasi '${id}'…`);
    setActiveProjectId(null); setActiveProjectName(null);
    setResult(null); setSelection({ kind: null, id: null }); setSolverState({ status: "idle", dof: null });
    try {
      const data = await api.demo(id);
      setActiveDemoId(id);
      if (isStructuralModel(data)) {
        setModel(data);
        setNonStructuralDemo(null);
        setView(data.dimension === "3D" ? "massing" : "model2d");
        setActiveRibbon("Struktur");
        log("ok", `Model '${data.name}' dimuat: ${data.nodes.length} titik, ${data.members.length} anggota, ${data.member_loads.length + data.nodal_loads.length} entri beban.`);
        log("warn", `Data demonstrasi bersifat SINTETIS / ilustratif. ${data.notes ?? ""}`);
      } else {
        setModel(null);
        setNonStructuralDemo(data as RoadEarthworkDemo | RetainingWallDemo);
        setView("results");
        log("ok", `Demo non-struktural dimuat: ${(data as RoadEarthworkDemo).type}.`);
        log("warn", (data as RoadEarthworkDemo).notes);
      }
    } catch (e) {
      log("err", `Gagal memuat demo: ${(e as Error).message}`);
    }
  }, [log]);

  const openProject = useCallback(async (p: ProjectSummary) => {
    log("info", `Membuka proyek '${p.name}' v${p.version}…`);
    try {
      const full = await api.project(p.id);
      const data = full.data as Record<string, unknown>;
      const m = data?.model as StructuralModel | undefined;
      if (m && Array.isArray(m.nodes) && Array.isArray(m.members)) {
        setModel(m);
        setActiveProjectId(p.id);
        setActiveProjectName(p.name);
        setActiveDemoId(null);
        setNonStructuralDemo(null);
        setResult((data.result as AnalysisResult) ?? null);
        setSelection({ kind: null, id: null });
        setView(m.dimension === "3D" ? "massing" : "model2d");
        setActiveRibbon("Struktur");
        log("ok", `Proyek dimuat: ${m.nodes.length} titik, ${m.members.length} anggota.`);
        return;
      }
      const demoId = (data?.demoId as string) ?? null;
      if (demoId) await loadDemo(demoId);
      else log("warn", `Proyek '${p.name}' tidak memuat model struktur.`);
    } catch (e) {
      log("err", `Gagal membuka proyek: ${(e as Error).message}`);
    }
  }, [loadDemo, log]);

  const saveProject = useCallback(async (kind: "new" | "version") => {
    if (!model) return;
    const base = activeProjectName ?? model.name;
    const name = kind === "new" ? window.prompt("Nama proyek", base) : base;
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
      setProjects(await api.projects());
      setActiveProjectId(created.id);
      setActiveProjectName(name);
      log("ok", `Proyek tersimpan: '${name}' → id ${created.id.slice(0, 12)} (v${created.version}).`);
    } catch (e) {
      log("err", `Gagal menyimpan: ${(e as Error).message}`);
    } finally {
      setSaveBusy(false);
    }
  }, [model, activeProjectName, activeDemoId, result, activeProjectId, log]);

  const deleteProject = useCallback(async (id: string) => {
    if (!window.confirm("Hapus proyek ini secara permanen?")) return;
    try {
      await api.deleteProject(id);
      setProjects(await api.projects());
      if (activeProjectId === id) { setActiveProjectId(null); setActiveProjectName(null); }
      log("ok", `Proyek ${id.slice(0, 12)} dihapus.`);
    } catch (e) {
      log("err", `Gagal menghapus: ${(e as Error).message}`);
    }
  }, [activeProjectId, log]);

  const newProject = useCallback(() => {
    setActiveProjectId(null);
    setActiveProjectName(null);
    if (model) log("info", "Proyek baru: model saat ini siap disimpan dengan nama baru (Berkas → Simpan proyek baru).");
    else log("warn", "Proyek baru: muat model demonstrasi terlebih dahulu.");
  }, [model, log]);

  /* ---------------- analisis ---------------- */
  const runAnalysis = useCallback(async (withModal: boolean) => {
    if (!model) return;
    setRunning(true);
    setSolverState({ status: "solving", dof: null });
    log("solver", `Menyusun matriks kekakuan global untuk '${model.name}' (${model.dimension}, ${model.members.length} anggota)…`);
    log("info", `Permintaan analisis — solver: kekakuan langsung, opsi: berat sendiri=${includeSelfWeight}, modal=${withModal}${withModal ? `, ${numModes} mode` : ""}.`);
    try {
      let res: AnalysisResult;
      if (activeDemoId) {
        res = await api.analyzeDemo(activeDemoId);
        if (withModal) {
          res = await api.analyze(model, { modal: true, num_modes: numModes, include_self_weight: includeSelfWeight });
        }
      } else {
        res = await api.analyze(model, { modal: withModal, num_modes: numModes, include_self_weight: includeSelfWeight });
      }
      setResult(res);
      setSolverState({ status: res.solver_status, dof: res.dof_count });
      setDiag("deformed");
      log(res.solver_status === "converged" ? "ok" : "err",
        `Solver ${res.solver_status === "converged" ? "konvergen" : res.solver_status}. DOF=${res.dof_count}. Perpindahan maksimum = ${fmtID(res.max_displacement * 1000, 4)} mm.`);
      log("solver", `Metode: ${res.method}. ${res.notes}`);
      if (res.frequencies_hz?.length) {
        log("solver", `Frekuensi alami (Hz): ${res.frequencies_hz.map((f) => fmtID(f, 3)).join("; ")}`);
      }
      log("warn", "Klasifikasi hasil: ANALISIS NUMERIK PENDAHULUAN. Tidak ada pemeriksaan desain kode. Tidak untuk konstruksi tanpa tinjauan engineer.");
      log("info", "Buka menu Cetak untuk menghasilkan laporan perhitungan dari hasil ini.");
    } catch (e) {
      setSolverState({ status: "error", dof: null });
      log("err", `Analisis gagal: ${(e as Error).message}`);
    } finally {
      setRunning(false);
    }
  }, [model, activeDemoId, includeSelfWeight, numModes, log]);

  /* ---------------- ekspor CSV ---------------- */
  const exportCsv = useCallback(() => {
    if (!model || !result) return;
    const lines: string[] = [];
    lines.push("CIVILCONSTRUCT 3D ENTERPRISE - EKSPOR HASIL");
    lines.push(`Model,${model.name}`);
    lines.push(`Metode,${result.method}`);
    lines.push(`Status,${result.solver_status}`);
    lines.push(`DOF,${result.dof_count}`);
    lines.push(`Dibuat,${new Date().toISOString()}`);
    lines.push("KLASIFIKASI,ANALISIS NUMERIK PENDAHULUAN - BUKAN DESAIN MEMENUHI KODE");
    lines.push("");
    lines.push("HASIL ANGGOTA (N, V, M dalam N dan N.m)");
    lines.push("Anggota,Penampang,Panjang_m,N_i,N_j,V_i,V_j,M_i,M_j,T_i");
    for (const m of model.members) {
      const f = result.member_forces[m.id];
      if (!f) continue;
      lines.push([m.id, m.section_id, f.length, f.axial_i, f.axial_j, f.shear_y_i, f.shear_y_j, f.moment_z_i, f.moment_z_j, f.torsion_i ?? 0].join(","));
    }
    lines.push("");
    lines.push("PERPINDAHAN NODAL (m, rad)");
    lines.push("Titik,x,y,ux,uy,rz");
    for (const n of model.nodes) {
      const d = result.displacements[n.id] ?? [0, 0, 0];
      lines.push([n.id, n.x, n.y, d[0], d[1], d[2] ?? 0].join(","));
    }
    lines.push("");
    lines.push("REAKSI TUMPUAN (N, N.m)");
    lines.push("Titik,Rx,Ry,Mz");
    for (const [id, r] of Object.entries(result.reactions)) {
      lines.push([id, r[0] ?? 0, r[1] ?? 0, r[2] ?? 0].join(","));
    }
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `civilconstruct_hasil_${Date.now()}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
    log("info", "Tabel hasil diekspor ke CSV (disertai metode, status dan klasifikasi).");
  }, [model, result, log]);

  /* ---------------- turunan ---------------- */
  const demoMeta = useMemo(() => demos.find((d) => d.id === activeDemoId) ?? null, [demos, activeDemoId]);
  const ext = useMemo(() => (model ? extents(model) : null), [model]);
  const stats = workspaceStats();

  const handleSelect = useCallback((s: Selection) => {
    setSelection(s);
    if (s.kind === "member") { setView("model2d"); setActiveRibbon("Struktur"); }
  }, []);

  const openView = useCallback((v: View) => {
    setView(v);
    const map: Record<string, string> = {
      proyek: "Ruang Kerja", model2d: "Struktur", massing: "Geometri",
      results: "Laporan", terrain: "Survei", standards: "Standar", cetak: "Cetak",
    };
    if (map[v]) setActiveRibbon(map[v]);
    if (v === "cetak") log("info", "Pusat Cetak: pilih dokumen di kiri, lalu 'Cetak / Simpan PDF'.");
  }, [log]);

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
          <div className="brand-sub">Enterprise · laboratorium teknik</div>
        </div>
        <div className="tabs">
          {RIBBON.map((t) => (
            <button key={t.key} className={`tab ${activeRibbon === t.key ? "on" : ""}`} onClick={() => {
              setActiveRibbon(t.key);
              setView(t.view);
              if (t.key === "Ruang Kerja") log("info", "Katalog 28 workspace — status tiap modul dinyatakan terbuka.");
              if (t.key === "Cetak") log("info", "Pusat Cetak: dokumen, gambar, dan jadwal BIM dari data nyata.");
            }}>{t.key}</button>
          ))}
        </div>
        <div className="ribbon-spacer" />
        <div className="ribbon-status">
          <button className="btn sm" onClick={() => saveProject("new")} disabled={!model || saveBusy}>Simpan proyek baru</button>
          <button className="btn sm" onClick={() => saveProject("version")} disabled={!model || saveBusy}>Simpan versi</button>
          <span className={`badge ${bench?.all_passed ? "ok" : bench ? "bad" : "muted"}`}>
            {bench ? `${bench.passed}/${bench.count} benchmark` : "memuat uji"}
          </span>
        </div>
      </header>

      {/* ============ AREA KERJA ============ */}
      <div className="workspace">
        {/* kiri */}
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

        {/* tengah */}
        <main className="center">
          {/* bilah alat */}
          <div className="viewport-toolbar">
            <div className="seg">
              <button className={view === "proyek" ? "on" : ""} onClick={() => openView("proyek")}>Ruang Kerja</button>
              <button className={view === "model2d" ? "on" : ""} onClick={() => openView("model2d")}>Model 2D</button>
              <button className={view === "cad-export" ? "on" : ""} onClick={() => openView("cad-export")}>CAD 2D</button>
              <button className={view === "massing" ? "on" : ""} onClick={() => openView("massing")}>Massing 3D</button>
              <button className={view === "results" ? "on" : ""} onClick={() => openView("results")}>Hasil</button>
              <button className={view === "terrain" ? "on" : ""} onClick={() => openView("terrain")}>Terain</button>
              <button className={view === "bim-import" ? "on" : ""} onClick={() => openView("bim-import")}>Impor IFC</button>
              <button className={view === "standards" ? "on" : ""} onClick={() => openView("standards")}>Standar</button>
              <button className={view === "cetak" ? "on" : ""} onClick={() => openView("cetak")}>Cetak</button>
            </div>

            <div className="seg" title="Mode tampilan viewport">
              {(["none", "deformed", "N", "V", "M"] as DiagMode[]).map((d) => (
                <button key={d} className={diag === d ? "on" : ""} onClick={() => setDiag(d)}
                  disabled={(d === "deformed" || d === "N" || d === "V" || d === "M") && !result}
                  title={(d === "deformed" || d === "N" || d === "V" || d === "M") && !result ? "Jalankan analisis dulu" : undefined}
                >
                  {d === "none" ? "Model" : d === "deformed" ? "Terdeformasi" : `Diagram ${d}`}
                </button>
              ))}
            </div>

            <label className="row small" style={{ cursor: "pointer", gap: 5 }}>
              <input type="checkbox" checked={showLoads} onChange={(e) => setShowLoads(e.target.checked)} /> Beban
            </label>
            <label className="row small" style={{ cursor: "pointer", gap: 5 }}>
              <input type="checkbox" checked={showGrid} onChange={(e) => setShowGrid(e.target.checked)} /> Grid
            </label>

            <div className="grow" />

            {result && (
              <span className="badge info" title="Hasil solver dimuat">
                {result.solver_status === "converged" ? "konvergen" : result.solver_status} · {fmtID(result.max_displacement * 1000, 3)} mm
              </span>
            )}
            {demoMeta?.synthetic && <span className="badge warn">demo sintetis</span>}
            <button className="btn sm primary" disabled={!model || running} onClick={() => runAnalysis(modal)}
              title="Jalankan solver kekakuan langsung pada model saat ini">
              {running ? "Menghitung…" : "Jalankan solver"}
            </button>
          </div>

          {/* isi viewport */}
          <div style={{ flex: 1, minHeight: 0, position: "relative" }}>
            {/* View awal ("proyek") juga dimuat malas: tanpa batas sendiri,
                pemuatan pertama menembakkan error #426 sebelum chunk siap. */}
            <Suspense fallback={<div className="empty" style={{ paddingTop: 80 }}>Memuat katalog ruang kerja…</div>}>
            {view === "proyek" && (
              <WorkspaceCatalog
                demos={demos}
                savedProjects={projects.length}
                benchmarkOk={bench?.all_passed ?? null}
                benchmarkCount={bench ? `${bench.passed}/${bench.count}` : "-"}
                standardsCount={standards.length}
                sectionCount={sections.length}
                onOpenView={openView}
                onLoadDemo={loadDemo}
                onSelect={setSelectedWorkspace}
                selectedId={selectedWorkspace?.id ?? null}
              />
            )}
            </Suspense>

            {view === "model2d" && (
              model && model.dimension === "3D" ? (
                <div className="empty" style={{ paddingTop: 70 }}>
                  <b>{model.name}</b> adalah model <b>3D</b> penuh ({model.nodes.length} titik · {model.members.length} anggota).<br />
                  Viewport rangka 2D tidak memproyeksikan geometri 3D.
                  <div style={{ marginTop: 14 }}>
                    <button className="btn primary" onClick={() => openView("massing")}>Buka viewport massing 3D</button>
                  </div>
                  <div className="note small" style={{ maxWidth: 520, margin: "18px auto 0", textAlign: "left" }}>
                    Solver menganalisis seluruh 6 DOF per titik. Gunakan <b>Hasil</b> untuk perpindahan,
                    reaksi, dan gaya batang pada sistem 3D penuh.
                  </div>
                </div>
              ) : model ? (
                <FrameViewport2D
                  model={model} result={result} mode={diag} exaggeration={exaggeration}
                  selected={selection.kind === "member" ? selection.id : null}
                  onSelect={(id) => (id ? setSelection({ kind: "member", id }) : setSelection({ kind: null, id: null }))}
                  showLoads={showLoads} showGrid={showGrid}
                />
              ) : (
                <div className="empty" style={{ paddingTop: 80 }}>
                  Muat model struktur dari penjelajah untuk mulai.<br />
                  <span className="muted small">Demo terain/geoteknik terbuka di layar Hasil.</span>
                </div>
              )
            )}

            {view === "massing" && (
              model ? (
                <Suspense fallback={<div className="empty" style={{ paddingTop: 80 }}>Memuat mesin 3D…</div>}>
                  <MassingViewport3D
                    model={model}
                    selected={selection.kind === "member" ? selection.id : null}
                    onSelect={(id) => (id ? setSelection({ kind: "member", id }) : setSelection({ kind: null, id: null }))}
                    showSlabs={showSlabs} showSupports={showSupports}
                  />
                </Suspense>
              ) : <div className="empty" style={{ paddingTop: 80 }}>Muat model struktur untuk melihat massing 3D.</div>
            )}

            {view === "results" && (
              <>
                <ResultsPanel
                  model={model} result={result} meta={demoMeta} tab={resTab} setTab={setResTab} onExportCsv={exportCsv}
                />
                {nonStructuralDemo && <NonStructuralDemoPanel demo={nonStructuralDemo} />}
              </>
            )}

            {/* Semua layar dimuat malas: satu Suspense di sini mencegah
                layar kosong saat chunk-nya sedang diunduh. */}
            <Suspense fallback={<div className="empty" style={{ paddingTop: 80 }}>Memuat layar…</div>}>
            {view === "terrain" && <TerrainWorkspace log={log} />}
            {view === "bim-import" && <BimImportWorkspace log={log} />}
            {view === "cad-export" && <CadExportWorkspace log={log} />}
            {view === "foundation" && <FoundationWorkspace log={log} />}
            {view === "hydraulics" && <HydraulicsWorkspace log={log} />}
            {view === "schedule" && <ScheduleWorkspace log={log} />}
            {view === "fabrication" && <FabricationWorkspace log={log} />}
            {view === "boq" && <BoqWorkspace log={log} />}
            {view === "estimation" && <EstimationWorkspace log={log} />}
            {view === "design-import" && (
              <Suspense fallback={<div className="muted small" style={{ padding: 16 }}>Memuat impor desain…</div>}>
                <DesignImportWorkspace log={log} />
              </Suspense>
            )}
            {view === "price-master" && (
              <Suspense fallback={<div className="empty" style={{ paddingTop: 80 }}>Memuat master data harga…</div>}>
                <PriceMasterWorkspace log={log} />
              </Suspense>
            )}
            {view === "rab" && (
              <Suspense fallback={<div className="empty" style={{ paddingTop: 80 }}>Memuat generator RAB…</div>}>
                <RabGeneratorWorkspace log={log} />
              </Suspense>
            )}
            {view === "twin" && <TwinWorkspace log={log} />}
            {view === "quality" && <QualityWorkspace log={log} />}
            {view === "hse" && <HseWorkspace log={log} />}
            {view === "steel" && <SteelWorkspace log={log} />}
            {view === "concrete" && <ConcreteWorkspace log={log} />}
            {view === "ar" && <ArWorkspace log={log} />}
            {view === "drone" && <DroneWorkspace log={log} />}
            {view === "copilot" && <CopilotWorkspace log={log} model={model} />}
            {view === "sap" && <SapWorkspace log={log} model={model} />}
            {view === "pengadaan" && <ProcurementWorkspace log={log} />}
            {view === "seismic" && <SeismicWorkspace log={log} />}
            {view === "epm" && <EpmWorkspace log={log} />}
            {view === "survey" && <SurveyWorkspace log={log} />}
            {view === "topography" && <TopographyWorkspace log={log} />}
            {view === "site" && <SiteWorkspace log={log} />}
            {view === "geotech" && <GeotechWorkspace log={log} />}
            {view === "road" && <RoadWorkspace log={log} />}
            {view === "bridge" && <BridgeWorkspace log={log} />}
            {view === "structural" && <StructuralWorkspace log={log} />}
            {view === "standards" && <StandardsWorkspace standards={standards} />}
            </Suspense>

            {/* PrintCenter juga dimuat malas; tanpa Suspense sendiri React
                melempar #426 dan mengosongkan seluruh pohon. */}
            <Suspense fallback={<div className="empty" style={{ paddingTop: 80 }}>Memuat pusat cetak…</div>}>
            {view === "cetak" && (
              <PrintCenter
                model={model} result={result} meta={demoMeta} standards={standards}
                workspaces={WORKSPACES} projectName={activeProjectName}
                onExportPdf={(title) => {
                  log("info", `Menyiapkan cetak: ${title}`);
                  window.print();
                }}
              />
            )}
            </Suspense>

            {view === "massing" && model && (
              <div style={{ position: "absolute", top: 10, right: 10, display: "flex", flexDirection: "column", gap: 6, background: "rgba(11,15,20,0.85)", border: "1px solid var(--line)", borderRadius: 4, padding: 8 }}>
                <label className="row small" style={{ cursor: "pointer", gap: 6 }}>
                  <input type="checkbox" checked={showSlabs} onChange={(e) => setShowSlabs(e.target.checked)} /> Pelat
                </label>
                <label className="row small" style={{ cursor: "pointer", gap: 6 }}>
                  <input type="checkbox" checked={showSupports} onChange={(e) => setShowSupports(e.target.checked)} /> Pondasi
                </label>
              </div>
            )}
          </div>

          {/* konsol */}
          <Console lines={logs} onClear={() => setLogs([])} solverState={solverState} />
        </main>

        {/* kanan */}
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
      <div className="statusbar">
        <span>{WORKSPACES.length} WORKSPACE · {stats.tersedia} tersedia · {stats.sebagian} sebagian · {stats.visualisasi} visualisasi · {stats.direncanakan} direncanakan</span>
        {ext && model && (
          <>
            <span>MODEL {model.id}</span>
            <span>{model.nodes.length} TITIK · {model.members.length} ANGGOTA</span>
            <span>BENTANG {fmtID(ext.size.x, 2)} × {fmtID(ext.size.y, 2)} m</span>
            <span>SATUAN {model.units.length}/{model.units.force}</span>
          </>
        )}
        <span style={{ marginLeft: "auto", color: activeProjectName ? "var(--ok)" : "var(--warn)" }}>
          {activeProjectName ? `PROYEK TERSIMPAN: ${activeProjectName}` : "SESI BELUM DISIMPAN"}
        </span>
      </div>
    </div>
  );
}

/* ---------------- panel demo non-struktural ---------------- */
function NonStructuralDemoPanel({ demo }: { demo: RoadEarthworkDemo | RetainingWallDemo }) {
  if ("earthwork" in demo) {
    const e = demo.earthwork;
    const s = demo.existing_stats; const d = demo.design_stats;
    return (
      <div className="pad scroll-y" style={{ position: "absolute", inset: 0, background: "var(--bg-0)" }}>
        <h3 style={{ margin: "0 0 4px", fontSize: 14 }}>Pekerjaan tanah koridor jalan (mesin terain)</h3>
        <div className="row wrap" style={{ marginBottom: 12 }}>
          <span className="badge warn">demo sintetis</span>
          <span className="badge info">{demo.status}</span>
        </div>
        <div className="kv-grid" style={{ marginBottom: 12 }}>
          <div className="kv"><div className="k">Volume galian</div><div className="v">{fmtID(e.cut)} m³</div></div>
          <div className="kv"><div className="k">Volume timbunan</div><div className="v">{fmtID(e.fill)} m³</div></div>
          <div className="kv"><div className="k">Bersih</div><div className="v">{fmtID(e.net)} m³</div></div>
          <div className="kv"><div className="k">Luas sel</div><div className="v">{fmtID(e.cell_area)} m²</div></div>
          <div className="kv"><div className="k">Eksisting min/maks</div><div className="v">{fmtID(s.min)} / {fmtID(s.max)}</div></div>
          <div className="kv"><div className="k">Rencana min/maks</div><div className="v">{fmtID(d.min)} / {fmtID(d.max)}</div></div>
        </div>
        <table className="tbl" style={{ marginBottom: 12 }}>
          <thead><tr><th>Permukaan</th><th className="num">min</th><th className="num">maks</th><th className="num">rata²</th><th className="num">beda</th></tr></thead>
          <tbody>
            <tr><td>Tanah eksisting</td><td className="num">{fmtID(s.min)}</td><td className="num">{fmtID(s.max)}</td><td className="num">{fmtID(s.mean)}</td><td className="num">{fmtID(s.range)}</td></tr>
            <tr><td>Permukaan rencana</td><td className="num">{fmtID(d.min)}</td><td className="num">{fmtID(d.max)}</td><td className="num">{fmtID(d.mean)}</td><td className="num">{fmtID(d.range)}</td></tr>
          </tbody>
        </table>
        <div className="note small">{demo.notes}</div>
      </div>
    );
  }
  return (
    <div className="pad scroll-y" style={{ position: "absolute", inset: 0, background: "var(--bg-0)" }}>
      <h3 style={{ margin: "0 0 4px", fontSize: 14 }}>Tekanan tanah dinding penahan (Rankine)</h3>
      <div className="row wrap" style={{ marginBottom: 12 }}>
        <span className="badge warn">demo sintetis</span>
        <span className="badge info">{demo.status}</span>
      </div>
      <div className="kv-grid" style={{ marginBottom: 12 }}>
        <div className="kv"><div className="k">Tinggi dinding H</div><div className="v">{fmtID(demo.H)} m</div></div>
        <div className="kv"><div className="k">Berat isi γ</div><div className="v">{fmtID(demo.gamma, 0)} N/m³</div></div>
        <div className="kv"><div className="k">Gesekan φ</div><div className="v">{fmtID(demo.phi_deg, 0)}°</div></div>
        <div className="kv"><div className="k">Kemiringan β</div><div className="v">{fmtID(demo.beta_deg, 0)}°</div></div>
        <div className="kv"><div className="k">Ka (horizontal)</div><div className="v">{fmtID(demo.Ka_horizontal, 4)}</div></div>
        <div className="kv"><div className="k">P_a (horizontal)</div><div className="v">{fmtID(demo.Pa_per_m_horizontal / 1000, 1)} kN/m</div></div>
        <div className="kv"><div className="k">Ka (miring)</div><div className="v">{fmtID(demo.Ka_sloped, 4)}</div></div>
        <div className="kv"><div className="k">P_a (miring)</div><div className="v">{fmtID(demo.Pa_per_m_sloped / 1000, 1)} kN/m</div></div>
      </div>
      <div className="note small">{demo.notes}</div>
    </div>
  );
}
