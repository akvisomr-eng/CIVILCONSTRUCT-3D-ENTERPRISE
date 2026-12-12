/**
 * 3D massing viewport (React Three Fiber).
 *
 * Renders the parametric building solids for the demonstration library: columns,
 * beams, slabs, foundation pads and terrain plate. Geometry is generated from the
 * model dimensions, so it follows the real chosen section sizes. This is a
 * GEOMETRY / VISUALISATION view - it is not a finite-element result and the UI
 * labels it as such. Deformed shapes belong in the 2D analysis viewport.
 */
import { Canvas } from "@react-three/fiber";
import { Grid, OrbitControls, Environment, Html } from "@react-three/drei";
import { useMemo } from "react";
import * as THREE from "three";
import type { StructuralModel } from "../lib/api";

/** Best-effort rectangle section parser (mm) from names like "Beam 0.30x0.50" (m). */
export function parseRect(name: string): { w: number; h: number } {
  const m = name.match(/(\d+(?:\.\d+)?)\s*[xX×]\s*(\d+(?:\.\d+)?)/);
  if (m) {
    let a = parseFloat(m[1]);
    let b = parseFloat(m[2]);
    // values < 2 are metres in this library, else millimetres
    if (a > 2) a /= 1000;
    if (b > 2) b /= 1000;
    return { w: a, h: b };
  }
  return { w: 0.3, h: 0.4 };
}

function MemberSolid({ model, id, selected, onSelect }: { model: StructuralModel; id: string; selected: boolean; onSelect: (id: string) => void }) {
  const m = model.members.find((mm) => mm.id === id)!;
  const a = model.nodes.find((n) => n.id === m.ni)!;
  const b = model.nodes.find((n) => n.id === m.nj)!;
  const sec = parseRect(m.section_id);
  const isColumn = Math.abs(b.y - a.y) > Math.abs(b.x - a.x);

  const len = Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z);
  const mid = new THREE.Vector3((a.x + b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
  const dir = new THREE.Vector3(b.x - a.x, b.y - a.y, b.z - a.z).normalize();
  const quat = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);

  return (
    <mesh
      position={mid}
      quaternion={quat}
      onClick={(e) => { e.stopPropagation(); onSelect(id); }}
      castShadow
      receiveShadow
    >
      <boxGeometry args={[isColumn ? sec.w : sec.w, len, isColumn ? sec.h : sec.h]} />
      <meshStandardMaterial
        color={selected ? "#38bdf8" : isColumn ? "#8899aa" : "#7c8a9a"}
        metalness={0.25}
        roughness={0.55}
        emissive={selected ? "#0b3b52" : "#000000"}
      />
    </mesh>
  );
}

function FloorSlab({ y, x0, x1, z0, z1, thick = 0.2 }: { y: number; x0: number; x1: number; z0: number; z1: number; thick?: number }) {
  return (
    <mesh position={[(x0 + x1) / 2, y - thick / 2, (z0 + z1) / 2]} receiveShadow>
      <boxGeometry args={[Math.abs(x1 - x0), thick, Math.abs(z1 - z0) || 2]} />
      <meshStandardMaterial color="#3f5062" roughness={0.9} metalness={0.05} transparent opacity={0.92} />
    </mesh>
  );
}

function Support({ x, y, z }: { x: number; y: number; z: number }) {
  return (
    <mesh position={[x, y - 0.12, z]} receiveShadow>
      <boxGeometry args={[1.1, 0.24, 1.1]} />
      <meshStandardMaterial color="#243949" roughness={0.85} />
    </mesh>
  );
}

interface Props {
  model: StructuralModel;
  selected: string | null;
  onSelect: (id: string | null) => void;
  showSlabs: boolean;
  showSupports: boolean;
}

export default function MassingViewport3D({ model, selected, onSelect, showSlabs, showSupports }: Props) {
  const levels = useMemo(() => {
    const ys = Array.from(new Set(model.nodes.map((n) => Math.round(n.y * 100) / 100))).sort((a, b) => a - b);
    return ys;
  }, [model.nodes]);

  const xs = model.nodes.map((n) => n.x);
  const zs = model.nodes.map((n) => n.z);
  const minX = Math.min(...xs) - 1.5, maxX = Math.max(...xs) + 1.5;
  const minZ = Math.min(...zs) - 2.5, maxZ = Math.max(...zs) + 2.5;

  const maxY = Math.max(...model.nodes.map((n) => n.y), 3);
  const camPos: [number, number, number] = [
    (minX + maxX) / 2 + maxY * 1.6,
    maxY * 1.25,
    (minZ + maxZ) / 2 + Math.max(6, maxY * 2.4),
  ];
  const target: [number, number, number] = [(minX + maxX) / 2, maxY * 0.42, (minZ + maxZ) / 2];

  const supports = model.nodes.filter((n) => n.restraint.some(Boolean));

  return (
    <div style={{ width: "100%", height: "100%", background: "#0a0e13", position: "relative" }}>
      <Canvas shadows camera={{ position: camPos, fov: 42, near: 0.1, far: 500 }} dpr={[1, 1.8]}>
        <color attach="background" args={["#0a0e13"]} />
        <fog attach="fog" args={["#0a0e13", 40, 140]} />
        <ambientLight intensity={0.55} />
        <directionalLight position={[18, 30, 16]} intensity={1.25} castShadow shadow-mapSize={[1024, 1024]} />
        <directionalLight position={[-14, 12, -12]} intensity={0.35} color="#8fb4d8" />
        <Environment preset="city" />

        <Grid
          args={[120, 120]} cellSize={1} cellThickness={0.5} cellColor="#1b2530"
          sectionSize={5} sectionThickness={0.9} sectionColor="#26384a"
          fadeDistance={90} fadeStrength={1.5} infiniteGrid position={[0, -0.001, 0]}
        />

        {/* terrain plate */}
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]} receiveShadow>
          <planeGeometry args={[Math.abs(maxX - minX) * 2.2 || 40, Math.abs(maxZ - minZ) * 2.2 || 40]} />
          <meshStandardMaterial color="#11181f" roughness={1} />
        </mesh>

        {model.members.map((m) => (
          <MemberSolid key={m.id} model={model} id={m.id} selected={selected === m.id} onSelect={(id) => onSelect(id)} />
        ))}

        {showSlabs &&
          levels.slice(0, -1).map((y) =>
            y > 0 ? (
              <FloorSlab key={y} y={y} x0={minX + 1.2} x1={maxX - 1.2} z0={minZ + 1.8} z1={maxZ - 1.8} />
            ) : null,
          )}

        {showSupports &&
          supports.map((n) => <Support key={n.id} x={n.x} y={n.y} z={n.z} />)}

        {/* level annotation */}
        {levels.map((y) => (
          <Html key={`lvl-${y}`} position={[maxX + 1.4, y, maxZ]} center distanceFactor={22} style={{ pointerEvents: "none" }}>
            <div style={{
              color: "#4d6a86", fontSize: 10, fontFamily: "monospace", whiteSpace: "nowrap",
              borderLeft: "2px solid #2b415a", paddingLeft: 4,
            }}>
              {`+${y.toFixed(2)} m`}
            </div>
          </Html>
        ))}

        <OrbitControls makeDefault target={target} maxPolarAngle={Math.PI / 2 - 0.02} minDistance={4} maxDistance={140} />
      </Canvas>

      <div style={{ position: "absolute", left: 12, bottom: 10, fontSize: 10.5, color: "#4a5b73", lineHeight: 1.5 }}>
        <div>3D MASSING VIEWPORT · BIM-style solids generated from model dimensions</div>
        <div style={{ color: "#6b7f96" }}>Geometry/visualisation only — not an FEM result. Orbit = drag · zoom = wheel</div>
      </div>
    </div>
  );
}
