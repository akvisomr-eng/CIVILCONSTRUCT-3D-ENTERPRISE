/**
 * Panel properti (kanan): parameter objek terpilih, pengaturan analisis,
 * kalkulator penampang, dan status validasi. Tidak pernah menampilkan
 * status "aman" palsu.
 */
import type { AnalysisResult, Section, SteelSection, StructuralModel } from "../lib/api";
import { fmtID } from "../lib/calc";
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

const fkN = (v: number | undefined | null): string =>
  v === undefined || v === null || Number.isNaN(v)
    ? "-"
    : `${fmtID(Math.abs(v) >= 1000 ? v / 1000 : v, 2)} ${Math.abs(v) >= 1000 ? "kN" : "N"}`;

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
        <span>Properti</span>
        {p.result && <span className="badge info">hasil dimuat</span>}
      </div>

      <div className="panel-scroll">
        {/* ---------- pilihan ---------- */}
        <div className="section-label">Pilihan</div>
        {!member && !node && <div className="empty" style={{ padding: "12px" }}>Pilih anggota atau tumpuan di penjelajah / viewport.</div>}

        {member && (
          <>
            <Row k="ID anggota" v={member.id} />
            <Row k="Tipe" v={member.type} />
            <Row k="Titik i → j" v={`${member.ni} → ${member.nj}`} />
            <Row k="Penampang" v={member.section_id} />
            <Row k="Material" v={member.material_id} />

            <div className="section-label">Sifat penampang</div>
            {sec ? (
              <>
                <Row k="Luas A" v={`${sec.A.toFixed(5)} m²`} />
                <Row k="I_z" v={`${sec.Iz.toExponential(3)} m⁴`} />
                <Row k="I_y" v={sec.Iy ? `${sec.Iy.toExponential(3)} m⁴` : "-"} />
                <Row k="J" v={sec.J ? `${sec.J.toExponential(3)} m⁴` : "-"} />
                <Row k="Jari-jari r_z" v={sec.rz ? `${(sec.rz * 1000).toFixed(1)} mm` : "-"} />
                <Row k="Berat sendiri" v={sec.weight_per_m ? `${fmtID(sec.weight_per_m, 1)} N/m` : "-"} />
                <Row k="Sumber" v={<span style={{ color: sec.verified ? "var(--ok)" : "var(--warn)" }}>{sec.source ?? "dihitung"}</span>} />
              </>
            ) : <div className="empty">Tidak ada data penampang.</div>}

            <div className="section-label">Material</div>
            {mat ? (
              <>
                <Row k="Nama" v={mat.name} />
                <Row k="E" v={`${fmtID(mat.E / 1e9, 2)} GPa`} />
                <Row k="ν" v={fmtID(mat.nu, 3)} />
                <Row k="ρ" v={`${fmtID(mat.rho, 0)} kg/m³`} />
                {mat.fy ? <Row k="f_y" v={`${fmtID(mat.fy / 1e6, 0)} MPa`} /> : null}
              </>
            ) : <div className="empty">Tidak ada data material.</div>}

            <div className="section-label">Gaya hasil (sumbu lokal)</div>
            {f ? (
              <>
                <Row k="Panjang" v={`${fmtID(f.length, 4)} m`} />
                <Row k="N i / j" v={`${fkN(f.axial_i)} / ${fkN(f.axial_j)}`} />
                <Row k="V_y i / j" v={`${fkN(f.shear_y_i)} / ${fkN(f.shear_y_j)}`} />
                <Row k="M_z i / j" v={`${fkN(f.moment_z_i)} / ${fkN(f.moment_z_j)}`} />
                {(f.torsion_i ?? 0) !== 0 && <Row k="T" v={fkN(f.torsion_i)} />}
              </>
            ) : <div className="note">Belum dianalisis pada kumpulan hasil ini. Jalankan analisis untuk memperoleh gaya ujung.</div>}
          </>
        )}

        {node && (
          <>
            <Row k="ID titik" v={node.id} />
            <Row k="X" v={`${fmtID(node.x, 4)} m`} />
            <Row k="Y" v={`${fmtID(node.y, 4)} m`} />
            <Row k="Z" v={`${fmtID(node.z, 4)} m`} />
            <Row k="Restrain" v={`[${node.restraint.map((r) => (r ? "1" : "0")).join(" ")}]`} />
            {p.result?.displacements?.[node.id] && (
              <>
                <div className="section-label">Perpindahan hasil</div>
                <Row k="u_x" v={`${fmtID(p.result.displacements[node.id][0] * 1000, 4)} mm`} />
                <Row k="u_y" v={`${fmtID(p.result.displacements[node.id][1] * 1000, 4)} mm`} />
                {p.result.displacements[node.id][2] !== undefined && (
                  <Row k="θ_z" v={`${p.result.displacements[node.id][2].toExponential(3)} rad`} />
                )}
                {p.result.reactions?.[node.id] && (
                  <>
                    <div className="section-label">Reaksi tumpuan</div>
                    <Row k="R_x" v={fkN(p.result.reactions[node.id][0])} />
                    <Row k="R_y" v={fkN(p.result.reactions[node.id][1])} />
                    {p.result.reactions[node.id][2] !== undefined && <Row k="M_z" v={`${fmtID(p.result.reactions[node.id][2] / 1000, 2)} kN·m`} />}
                  </>
                )}
              </>
            )}
          </>
        )}

        {/* ---------- pengaturan analisis ---------- */}
        <div className="section-label">Pengaturan analisis</div>
        <div className="pad">
          <div className="field">
            <label>Perbesaran bentuk terdeformasi</label>
            <input type="range" min={1} max={400} value={p.exaggeration}
              onChange={(e) => p.setExaggeration(Number(e.target.value))} />
            <span className="mono small muted">×{p.exaggeration} (visual saja)</span>
          </div>
          <label className="row" style={{ cursor: "pointer", marginBottom: 8 }}>
            <input type="checkbox" checked={p.includeSelfWeight} onChange={(e) => p.setSelfWeight(e.target.checked)} />
            <span className="small">Sertakan berat sendiri (dari penampang &amp; densitas)</span>
          </label>
          <label className="row" style={{ cursor: "pointer", marginBottom: 8 }}>
            <input type="checkbox" checked={p.modal} onChange={(e) => p.setModal(e.target.checked)} />
            <span className="small">Analisis modal (nilai eigen)</span>
          </label>
          {p.modal && (
            <div className="field">
              <label>Jumlah mode</label>
              <input type="number" min={1} max={12} value={p.numModes}
                onChange={(e) => p.setNumModes(Math.max(1, Math.min(12, Number(e.target.value))))} />
            </div>
          )}
          <div className="row" style={{ gap: 6 }}>
            <button className="btn primary grow" disabled={!m || p.running} onClick={p.onAnalyze}>
              {p.running ? "Menghitung…" : "Jalankan analisis"}
            </button>
            <button className="btn" disabled={!m || p.running} onClick={p.onModal} title="Jalankan dengan analisis modal">
              Modal
            </button>
          </div>
        </div>

        {/* ---------- ringkasan hasil ---------- */}
        {p.result && (
          <>
            <div className="section-label">Ringkasan hasil</div>
            <Row k="Metode" v={p.result.method} />
            <Row k="Status" v={<span style={{ color: p.result.solver_status === "converged" ? "var(--ok)" : "var(--bad)" }}>{p.result.solver_status === "converged" ? "konvergen" : p.result.solver_status}</span>} />
            <Row k="DOF" v={p.result.dof_count} />
            <Row k="Perpindahan maks" v={`${fmtID(p.result.max_displacement * 1000, 4)} mm`} />
            {p.result.frequencies_hz?.length > 0 && (
              <>
                <div className="section-label">Frekuensi alami</div>
                {p.result.frequencies_hz.map((fq, i) => (
                  <Row key={i} k={`Mode ${i + 1}`} v={`${fmtID(fq, 3)} Hz`} />
                ))}
              </>
            )}
          </>
        )}

        {/* ---------- pustaka penampang ---------- */}
        <div className="section-label">Pustaka penampang ({p.sections.length})</div>
        <div style={{ maxHeight: 150, overflowY: "auto" }}>
          <table className="tbl">
            <thead><tr><th>Profil</th><th className="num">A mm²</th><th className="num">I_z 10⁶</th></tr></thead>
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

        {/* ---------- validasi ---------- */}
        <div className="section-label">Validasi</div>
        <div style={{ padding: "9px 11px" }}>
          <div className="row" style={{ marginBottom: 6 }}>
            <span className={p.benchOk === true ? "badge ok" : p.benchOk === false ? "badge bad" : "badge muted"}>
              benchmark {p.benchOk === true ? "lulus" : p.benchOk === false ? "gagal" : "belum dimuat"}
            </span>
            <span className="mono small muted">{p.benchCount}</span>
          </div>
          <div className="note small">
            Analisis yang konvergen adalah <b>analisis numerik pendahuluan</b>, bukan desain memenuhi kode.
            Pemeriksaan kekuatan/stabilitas dan tinjauan engineer adalah modul terpisah yang belum tersedia.
          </div>
        </div>
      </div>
    </div>
  );
}
