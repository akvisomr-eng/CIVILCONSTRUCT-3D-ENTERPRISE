/**
 * Perhitungan turunan yang dipakai jadwal BIM / BOQ / laporan.
 *
 * PENTING: semua nilai berasal dari geometri & material model yang sebenarnya.
 * Tidak ada harga satuan atau volume yang dikarang.
 */
import type { Section, StructuralModel } from "./api";

export interface MemberQuantity {
  id: string;
  ni: string;
  nj: string;
  type: string;
  sectionId: string;
  materialId: string;
  materialKind: string;
  length: number;      // m
  area: number;        // m^2
  volume: number;      // m^3
  density: number;     // kg/m^3
  mass: number;        // kg
  weight: number;      // N
  grade: string;       // mis. "C25" / "S355" / "BJTD 420"
}

export function memberLength(m: StructuralModel, memberId: string): number {
  const mem = m.members.find((x) => x.id === memberId);
  if (!mem) return 0;
  const a = m.nodes.find((n) => n.id === mem.ni);
  const b = m.nodes.find((n) => n.id === mem.nj);
  if (!a || !b) return 0;
  return Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z);
}

export const GRAVITY = 9.80665; // m/s^2 (percepatan gravitasi standar)

export function memberQuantities(m: StructuralModel): MemberQuantity[] {
  const nodeById = new Map(m.nodes.map((n) => [n.id, n]));
  const secById = new Map(m.sections.map((s) => [s.id, s]));
  const matById = new Map(m.materials.map((x) => [x.id, x]));

  return m.members.map((mem) => {
    const a = nodeById.get(mem.ni);
    const b = nodeById.get(mem.nj);
    const sec: Section | undefined = secById.get(mem.section_id);
    const mat = matById.get(mem.material_id);
    const L = a && b ? Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z) : 0;
    const A = sec?.A ?? 0;
    const rho = mat?.rho ?? 0;
    const volume = A * L;
    const mass = volume * rho;
    const grade =
      mat?.kind === "concrete" ? (mat.id.includes("C") ? mat.id : "Beton") :
      mat?.kind === "steel" ? (mat.id.includes("S") ? mat.id : "Baja") :
      mat?.name ?? "-";
    return {
      id: mem.id, ni: mem.ni, nj: mem.nj, type: mem.type,
      sectionId: mem.section_id, materialId: mem.material_id,
      materialKind: mat?.kind ?? "-",
      length: L, area: A, volume, density: rho, mass,
      weight: mass * GRAVITY, grade,
    };
  });
}

export interface SectionSchedule {
  sectionId: string;
  materialId: string;
  kind: string;
  area: number;
  totalLength: number;
  volume: number;
  mass: number;
  weight: number;
  count: number;
}

export function sectionSchedule(q: MemberQuantity[]): SectionSchedule[] {
  const map = new Map<string, SectionSchedule>();
  for (const r of q) {
    const key = `${r.sectionId}||${r.materialId}`;
    const cur = map.get(key) ?? {
      sectionId: r.sectionId, materialId: r.materialId, kind: r.materialKind,
      area: r.area, totalLength: 0, volume: 0, mass: 0, weight: 0, count: 0,
    };
    cur.totalLength += r.length;
    cur.volume += r.volume;
    cur.mass += r.mass;
    cur.weight += r.weight;
    cur.count += 1;
    map.set(key, cur);
  }
  return Array.from(map.values()).sort((a, b) => b.mass - a.mass);
}

export interface ModelTotals {
  members: number;
  nodes: number;
  totalLength: number;
  volume: number;
  mass: number;
  weight: number;
  concreteVolume: number;
  steelMass: number;
  height: number;
}

export function modelTotals(m: StructuralModel, q: MemberQuantity[]): ModelTotals {
  const t = q.reduce(
    (acc, r) => {
      acc.volume += r.volume;
      acc.mass += r.mass;
      acc.weight += r.weight;
      acc.totalLength += r.length;
      if (r.materialKind === "concrete") acc.concreteVolume += r.volume;
      if (r.materialKind === "steel") acc.steelMass += r.mass;
      return acc;
    },
    { volume: 0, mass: 0, weight: 0, totalLength: 0, concreteVolume: 0, steelMass: 0 },
  );
  return {
    members: m.members.length,
    nodes: m.nodes.length,
    height: Math.max(...m.nodes.map((n) => n.y), 0),
    ...t,
  };
}

/** Format angka gaya Indonesia: titik ribuan, koma desimal. */
export function fmtID(v: number | undefined | null, digits = 2): string {
  if (v === undefined || v === null || Number.isNaN(v)) return "-";
  const a = Math.abs(v);
  if (a !== 0 && (a < 1e-3 || a >= 1e7)) {
    return v.toExponential(2).replace(".", ",");
  }
  const s = v.toFixed(digits);
  const [int, dec] = s.split(".");
  const intFmt = int.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return dec !== undefined ? `${intFmt},${dec}` : intFmt;
}

/** Format berat/volume dengan satuan. */
export function fmtQty(v: number, unit: string, digits = 2): string {
  return `${fmtID(v, digits)} ${unit}`;
}

/** Tanggal lokal Indonesia (dd/mm/yyyy). */
export function todayID(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()}`;
}

export function nowID(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${todayID()} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
