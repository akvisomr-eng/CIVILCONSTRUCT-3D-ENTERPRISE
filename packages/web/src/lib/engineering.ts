/**
 * Engineering helpers used by the viewport and result panels.
 *
 * IMPORTANT: nothing here creates a result. These functions only *post-process*
 * end forces that a real solver run returned, to draw N/V/M diagrams and derive
 * utility measures (extents, drift). The diagram ordinates are computed from the
 * solved end forces + statics, and are labelled as such in the UI.
 */
import type { DemoResult, MemberForce, StructuralModel } from "./api";

export const fmt = (v: number | undefined | null, digits = 3): string => {
  if (v === undefined || v === null || Number.isNaN(v)) return "-";
  const a = Math.abs(v);
  if (a !== 0 && (a < 1e-3 || a >= 1e6)) return v.toExponential(2);
  return v.toFixed(digits);
};

/** Force in N -> kN string, small values keep N. */
export const fmtForce = (n: number | undefined | null): string => {
  if (n === undefined || n === null || Number.isNaN(n)) return "-";
  if (Math.abs(n) >= 1000) return `${(n / 1000).toFixed(2)} kN`;
  return `${n.toFixed(1)} N`;
};

export const fmtLength = (m: number | undefined | null): string =>
  m === undefined || m === null || Number.isNaN(m) ? "-" : `${m.toFixed(4)} m`;

export const fmtHz = (f: number | undefined | null): string =>
  f === undefined || f === null || Number.isNaN(f) ? "-" : `${f.toFixed(3)} Hz`;

export interface Point2 { x: number; y: number }

/**
 * Draw an N/V/M sample set for a 2D frame member from its solved end forces.
 * Convention (solver): forces are reported in element local axes at i and j.
 * We build the diagrams from equilibrium of the member under its end forces,
 * sampling along the (straight) member. This is a diagram reconstruction from
 * real solved values, not a new analysis.
 */
export function memberDiagram(
  f: MemberForce,
  quantity: "N" | "V" | "M",
  samples = 21,
): { s: number; value: number }[] {
  const L = f.length || 1;
  const out: { s: number; value: number }[] = [];

  // N: constant between ends unless axial distributed load (not supported here).
  // V: linear between end shears.
  // M: cubic/linear between end moments + shear contribution.
  for (let k = 0; k < samples; k++) {
    const xi = k / (samples - 1);
    const s = xi * L;
    let value = 0;
    if (quantity === "N") {
      value = f.axial_i + (f.axial_j - f.axial_i) * xi;
    } else if (quantity === "V") {
      value = f.shear_y_i + (f.shear_y_j - f.shear_y_i) * xi;
    } else {
      // M(s) = M_i + integral of shear: linear interpolation of shear gives
      // M(s) = M_i + V_i*s + (V_j - V_i)*s^2/(2L)  (sign per solver convention)
      value = f.moment_z_i + f.shear_y_i * s + ((f.shear_y_j - f.shear_y_i) * s * s) / (2 * L);
    }
    out.push({ s, value });
  }
  return out;
}

export function peakAbs(points: { value: number }[]): number {
  return points.reduce((m, p) => Math.max(m, Math.abs(p.value)), 0);
}

export function maxAbs(values: number[]): number {
  return values.reduce((m, v) => Math.max(m, Math.abs(v)), 0);
}

export function extents(model: StructuralModel): { min: Point2; max: Point2; size: Point2; center: Point2 } {
  const xs = model.nodes.map((n) => n.x);
  const ys = model.nodes.map((n) => n.y);
  const min = { x: Math.min(...xs, 0), y: Math.min(...ys, 0) };
  const max = { x: Math.max(...xs, 1), y: Math.max(...ys, 1) };
  const size = { x: max.x - min.x || 1, y: max.y - min.y || 1 };
  const center = { x: (min.x + max.x) / 2, y: (min.y + max.y) / 2 };
  return { min, max, size, center };
}

/** True when a demo id refers to a structural model we can feed the solver. */
export function isStructuralModel(d: unknown): d is StructuralModel {
  return !!d && typeof d === "object" && Array.isArray((d as StructuralModel).nodes) && Array.isArray((d as StructuralModel).members);
}

/** Structured result summary for the result panel (all values from solver output). */
export function summarize(res: DemoResult | null, model: StructuralModel | null) {
  if (!res) return null;
  const nodes = model?.nodes ?? [];
  const nodeById = new Map(nodes.map((n) => [n.id, n]));
  const moving = Object.entries(res.displacements ?? {})
    .map(([id, d]) => ({
      id,
      ux: d[0] ?? 0,
      uy: d[1] ?? 0,
      rz: d[2] ?? 0,
      total: Math.hypot(d[0] ?? 0, d[1] ?? 0),
      at: nodeById.get(id),
    }))
    .sort((a, b) => b.total - a.total);

  const forces = Object.entries(res.member_forces ?? {});
  const results = forces.map(([id, f]) => {
    const m = model?.members.find((mm) => mm.id === id);
    return {
      id,
      ni: m?.ni,
      nj: m?.nj,
      section: m?.section_id,
      axial: Math.abs(f.axial_i),
      shear: Math.max(Math.abs(f.shear_y_i), Math.abs(f.shear_y_j)),
      moment: Math.max(Math.abs(f.moment_z_i), Math.abs(f.moment_z_j)),
      length: f.length,
      force: f,
    };
  });

  const reactions = Object.entries(res.reactions ?? {}).map(([id, r]) => ({
    id, rx: r[0] ?? 0, ry: r[1] ?? 0, rz: r[2] ?? 0,
    at: nodeById.get(id),
  }));

  return { moving, forces: results, reactions, maxDisp: res.max_displacement };
}
