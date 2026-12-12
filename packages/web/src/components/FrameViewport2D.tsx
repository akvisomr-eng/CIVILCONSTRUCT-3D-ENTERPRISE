/**
 * 2D engineering viewport (SVG).
 *
 * Draws the structural model to scale with supports, members, loads and - when a
 * real solver result exists - deformed shape, N/V/M diagrams and reactions.
 * Every ordinate comes from the solved end forces; nothing is synthesised here.
 */
import { useMemo, useRef, useState } from "react";
import type { AnalysisResult, DemoResult, StructuralModel } from "../lib/api";
import { extents, memberDiagram, peakAbs } from "../lib/engineering";

export type DiagramMode = "none" | "deformed" | "N" | "V" | "M";

interface Props {
  model: StructuralModel;
  result: AnalysisResult | DemoResult | null;
  mode: DiagramMode;
  exaggeration: number;
  selected: string | null;
  onSelect: (id: string | null) => void;
  showLoads: boolean;
  showGrid: boolean;
}

const W = 1000;
const H = 720;
const PAD = 80;

export default function FrameViewport2D({
  model, result, mode, exaggeration, selected, onSelect, showLoads, showGrid,
}: Props) {
  const [hover, setHover] = useState<{ x: number; y: number; label: string } | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const view = useMemo(() => {
    const e = extents(model);
    // leave space for diagram offsets + supports
    const sx = (W - 2 * PAD) / e.size.x;
    const sy = (H - 2 * PAD) / e.size.y;
    const scale = Math.min(sx, sy);
    const ox = (W - e.size.x * scale) / 2;
    const oy = (H + e.size.y * scale) / 2;
    const toSvg = (x: number, y: number) => ({ px: ox + (x - e.min.x) * scale, py: oy - (y - e.min.y) * scale });
    return { ...e, scale, toSvg };
  }, [model]);

  const nodeById = useMemo(() => new Map(model.nodes.map((n) => [n.id, n])), [model.nodes]);
  const memberById = useMemo(() => new Map(model.members.map((m) => [m.id, m])), [model.members]);

  const dispScale = useMemo(() => {
    if (!result) return 0;
    const maxD = result.max_displacement || 1e-9;
    const target = view.size.y * 0.06; // ~6% of model height on screen
    return (target / maxD) * (exaggeration / 100);
  }, [result, view.size.y, exaggeration]);

  // ---- draw helpers -------------------------------------------------------
  const deform = (id: string): { x: number; y: number } => {
    const n = nodeById.get(id)!;
    const d = result?.displacements?.[id];
    if (!d || mode !== "deformed" || !d) return { x: n.x, y: n.y };
    return { x: n.x + (d[0] ?? 0) * dispScale, y: n.y + (d[1] ?? 0) * dispScale };
  };

  const scaledDiagram = useMemo(() => {
    if (!result || (mode !== "N" && mode !== "V" && mode !== "M")) return null;
    const q = mode;
    const per = model.members.map((m) => {
      const f = result.member_forces[m.id];
      if (!f) return null;
      const pts = memberDiagram(f, q);
      return { memberId: m.id, pts, peak: peakAbs(pts) };
    }).filter(Boolean) as { memberId: string; pts: { s: number; value: number }[]; peak: number }[];
    const gmax = per.reduce((m, p) => Math.max(m, p.peak), 1e-9);
    // diagram height on screen: proportional to value, capped at 55px
    return { per, gmax, cap: 55 };
  }, [result, mode, model.members]);

  // ---- render -------------------------------------------------------------
  const gridLines = [];
  if (showGrid) {
    const step = 1;
    for (let gx = Math.floor(view.min.x); gx <= Math.ceil(view.max.x) + step; gx += step) {
      const a = view.toSvg(gx, view.min.y - 1);
      const b = view.toSvg(gx, view.max.y + 1);
      gridLines.push(<line key={`gx${gx}`} x1={a.px} y1={a.py} x2={b.px} y2={b.py} stroke="#1b2430" strokeWidth={1} />);
    }
    for (let gy = Math.floor(view.min.y); gy <= Math.ceil(view.max.y) + step; gy += step) {
      const a = view.toSvg(view.min.x - 1, gy);
      const b = view.toSvg(view.max.x + 1, gy);
      gridLines.push(<line key={`gy${gy}`} x1={a.px} y1={a.py} x2={b.px} y2={b.py} stroke="#1b2430" strokeWidth={1} />);
    }
  }

  const diagColor = mode === "N" ? "#38bdf8" : mode === "V" ? "#f59e0b" : "#ef4444";

  return (
    <div style={{ position: "relative", width: "100%", height: "100%", background: "#0b0f14" }}>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${W} ${H}`}
        style={{ width: "100%", height: "100%", display: "block" }}
        onMouseLeave={() => setHover(null)}
        onClick={(e) => {
          if (e.target === svgRef.current) onSelect(null);
        }}
      >
        {gridLines}
        {/* axes */}
        <line x1={PAD * 0.3} y1={H - 24} x2={W - 12} y2={H - 24} stroke="#243040" strokeWidth={1} />
        <line x1={PAD * 0.3} y1={24} x2={PAD * 0.3} y2={H - 24} stroke="#243040" strokeWidth={1} />
        <text x={W - 20} y={H - 30} fill="#3f5068" fontSize={11}>X</text>
        <text x={PAD * 0.3 + 6} y={30} fill="#3f5068" fontSize={11}>Y</text>

        {/* undeformed ghost when deformed */}
        {mode === "deformed" &&
          model.members.map((m) => {
            const a = nodeById.get(m.ni)!;
            const b = nodeById.get(m.nj)!;
            const p1 = view.toSvg(a.x, a.y);
            const p2 = view.toSvg(b.x, b.y);
            return <line key={`gh-${m.id}`} x1={p1.px} y1={p1.py} x2={p2.px} y2={p2.py} stroke="#26313f" strokeWidth={1.5} strokeDasharray="5 5" />;
          })}

        {/* members */}
        {model.members.map((m) => {
          const a = deform(m.ni);
          const b = deform(m.nj);
          const p1 = view.toSvg(a.x, a.y);
          const p2 = view.toSvg(b.x, b.y);
          const isSel = selected === m.id;
          return (
            <g key={m.id}>
              <line
                x1={p1.px} y1={p1.py} x2={p2.px} y2={p2.py}
                stroke={isSel ? "#38bdf8" : mode === "deformed" ? "#e2e8f0" : "#94a3b8"}
                strokeWidth={isSel ? 4 : 2.4}
                strokeLinecap="round"
                style={{ cursor: "pointer" }}
                onClick={(e) => { e.stopPropagation(); onSelect(m.id); }}
                onMouseMove={(e) => {
                  const r = svgRef.current!.getBoundingClientRect();
                  const x = e.clientX - r.left; const y = e.clientY - r.top;
                  const f = result?.member_forces[m.id];
                  setHover({
                    x, y,
                    label: f
                      ? `${m.id} · ${m.section_id} · N ${(f.axial_i / 1000).toFixed(2)} kN · M ${(Math.max(Math.abs(f.moment_z_i), Math.abs(f.moment_z_j)) / 1000).toFixed(2)} kN·m`
                      : `${m.id} · ${m.section_id} · belum dianalisis`,
                  });
                }}
              />
              {/* member label at midpoint */}
              <text
                x={(p1.px + p2.px) / 2} y={(p1.py + p2.py) / 2 - 6}
                fill={isSel ? "#7dd3fc" : "#5b6b82"} fontSize={10} textAnchor="middle"
                style={{ pointerEvents: "none", userSelect: "none" }}
              >
                {m.id}
              </text>
            </g>
          );
        })}

        {/* N/V/M diagrams */}
        {scaledDiagram &&
          scaledDiagram.per.map(({ memberId, pts }) => {
            const m = memberById.get(memberId)!;
            const a = nodeById.get(m.ni)!;
            const b = nodeById.get(m.nj)!;
            const A = view.toSvg(a.x, a.y);
            const B = view.toSvg(b.x, b.y);
            const dx = B.px - A.px; const dy = B.py - A.py;
            const len = Math.hypot(dx, dy) || 1;
            const nx = -dy / len; const ny = dx / len;
            const L = Math.hypot(b.x - a.x, b.y - a.y) || 1;
            const pt = pts.map(({ s, value }) => {
              const t = s / L;
              const bx = A.px + dx * t; const by = A.py + dy * t;
              const hgt = (value / scaledDiagram.gmax) * scaledDiagram.cap;
              return `${bx + nx * hgt},${by + ny * hgt}`;
            });
            const path = `M ${A.px},${A.py} L ${pt.join(" L ")} L ${B.px},${B.py} Z`;
            const peak = Math.max(Math.abs(pts[0].value), Math.abs(pts[pts.length - 1].value));
            const midT = 0.5;
            const mx = A.px + dx * midT + nx * ((peak / scaledDiagram.gmax) * scaledDiagram.cap);
            const my = A.py + dy * midT + ny * ((peak / scaledDiagram.gmax) * scaledDiagram.cap);
            return (
              <g key={`d-${memberId}`} style={{ pointerEvents: "none" }}>
                <path d={path} fill={`${diagColor}22`} stroke={diagColor} strokeWidth={1.4} />
                <text x={mx} y={my} fill={diagColor} fontSize={9.5} textAnchor="middle">
                  {(peak / 1000).toFixed(1)}
                </text>
              </g>
            );
          })}

        {/* supports */}
        {model.nodes.filter((n) => n.restraint.some(Boolean)).map((n) => {
          const p = view.toSvg(n.x, n.y);
          const fixed = n.restraint[0] && n.restraint[1] && n.restraint[2];
          return (
            <g key={`s-${n.id}`}>
              <polygon
                points={`${p.px},${p.py} ${p.px - 11},${p.py + 18} ${p.px + 11},${p.py + 18}`}
                fill={fixed ? "#1f6f8b" : "#2a3a4d"} stroke="#7dd3fc" strokeWidth={1.2}
              />
              {fixed && <rect x={p.px - 14} y={p.py + 18} width={28} height={4} fill="#7dd3fc" />}
              <text x={p.px} y={p.py + 34} fill="#64809c" fontSize={9} textAnchor="middle">{n.id}</text>
            </g>
          );
        })}

        {/* nodes */}
        {model.nodes.map((n) => {
          const p = view.toSvg(n.x, n.y);
          return <circle key={`n-${n.id}`} cx={p.px} cy={p.py} r={3} fill="#0b0f14" stroke="#cbd5e1" strokeWidth={1.4} />;
        })}

        {/* loads */}
        {showLoads &&
          model.member_loads.map((l, i) => {
            if (l.type !== "UDL") return null;
            const m = memberById.get(l.member_id);
            if (!m) return null;
            const a = nodeById.get(m.ni)!; const b = nodeById.get(m.nj)!;
            const A = view.toSvg(a.x, a.y); const B = view.toSvg(b.x, b.y);
            const n = 7;
            const arrows = [];
            for (let k = 0; k <= n; k++) {
              const t = k / n;
              const x = A.px + (B.px - A.px) * t;
              const y = A.py + (B.py - A.py) * t + 26;
              arrows.push(
                <g key={`al-${i}-${k}`}>
                  <line x1={x} y1={y} x2={x} y2={y - 18} stroke="#f472b6" strokeWidth={1.3} />
                  <polygon points={`${x - 3.4},${y - 11} ${x + 3.4},${y - 11} ${x},${y}`} fill="#f472b6" />
                </g>,
              );
            }
            const mid = view.toSvg((a.x + b.x) / 2, (a.y + b.y) / 2);
            return (
              <g key={`ld-${i}`}>
                {arrows}
                <line x1={A.px} y1={A.py + 26} x2={B.px} y2={B.py + 26} stroke="#f472b6" strokeWidth={1.6} />
                <text x={mid.px} y={mid.py + 48} fill="#f472b6" fontSize={10} textAnchor="middle">
                  {`w = ${(l.w / 1000).toFixed(2)} kN/m`}
                </text>
              </g>
            );
          })}

        {/* reactions */}
        {result &&
          Object.entries(result.reactions).map(([id, r]) => {
            const n = nodeById.get(id);
            if (!n) return null;
            const p = view.toSvg(n.x, n.y);
            const ry = r[1] ?? 0;
            const up = ry >= 0;
            const yy = up ? p.py - 20 : p.py + 20;
            return (
              <g key={`r-${id}`} style={{ pointerEvents: "none" }}>
                <line x1={p.px} y1={p.py} x2={p.px} y2={yy} stroke="#22c55e" strokeWidth={2} />
                <polygon
                  points={up
                    ? `${p.px},${yy - 6} ${p.px - 5},${yy + 4} ${p.px + 5},${yy + 4}`
                    : `${p.px},${yy + 6} ${p.px - 5},${yy - 4} ${p.px + 5},${yy - 4}`}
                  fill="#22c55e"
                />
                <text x={p.px + 8} y={yy} fill="#22c55e" fontSize={10}>
                  {`${Math.abs(ry / 1000).toFixed(1)} kN`}
                </text>
              </g>
            );
          })}
      </svg>

      {hover && (
        <div
          style={{
            position: "absolute", left: hover.x + 14, top: hover.y + 10,
            background: "#101823", border: "1px solid #243040", borderRadius: 4,
            padding: "4px 8px", fontSize: 11, color: "#cbd5e1", pointerEvents: "none",
            whiteSpace: "nowrap", zIndex: 5,
          }}
        >
          {hover.label}
        </div>
      )}

      <div style={{ position: "absolute", left: 12, bottom: 10, fontSize: 10.5, color: "#4a5b73", lineHeight: 1.5 }}>
        <div>VIEWPORT RANGKA 2D · satuan m / N · gambar berskala</div>
        {mode === "deformed" && (
          <div style={{ color: "#94a3b8" }}>
            BENTUK TERDEFORMASI diperbesar ×{exaggeration} dari perpindahan hasil{result ? "" : " — jalankan analisis dulu"}
          </div>
        )}
        {(mode === "N" || mode === "V" || mode === "M") && (
          <div style={{ color: diagColor }}>
            {mode === "N" ? "GAYA AKSIAL" : mode === "V" ? "GESER" : "MOMEN LENTUR"} — direkonstruksi dari gaya ujung hasil solver (kN, kN·m)
          </div>
        )}
      </div>
    </div>
  );
}
