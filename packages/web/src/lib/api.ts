
// ---------- mutu, K3, jadwal, fabrikasi, biaya, digital twin ----------
export interface QcItem {
  id: string;
  description: string;
  status: "lulus" | "gagal" | "belum";
  evidence: string | null;
  witness: string | null;
}

export interface QcSummary {
  items: QcItem[];
  total: number;
  passed: number;
  failed: number;
  open: number;
  complete: boolean;
  closed: boolean;
  completion_percent: number;
  verdict: string;
  notes: string[];
}

export interface Hazard {
  id: string;
  description: string;
  likelihood: number;
  severity: number;
  score: number;
  level: "rendah" | "sedang" | "tinggi" | "ekstrem";
  required_action: string;
  control: string;
}

export interface HazardRegister {
  hazards: Hazard[];
  by_level: Record<string, number>;
  highest: Hazard;
  count: number;
  stop_work_required: boolean;
  notes: string[];
}

export interface Activity {
  id: string;
  name: string;
  duration: number;
  es: number; ef: number; ls: number; lf: number;
  total_float: number;
  free_float: number;
  critical: boolean;
  resources: Record<string, number>;
  cost: number;
  predecessors?: string[];
}

export interface ScheduleResult {
  activities: Activity[];
  project_duration: number;
  critical_path: string[];
  total_cost?: number;
}

export interface SCurvePoint {
  period: number;
  day: number;
  percent_complete: number;
  cumulative_cost: number;
  cost_fraction: number;
}

export interface SCurve {
  periods: SCurvePoint[];
}

export interface ResourceHistogram {
  resources: string[];
  series: Record<string, number[]>;
}

export interface BbsBar {
  mark: string;
  element: string;
  diameter: number;
  straight_length: number;
  count: number;
  hooks_start: number;
  hooks_end: number;
  bends: number;
  hook_angle: string;
  shape: string;
  unit_cut_length: number;
  total_length_m: number;
  mass_per_m_kg: number;
  total_mass_kg: number;
}

export interface Bbs {
  bars: BbsBar[];
  total_mass_kg?: number;
  notes?: string[];
}

export interface CutResult {
  stock_length?: number;
  bins?: { stock: number; pieces: number[]; used: number; waste: number }[];
  total_waste?: number;
  waste_percent?: number;
  note?: string;
}

export interface PriceItem {
  code: string;
  description: string;
  unit: string;
  unit_price: number;
  source: string;
  effective_date: string;
}

export interface PriceBook {
  items: Record<string, PriceItem>;
  notes?: string[];
}

export interface BqRow {
  code: string;
  description: string;
  unit: string;
  quantity: number;
  price_code: string;
  unit_price: number;
  amount: number;
  source: string;
  effective_date: string;
}

export interface Bq {
  rows: BqRow[];
  line_count?: number;
  subtotal?: number;
  overhead_percent?: number;
  overhead?: number;
  before_tax?: number;
  tax_percent?: number;
  tax?: number;
  total?: number;
  by_unit?: Record<string, number>;
  notes?: string[];
}

export interface TwinPoint {
  element_id: string;
  point: string;
  deviation_mm: { dx: number; dy: number; dz: number; planar: number; total: number };
  severity: "sesuai" | "perhatian" | "menyimpang" | string;
}

export interface TwinAsBuilt {
  points: TwinPoint[];
  count: number;
  by_severity: Record<string, number>;
  worst: TwinPoint | null;
  max_deviation_mm?: number;
  notes?: string[];
}

// ---------- ekspor DXF ----------
export interface DxfSummary {
  entity_count: number;
  by_type: Record<string, number>;
  by_layer: Record<string, number>;
  bytes: number;
  format: string;
  notes: string[];
}

// ---------- impor IFC ----------
export interface IfcStorey {
  name: string;
  elevation_m: number;
}

export interface IfcSummary {
  schema: string;
  entity_count: number;
  length_unit: string;
  length_scale: number;
  storeys: IfcStorey[];
  walls: number;
  slabs: number;
  roofs: number;
  openings: number;
  skipped: Record<string, number>;
  unit_note: string;
}

export interface IfcTakeoffLevel {
  wall_volume_m3: number;
  wall_net_area_m2: number;
  slab_volume_m3: number;
  slab_area_m2: number;
  roof_area_m2: number;
  doors: number;
  windows: number;
}

export type IfcInclude = "summary" | "takeoff" | "plan" | "clash";

export interface IfcImportResult {
  ok: boolean;
  import?: IfcSummary;
  takeoff?: { by_level: Record<string, IfcTakeoffLevel>; by_material?: Record<string, unknown>; total?: unknown };
  plan?: Record<string, unknown>;
  level?: string;
  note: string;
}
/**
 * Typed API client + shared domain types for the workstation.
 *
 * All numbers shown in the UI originate from these endpoints - nothing is
 * invented client-side. Types mirror the FastAPI schema in packages/api.
 */

export const API = ""; // same-origin: dev server proxies /api to the FastAPI service

// ---------- structural ----------
export interface Node {
  id: string;
  x: number; y: number; z: number;
  restraint: boolean[];
  prescribed?: Record<string, number>;
  metadata?: Record<string, unknown>;
}

export type MemberType = "frame2d" | "truss2d" | "frame3d" | "truss3d";

export interface Member {
  id: string;
  ni: string;
  nj: string;
  material_id: string;
  section_id: string;
  type: MemberType;
  metadata?: Record<string, unknown>;
}

export interface Material {
  id: string;
  name: string;
  E: number;
  nu: number;
  G?: number | null;
  rho: number;
  fy?: number | null;
  fu?: number | null;
  kind: string;
}

export interface Section {
  id: string;
  name: string;
  A: number;
  Iz: number;
  Iy?: number;
  J?: number;
  rz?: number;
  ry?: number;
  weight_per_m?: number;
  source?: string;
  verified?: boolean;
}

export interface NodalLoad {
  node_id: string;
  fx?: number; fy?: number; fz?: number;
  mx?: number; my?: number; mz?: number;
  case: string;
}

export type MemberLoad =
  | { member_id: string; type: "UDL"; w: number; case: string; direction?: string }
  | { member_id: string; type: "POINT"; p: number; a: number; case: string; direction?: string };

export interface StructuralModel {
  id: string;
  name: string;
  dimension: "2D" | "3D";
  units: Record<string, string>;
  notes?: string;
  nodes: Node[];
  members: Member[];
  materials: Material[];
  sections: Section[];
  nodal_loads: NodalLoad[];
  member_loads: MemberLoad[];
}

export interface MemberForce {
  axial_i: number; shear_y_i: number; moment_z_i: number;
  axial_j: number; shear_y_j: number; moment_z_j: number;
  shear_z_i?: number; torsion_i?: number; moment_y_i?: number;
  shear_z_j?: number; torsion_j?: number; moment_y_j?: number;
  length: number;
}

export interface AnalysisResult {
  method: string;
  dimension: string;
  solver_status: string;
  dof_count: number;
  displacements: Record<string, number[]>;
  reactions: Record<string, number[]>;
  member_forces: Record<string, MemberForce>;
  max_displacement: number;
  notes: string;
  frequencies_hz: number[];
  mode_shapes: Record<string, number[]>;
  metadata?: Record<string, unknown>;
}

export interface DemoResult extends AnalysisResult {
  model: StructuralModel;
  meta: DemoMeta;
  traceability?: Traceability;
}

export interface Traceability {
  method: string;
  dimension: string;
  solver_status: string;
  warning: string | null;
  note: string;
}

export interface DemoMeta {
  id: string;
  title: string;
  domain: string;
  runnable: boolean;
  dimension: string;
  synthetic: boolean;
}

// ---------- terrain / geotech ----------
export interface TerrainStats { min: number; max: number; mean: number; range: number }
export interface Earthwork { cut: number; fill: number; net: number; cell_area: number }

export interface RoadEarthworkDemo {
  type: "road_earthwork";
  synthetic: true;
  existing_stats: TerrainStats;
  design_stats: TerrainStats;
  earthwork: Earthwork;
  status: string;
  notes: string;
}

export interface RetainingWallDemo {
  type: "retaining_wall";
  synthetic: true;
  H: number; gamma: number; phi_deg: number; beta_deg: number;
  Ka_horizontal: number; Pa_per_m_horizontal: number;
  Ka_sloped: number; Pa_per_m_sloped: number;
  status: string;
  notes: string;
}

// ---------- sections ----------
export interface SteelSection {
  name: string; shape: string;
  A_mm2: number; Iz_mm4: number; Iy_mm4: number; J_mm4: number;
  Sz_mm3: number; Sy_mm3: number; rz_mm: number; ry_mm: number;
  weight_kg_m: number; verified: boolean; note: string;
  /** Dimensi nominal: d, bf, tw, tf (profil I) atau a/b/t (profil lain). */
  dims: Record<string, number>;
}

// ---------- standards ----------
export interface Standard {
  code: string; title: string; edition: string; effective_date: string;
  domain: string; modules: string[]; reference_clauses: string;
  validation_status: string; notes: string;
}

// ---------- benchmarks ----------
export interface BenchmarkItem {
  name: string; passed: boolean; computed: number; expected: number;
  rel_error: number; tolerance: number; detail: string;
}
export interface BenchmarkReport {
  all_passed: boolean;
  count: number;
  passed: number;
  results: BenchmarkItem[];
}

// ---------- projects ----------
export interface ProjectSummary {
  id: string; name: string; owner: string; dimension: string;
  version: number; created_at?: string; updated_at?: string;
}
export interface ProjectFull extends ProjectSummary {
  data: Record<string, unknown>;
}

// ---------- helpers ----------

// ---------- impor desain lantai: DXF → 3D → BOQ → RAB (#31) ----------
export interface DesignUnit {
  name: string; per_mm: number; source: string; raw: number | null;
}

export interface DesignSpace {
  name: string; named: boolean; area_m2: number; perimeter_m: number;
  centroid_m: [number, number]; vertex_count: number;
}

export interface DesignUnresolvedWall {
  layer: string; start: [number, number]; end: [number, number];
  length_mm?: number; reason: string;
}

export interface DesignOpenChain {
  start: [number, number]; end: [number, number];
  segments: number; gap: number;
}

export interface DesignBoqLine {
  code: string; description: string; unit: string;
  quantity: number; basis: string;
}

export interface DesignBoq {
  wall_length_m: number; wall_volume_m3: number; slab_area_m2: number;
  wall_height_m: number; lines: DesignBoqLine[];
  /** Volume dinding sebelum bukaan dipotong (untuk menunjukkan selisihnya). */
  wall_volume_gross_m3?: number;
  opening_area_m2?: number;
  openings_counted?: number;
  openings_uncounted?: number;
  skipped_walls: { reason?: string; length_mm?: number; layer?: string }[];
  space_count: number; rule: string;
}

export interface DwgStatus {
  ok: boolean; available: boolean; reader: string; detail?: string;
}

export interface DesignOpening {
  wall_index: number; kind: "door" | "window"; block: string;
  offset_mm: number; width_mm: number; height_mm: number;
  distance_to_wall_mm: number;
}
export interface DesignRoof {
  width_mm: number; length_mm: number; pitch_deg: number;
  overhang_mm: number; kind: string;
  plan_area_m2: number; slope_area_m2: number; basis: string;
}
export interface DesignStair {
  risers: number; riser_height_mm: number; tread_depth_mm: number;
  total_run_mm: number; width_mm: number; volume_m3: number;
  comfortable: boolean; source_text: string;
}
export interface DesignRebar {
  diameter_mm: number; spacing_mm: number; directions: number;
  area_m2: number; kg_per_m2: number; total_kg: number;
  formula: string; lap_factor: number;
}
export interface DesignAnalyseResult {
  ok: boolean;
  units: DesignUnit;
  spaces: DesignSpace[];
  walls: number;
  walls_without_thickness: DesignUnresolvedWall[];
  thickness_hint_mm: number | null;
  open_chains: DesignOpenChain[];
  skipped_entities: string[];
  /** Bukaan yang berhasil ditempatkan & diukur (dipotong dari luas dinding). */
  openings?: DesignOpening[];
  /** Bukaan yang tidak dapat ditempatkan/diukur — dilaporkan, tidak dipaksa. */
  openings_unplaced?: { block: string; reason: string }[];
  roof?: DesignRoof | null;
  stair?: DesignStair | null;
  rebar?: DesignRebar | null;
  rebar_spec?: Record<string, unknown> | null;
  stats: Record<string, unknown>;
  boq: DesignBoq;
  note: string;
}

export interface DesignWall3D {
  name: string; level: string; start: [number, number]; end: [number, number];
  thickness_mm: number; height_mm: number; length_m: number; material: string;
}
export interface DesignSlab3D {
  name: string; level: string; polygon: [number, number][];
  thickness_mm: number; area_m2: number;
}
export interface DesignModel3D {
  ok: boolean; level: string;
  walls: DesignWall3D[]; slabs: DesignSlab3D[];
  spaces: { name: string; area_m2: number; named: boolean }[];
  bounds_mm: { min_x: number; max_x: number; min_y: number; max_y: number; height: number };
  note: string;
}

export interface DesignRabResult {
  ok: boolean;
  rows: { code: string; name: string; unit: string; volume: number;
          hsp: number; amount: number; ahsp_code: string }[];
  subtotal: number; overhead_pct: number; overhead: number;
  ppn_pct: number; ppn: number; grand_total: number;
  matched: { boq_code: string; ahsp_code: string; quantity: number; unit: string }[];
  unmapped: { boq_code: string; quantity: number; unit: string; reason: string }[];
  boq: DesignBoq;
  slab_thickness_m: number;
  warnings: string[];
  rule: string;
}

/** Galat HTTP yang membawa data tambahan dari server (mis. usulan satuan). */
export class HttpError extends Error {
  status: number;
  hint: Record<string, unknown> | null;
  constructor(status: number, message: string, hint: Record<string, unknown> | null) {
    super(`${status} ${message}`);
    this.name = "HttpError";
    this.status = status;
    this.hint = hint;
  }
}

async function j<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.text();
    // FastAPI redirects POST /api/projects -> /api/projects/ with a 307. Follow it
    // explicitly for non-GET verbs so the client is robust either way.
    let msg = body;
    let hint: Record<string, unknown> | null = null;
    try {
      const parsed = JSON.parse(body);
      msg = parsed.detail ?? body;
      // `hint` tidak wajib ada; bila ada ia menjelaskan langkah berikutnya.
      hint = (parsed.hint as Record<string, unknown>) ?? null;
    } catch { /* keep raw */ }
    throw new HttpError(res.status, String(msg), hint);
  }
  return (await res.json()) as T;
}

const JSON_HEADERS = { "Content-Type": "application/json" };

export interface AlignmentCurveLeg {
  at: [number, number];
  azimuth_in: number;
  azimuth_out: number;
  deflection_deg: number;
  side: string;
}

export interface RoadCheck {
  name: string;
  clause: string;
  demand: number;
  capacity: number;
  unit: string;
  ratio: number;
  ok: boolean;
  detail: string;
}

export interface RoadAlignment {
  horizontal: {
    points: number[][];
    legs: { from: number[]; to: number[]; length: number; azimuth_deg: number }[];
    curves: AlignmentCurveLeg[];
    total_length: number;
    chord: number;
    note: string;
  };
  design_curve: {
    type: string; radius: number; delta_deg: number;
    tangent: number; length_curve: number; length_total: number;
    external?: number; spiral_length?: number; length_circle?: number;
  };
  superelevation: { e_required: number; e_used: number; limited_by_e_max: boolean };
  min_radius: { radius_min: number; friction: number };
  sight_distance: { ssd: number; ssd_computed: number; ssd_table: number; governed_by: string };
  vertical: {
    type: string; A: number; K: number | null; length: number;
    satisfied_by_grades: boolean; length_raw: number; equation: string; note: string;
  } | null;
  checks: RoadCheck[];
  summary: { ok: boolean };
  notes: string[];
}

export const api = {
  health: () => fetch(`${API}/api/health`).then(j<{ status: string }>),

  benchmarks: () => fetch(`${API}/api/benchmark/`).then(j<BenchmarkReport>),

  demos: () => fetch(`${API}/api/demo/`).then(j<DemoMeta[]>),
  demo: (id: string) => fetch(`${API}/api/demo/${id}`).then(j<StructuralModel | RoadEarthworkDemo | RetainingWallDemo>),
  analyzeDemo: (id: string) =>
    fetch(`${API}/api/demo/${id}/analyze`, { method: "POST" }).then(j<DemoResult>),

  analyze: (model: StructuralModel, opts: { modal?: boolean; num_modes?: number; include_self_weight?: boolean } = {}) =>
    fetch(`${API}/api/analysis/run`, {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify({
        model,
        modal: opts.modal ?? false,
        num_modes: opts.num_modes ?? 4,
        include_self_weight: opts.include_self_weight ?? false,
      }),
    }).then(j<AnalysisResult>),

  sections: () => fetch(`${API}/api/sections/library`).then(j<SteelSection[]>),
  computeSection: (payload: Record<string, unknown>) =>
    fetch(`${API}/api/sections/compute`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(payload) }).then(j<SteelSection>),

  standards: () => fetch(`${API}/api/standards/`).then(j<Standard[]>),

  priceMasterDemo: () => fetch(`${API}/api/price/master/demo`).then(j<unknown>),

  /** Riwayat versi master harga organisasi. Butuh header identitas. */
  priceVersions: (identity: Record<string, string>) =>
    fetch(`${API}/api/price/versions`, { headers: identity }).then(j<unknown>),

  priceVersion: (identity: Record<string, string>, version: number) =>
    fetch(`${API}/api/price/versions/${version}`, { headers: identity }).then(j<unknown>),

  /** Simpan versi baru. Server menolak versi tanpa perubahan nyata. */
  priceVersionSave: (identity: Record<string, string>, master: unknown, note: string) =>
    fetch(`${API}/api/price/versions`, {
      method: "POST",
      headers: { ...JSON_HEADERS, ...identity },
      body: JSON.stringify({ master, note }),
    }).then(j<unknown>),

  priceVersionsDiff: (identity: Record<string, string>, from: number, to: number) =>
    fetch(`${API}/api/price/versions/diff?from=${from}&to=${to}`, { headers: identity })
      .then(j<unknown>),

  priceVersionsSummary: (identity: Record<string, string>) =>
    fetch(`${API}/api/price/versions/summary`, { headers: identity }).then(j<unknown>),

  priceMasterValidate: (body: unknown) =>
    fetch(`${API}/api/price/master/validate`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<unknown>),

  priceAhspDemo: () => fetch(`${API}/api/price/ahsp/demo`).then(j<unknown>),

  /**
   * RAB dari master + AHSP CONTOH milik server.
   *
   * Definisi AHSP dan harga diambil dari server setiap kali, tidak disalin ke
   * bundel JS: menyalin angka contoh ke klien berarti dua sumber kebenaran yang
   * bisa berbeda diam-diam — persis bug yang harus dihindari pada data harga.
   */
  priceRabDemo: async (volumes: Record<string, number>, ppn: number) => {
    const demo = await fetch(`${API}/api/price/ahsp/demo`).then(j<unknown>) as {
      items: unknown[]; master: Record<string, unknown>;
    };
    return fetch(`${API}/api/price/rab`, {
      method: "POST", headers: JSON_HEADERS,
      body: JSON.stringify({
        master: {
          materials: demo.master.materials, wages: demo.master.wages,
          tools: demo.master.tools, transports: demo.master.transports,
        },
        items: demo.items,
        volumes,
        wbs: Object.fromEntries((demo.items as { code: string }[]).map((it, i) => [it.code, `3.${i + 1}`])),
        ppn_pct: ppn,
        as_of: new Date().toISOString().slice(0, 10),
      }),
    }).then(j<unknown>);
  },

  roadAlignment: (body: {
    points: string; radius: number; speed_kmh: number;
    e_max?: number; g1_pct?: number; g2_pct?: number;
  }) =>
    fetch(`${API}/api/road/alignment`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<RoadAlignment>),

  earthwork: (existing: unknown, design: unknown) =>
    fetch(`${API}/api/terrain/earthwork`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify({ existing, design }) })
      .then(j<{ earthwork: Earthwork; existing_stats: TerrainStats; design_stats: TerrainStats; note: string }>),

  geotechLateral: <T,>(body: Record<string, number>) =>
    fetch(`${API}/api/geotech/lateral`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  geotechSlope: <T,>(body: Record<string, number>) =>
    fetch(`${API}/api/geotech/slope`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  geotechBearing: (body: Record<string, number>) =>
    fetch(`${API}/api/geotech/bearing`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<Record<string, unknown>>),
  geotechPileGroup: <T,>(body: Record<string, number>) =>
    fetch(`${API}/api/geotech/pile-group`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  geotechPile: (body: Record<string, number>) =>
    fetch(`${API}/api/geotech/pile`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<Record<string, unknown>>),
  hydraulicsCapacity: (body: Record<string, number | string>) =>
    fetch(`${API}/api/hydraulics/capacity`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<Record<string, unknown>>),

  designSteel: (body: Record<string, number>) =>
    fetch(`${API}/api/design/steel`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<Record<string, unknown>>),
  // ---- pengadaan (#33) ----
  procurementEvaluate: <T,>(body: unknown) =>
    fetch(`${API}/api/procurement/evaluate`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  procurementPo: <T,>(body: unknown) =>
    fetch(`${API}/api/procurement/po`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  procurementReconcile: <T,>(body: unknown) =>
    fetch(`${API}/api/procurement/reconcile`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  procurementPayment: <T,>(body: unknown) =>
    fetch(`${API}/api/procurement/payment`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  procurementCashflow: <T,>(body: unknown) =>
    fetch(`${API}/api/procurement/cashflow`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  // Geser pons pelat (SNI 2847:2019 22.6). `demand` dalam kN; rute -> N.
  designPunching: (body: Record<string, number>) =>
    fetch(`${API}/api/design/punching`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<Record<string, unknown>>),
  designConcrete: (body: Record<string, number>) =>
    fetch(`${API}/api/design/concrete`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<Record<string, unknown>>),
  // Agen modul: membaca keluaran mesin, menyusun temuan/saran/laporan.
  // Tidak menghitung ulang — angka wajib berasal dari `engine` yang dikirim.
  agentRun: <T,>(key: string, body: { engine: unknown; inputs?: Record<string, unknown> }) =>
    fetch(`${API}/api/agents/${key}/run`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  agents: () => fetch(`${API}/api/agents/`).then(j<{ agents: { key: string; title: string; role: string; standards: string[] }[]; count: number }>),
  // Homografi lokal->global dari titik kontrol MILIK PENGGUNA (minimal 4).
  arRegister: <T,>(body: { control_points: { name: string; local: [number, number];
                                            global: [number, number] }[] }) =>
    fetch(`${API}/api/ar/register`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  arDemoRegistration: <T,>() => fetch(`${API}/api/ar/demo/registration`).then(j<T>),

  // Rencana terbang dari luas area & kamera MILIK PENGGUNA.
  flightPlan: <T,>(body: { area_width_m: number; area_length_m: number; altitude_m: number;
                           camera_hfov_deg: number; overlap_percent?: number; sidelap_percent?: number }) =>
    fetch(`${API}/api/pointcloud/flight-plan`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  pointcloudDemo: <T,>() => fetch(`${API}/api/pointcloud/demo/quality`).then(j<T>),
  // Tinjauan kopilot atas model MILIK PENGGUNA: solver dijalankan server.
  copilotReview: <T,>(body: { model: unknown; drift_limit?: number }) =>
    fetch(`${API}/api/copilot/review`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  copilotDemo: <T,>() => fetch(`${API}/api/copilot/demo`).then(j<T>),

  seismicSpectrum: <T,>(sds: number, sd1: number, tl = 4.0, points = 40) =>
    fetch(`${API}/api/seismic/spectrum?sds=${sds}&sd1=${sd1}&tl=${tl}&points=${points}`).then(j<T>),
  seismicBaseShearStatic: <T,>(body: Record<string, number>) =>
    fetch(`${API}/api/seismic/base-shear-static`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  seismicModalDemo: <T,>(sds: number, sd1: number, tl = 4.0, modes = 6) =>
    fetch(`${API}/api/seismic/demo/modal?sds=${sds}&sd1=${sd1}&tl=${tl}&modes=${modes}`).then(j<T>),

  // ---- mutu (#25), K3 (#26), jadwal 4D (#19), fabrikasi (#18), biaya (#24), twin (#20) ----
  qualityInspection: () => fetch(`${API}/api/quality/inspection`).then(j<QcSummary>),
  hseHazards: () => fetch(`${API}/api/hse/hazards`).then(j<HazardRegister>),
  // CPM dari aktivitas MILIK PENGGUNA (id, durasi, pendahulu, sumber daya).
  scheduleCompute: <T,>(body: {
    activities: { id: string; name?: string; duration: number;
                  predecessors?: [string, string, number][];
                  resources?: Record<string, number>; cost?: number }[];
    project_start?: number;
  }) => fetch(`${API}/api/schedule/compute`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
    .then(j<T>),
  scheduleDemo: () => fetch(`${API}/api/schedule/demo`).then(j<ScheduleResult>),
  scheduleSCurve: () => fetch(`${API}/api/schedule/demo/s-curve`).then(j<SCurve>),
  scheduleResources: () => fetch(`${API}/api/schedule/demo/resources`).then(j<ResourceHistogram>),
  bbsDemo: () => fetch(`${API}/api/fabrication/demo/bbs`).then(j<Bbs>),
  cutStock: (demands: number[], stock_length: number, kerf = 0) =>
    fetch(`${API}/api/fabrication/cut`, {
      method: "POST", headers: JSON_HEADERS,
      body: JSON.stringify({ demands, stock_length, kerf }),
    }).then(j<CutResult>),
  priceBook: () => fetch(`${API}/api/cost/demo/price-book`).then(j<PriceBook>),
  // BOQ dari harga & volume MILIK PENGGUNA. Server menolak harga tanpa
  // sumber/tanggal, jadi layar tidak bisa diam-diam memakai harga contoh.
  // Earned value: progres dalam PERSEN 0..100, biaya dalam rupiah.
  costEarnedValue: <T,>(body: { bac: number; planned_progress: number;
                               actual_progress: number; actual_cost: number }) =>
    fetch(`${API}/api/cost/earned-value`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  costBq: <T,>(body: {
    prices: { code: string; description: string; unit: string; unit_price: number; source: string; effective_date: string }[];
    lines: { code: string; description: string; unit: string; quantity: number; price_code: string }[];
    overhead_percent?: number; tax_percent?: number;
  }) => fetch(`${API}/api/cost/bq`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
    .then(j<T>),
  bqDemo: () => fetch(`${API}/api/cost/demo/bq`).then(j<Bq>),
  // As-built dari titik survei MILIK PENGGUNA, bukan deviasi contoh.
  twinAsBuilt: <T,>(body: {
    points: { element_id: string; design: [number, number, number];
              as_built: [number, number, number]; point_label?: string }[];
    tolerance?: number; warning_factor?: number;
  }) => fetch(`${API}/api/twin/as-built`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
    .then(j<T>),
  twinDemo: () => fetch(`${API}/api/twin/demo/as-built`).then(j<TwinAsBuilt>),

  // ---- ekspor DXF (#5 CAD 2D) ----
  dxfSummary: () => fetch(`${API}/api/cad2d/demo/dxf/summary`).then(j<DxfSummary>),
  /** URL unduhan langsung — dipakai sebagai href tombol, bukan fetch. */
  dxfDownloadUrl: () => `${API}/api/cad2d/demo/dxf`,


  // ---- impor desain lantai (#31) ----
  /** URL unduhan contoh DXF (dipakai sebagai href, bukan fetch). */
  designSampleUrl: () => `${API}/api/design/dxf/sample`,

  designAnalyse: (body: Record<string, unknown>) =>
    fetch(`${API}/api/design/dxf/analyse`, {
      method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body),
    }).then(j<DesignAnalyseResult>),

  designModel3d: (body: Record<string, unknown>) =>
    fetch(`${API}/api/design/dxf/model3d`, {
      method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body),
    }).then(j<DesignModel3D>),

  designRab: (body: Record<string, unknown>) =>
    fetch(`${API}/api/design/dxf/rab`, {
      method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body),
    }).then(j<DesignRabResult>),

  // ---- impor DWG: fungsi serverless terpisah (ezdwg) ----
  /**
   * DWG dikirim sebagai base64 untuk berkas kecil. Berkas besar diunggah
   * lebih dulu lewat designUpload lalu dikirim sebagai `path` — server tidak
   * pernah menyimpan berkas yang tidak dipakai.
   */
  dwgStatus: () => fetch(`${API}/api/design/dwg/status`).then(j<DwgStatus>),
  dwgAnalyse: (body: Record<string, unknown>) =>
    fetch(`${API}/api/design/dwg/analyse`, {
      method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body),
    }).then(j<DesignAnalyseResult>),
  dwgModel3d: (body: Record<string, unknown>) =>
    fetch(`${API}/api/design/dwg/model3d`, {
      method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body),
    }).then(j<DesignModel3D>),
  dwgRab: (body: Record<string, unknown>) =>
    fetch(`${API}/api/design/dwg/rab`, {
      method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body),
    }).then(j<DesignRabResult>),
  /** Jalur unggah berkas desain besar (Storage) — dipakai DWG > ~4 MB. */
  designUpload: (body: Record<string, unknown>) =>
    fetch(`${API}/api/design/upload`, {
      method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body),
    }).then(j<{ path: string; sha256: string; bytes: number; format: string }>),

  // ---- impor IFC (#7 BIM) ----
  ifcDemoSummary: () => fetch(`${API}/api/bim/demo/ifc/summary`).then(j<IfcSummary>),
  ifcImport: (ifcText: string, include: IfcInclude[] = ["summary", "takeoff"]) =>
    fetch(`${API}/api/bim/import/ifc`, {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify({ ifc: ifcText, include }),
    }).then(j<IfcImportResult>),

  surveyBoundary: <T,>(body: Record<string, unknown>) =>
    fetch(`${API}/api/survey/boundary`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  dtm: <T,>(body: Record<string, unknown>) =>
    fetch(`${API}/api/terrain/dtm`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) })
      .then(j<T>),
  epmIdentity: <T,>() => fetch(`${API}/api/epm/identity`).then(j<T>),
  epmRoles: <T,>() => fetch(`${API}/api/epm/roles`).then(j<T>),
  epmMembers: <T,>() => fetch(`${API}/api/epm/members`).then(j<T>),
  epmAudit: <T,>(limit = 50) => fetch(`${API}/api/epm/audit?limit=${limit}`).then(j<T[]>),
  epmTenantAudit: <T,>(projectId: string) =>
    fetch(`${API}/api/epm/tenant-audit?project_id=${encodeURIComponent(projectId)}`).then(j<T>),
  projectVersions: <T,>(pid: string) =>
    fetch(`${API}/api/projects/${encodeURIComponent(pid)}/versions`).then(j<T[]>),
  projects: () => fetch(`${API}/api/projects/`).then(j<ProjectSummary[]>),
  project: (id: string) => fetch(`${API}/api/projects/${id}`).then(j<ProjectFull>),
  createProject: (body: { name: string; dimension: string; data: Record<string, unknown>; owner?: string }) =>
    fetch(`${API}/api/projects/`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) }).then(j<ProjectSummary>),
  updateProject: (id: string, body: { name?: string; data: Record<string, unknown> }) =>
    fetch(`${API}/api/projects/${id}`, { method: "PUT", headers: JSON_HEADERS, body: JSON.stringify(body) }).then(j<ProjectSummary>),
  saveVersion: (id: string, body: { name: string; dimension: string; data: Record<string, unknown> }) =>
    fetch(`${API}/api/projects/${id}/version`, { method: "POST", headers: JSON_HEADERS, body: JSON.stringify(body) }).then(j<ProjectSummary>),
  deleteProject: (id: string) => fetch(`${API}/api/projects/${id}`, { method: "DELETE" }).then(j<{ deleted: string }>),
};
