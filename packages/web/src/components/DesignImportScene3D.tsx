/**
 * Viewport 3D untuk Impor Desain Lantai (#31).
 *
 * Dipisah ke berkas sendiri supaya three.js (~900 kB) hanya diunduh ketika
 * pengguna benar-benar menekan "Bangun model 3D". Saat komponen ini masih
 * menempel di DesignImportWorkspace, impor statis Canvas menarik seluruh
 * pustaka 3D ke dalam entry — entry lalu melewati batas 400 kB.
 *
 * Angka yang digambar berasal dari respons server (model_3d), bukan dihitung
 * ulang di peramban: satu sumber kebenaran untuk BOQ, RAB, dan viewport.
 */
import { Canvas } from "@react-three/fiber";
import { Grid, OrbitControls, Environment } from "@react-three/drei";
import type { DesignModel3D } from "../lib/api";

export default function Scene3D({ model }: { model: DesignModel3D }) {
  const b = model.bounds_mm;
  const cx = (b.min_x + b.max_x) / 2000, cz = (b.min_y + b.max_y) / 2000;
  const sizeX = (b.max_x - b.min_x) / 1000, sizeZ = (b.max_y - b.min_y) / 1000;
  const size = Math.max(sizeX, sizeZ, 3);
  const h = b.height / 1000;

  return (
    <div style={{ height: 420, background: "#0a0e13", border: "1px solid var(--line)" }}>
      <Canvas shadows camera={{ position: [cx + size * 1.1, h * 2.2, cz + size * 1.4], fov: 45 }} dpr={[1, 1.6]}>
        <color attach="background" args={["#0a0e13"]} />
        <ambientLight intensity={0.6} />
        <directionalLight position={[20, 30, 15]} intensity={1.2} castShadow />
        <Grid args={[80, 80]} cellSize={1} cellColor="#1b2530" sectionColor="#26384a"
          fadeDistance={70} infiniteGrid />
        <Environment preset="city" />
        <OrbitControls target={[cx, h * 0.4, cz]} makeDefault />

        {model.walls.map((w) => {
          const x1 = w.start[0] / 1000, y1 = w.start[1] / 1000;
          const x2 = w.end[0] / 1000, y2 = w.end[1] / 1000;
          const len = Math.hypot(x2 - x1, y2 - y1);
          const ang = Math.atan2(y2 - y1, x2 - x1);
          return (
            <mesh key={w.name} position={[(x1 + x2) / 2, w.height_mm / 2000, (y1 + y2) / 2]}
              rotation={[0, -ang, 0]} castShadow receiveShadow>
              <boxGeometry args={[len, w.height_mm / 1000, w.thickness_mm / 1000]} />
              <meshStandardMaterial color="#7c8a9a" metalness={0.2} roughness={0.6} />
            </mesh>
          );
        })}

        {model.slabs.map((s) => (
          <mesh key={s.name} position={[0, -0.06, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
            <planeGeometry args={[sizeX || 1, sizeZ || 1]} />
            <meshStandardMaterial color="#2f3d4c" roughness={0.95} />
          </mesh>
        ))}
      </Canvas>
    </div>
  );
}
