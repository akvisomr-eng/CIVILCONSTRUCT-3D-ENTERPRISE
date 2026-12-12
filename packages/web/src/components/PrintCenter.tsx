/**
 * PUSAT CETAK — dokumen, gambar, dan jadwal BIM.
 *
 * Semua isi dokumen dibangkitkan dari DATA NYATA: model struktur, hasil solver,
 * geometri/penampang, dan material. Tidak ada angka yang dikarang. Setiap
 * dokumen mencantumkan tingkat klasifikasi dan daftar asumsi.
 */
import { useMemo, useState } from "react";
import type { AnalysisResult, DemoMeta, Standard, StructuralModel } from "../lib/api";
import {
  fmtID, memberQuantities, modelTotals, nowID, sectionSchedule, todayID,
} from "../lib/calc";
import type { Workspace } from "../lib/workspaces";

export type DocId =
  | "ringkasan"
  | "laporan-hitung"
  | "gaya-batang"
  | "perpindahan"
  | "reaksi"
  | "denah"
  | "potongan"
  | "jadwal-material"
  | "jadwal-bim"
  | "register-standar"
  | "katalog-workspace";

interface DocDef {
  id: DocId;
  no: string;
  name: string;
  category: "Dokumen" | "Gambar" | "BIM" | "Laporan";
  desc: string;
  needsModel?: boolean;
  needsResult?: boolean;
}

const DOCS: DocDef[] = [
  { id: "ringkasan", no: "D-01", name: "Ringkasan Proyek", category: "Dokumen", desc: "Identitas model, statistik, klasifikasi & asumsi." },
  { id: "laporan-hitung", no: "D-02", name: "Laporan Perhitungan Struktur", category: "Dokumen", desc: "Metode, material, tumpuan, beban, hasil & jejak.", needsModel: true, needsResult: true },
  { id: "gaya-batang", no: "T-01", name: "Tabel Gaya Batang (N, V, M)", category: "Laporan", desc: "Gaya ujung tiap anggota dari solver.", needsModel: true, needsResult: true },
  { id: "perpindahan", no: "T-02", name: "Tabel Perpindahan Nodal", category: "Laporan", desc: "ux, uy, rotasi per titik nodal.", needsModel: true, needsResult: true },
  { id: "reaksi", no: "T-03", name: "Tabel Reaksi Tumpuan", category: "Laporan", desc: "Reaksi & pemeriksaan keseimbangan global.", needsModel: true, needsResult: true },
  { id: "denah", no: "G-01", name: "Gambar Denah Umum", category: "Gambar", desc: "Denah to-scale dengan dimensi & label anggota.", needsModel: true },
  { id: "potongan", no: "G-02", name: "Gambar Potongan Memanjang", category: "Gambar", desc: "Proyeksi vertikal dengan level elevasi.", needsModel: true },
  { id: "jadwal-material", no: "B-01", name: "Jadwal Material per Penampang", category: "BIM", desc: "Panjang, volume, massa dari geometri nyata.", needsModel: true },
  { id: "jadwal-bim", no: "B-02", name: "Jadwal Elemen BIM", category: "BIM", desc: "Setiap anggota: tipe, penampang, volume, berat.", needsModel: true },
  { id: "register-standar", no: "S-01", name: "Register Standar & Status Validasi", category: "Dokumen", desc: "Daftar kode, edisi, dan status implementasi." },
  { id: "katalog-workspace", no: "S-02", name: "Katalog Workspace & Status", category: "Dokumen", desc: "28 workspace beserta status terbuka." },
];

const CATEGORIES = ["Dokumen", "Gambar", "BIM", "Laporan"] as const;

interface Props {
  model: StructuralModel | null;
  result: AnalysisResult | null;
  meta: DemoMeta | null;
  standards: Standard[];
  workspaces: Workspace[];
  projectName: string | null;
  onExportPdf: (title: string) => void;
}

export default function PrintCenter({
  model, result, meta, standards, workspaces, projectName, onExportPdf,
}: Props) {
  const [enabled, setEnabled] = useState<Record<DocId, boolean>>(
    Object.fromEntries(DOCS.map((d) => [d.id, true])) as Record<DocId, boolean>,
  );
  const [active, setActive] = useState<DocId>("ringkasan");
  const [scale, setScale] = useState(1);

  const q = useMemo(() => (model ? memberQuantities(model) : []), [model]);
  const totals = useMemo(() => (model ? modelTotals(model, q) : null), [model, q]);
  const schedule = useMemo(() => sectionSchedule(q), [q]);

  const doc = DOCS.find((d) => d.id === active)!;
  const missingModel = doc.needsModel && !model;
  const missingResult = doc.needsResult && !result;
  const blocked = missingModel || missingResult;

  const included = DOCS.filter((d) => enabled[d.id] && !(d.needsModel && !model) && !(d.needsResult && !result));

  const header = (
    <div style={{ borderBottom: "3px solid #111", paddingBottom: 8, marginBottom: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 16 }}>
        <div>
          <div style={{ fontSize: 9, letterSpacing: "0.22em", fontWeight: 700, color: "#111" }}>
            CIVILCONSTRUCT 3D ENTERPRISE
          </div>
          <div style={{ fontSize: 8, color: "#555", letterSpacing: "0.08em" }}>
            UNIVERSAL CIVIL &amp; STRUCTURAL ENGINEERING LABORATORY
          </div>
        </div>
        <div style={{ textAlign: "right", fontSize: 8, color: "#444", lineHeight: 1.6 }}>
          <div>No. Dok: {doc.no}-{todayID().replace(/\//g, "")}</div>
          <div>Tanggal: {todayID()}</div>
          <div>Halaman: 1 dari {included.length}</div>
        </div>
      </div>
      <div style={{ marginTop: 9, fontSize: 13, fontWeight: 700, color: "#111" }}>{doc.name}</div>
      <div style={{ fontSize: 8.5, color: "#555", marginTop: 2 }}>
        Proyek: {projectName ?? model?.name ?? "—"} · Klasifikasi: ANALISIS PENDAHULUAN (bukan desain memenuhi kode)
      </div>
    </div>
  );

  const footer = (
    <div style={{ borderTop: "1px solid #999", marginTop: 16, paddingTop: 6, fontSize: 7.5, color: "#666", lineHeight: 1.6 }}>
      Dokumen dibangkitkan otomatis dari data model & hasil solver. Wajib ditinjau dan disetujui engineer
      penanggung jawab sebelum digunakan untuk konstruksi. Data demonstrasi bersifat SINTETIS/ILUSTRATIF.
    </div>
  );

  return (
    <div className="print-wrap">
      {/* ---------------- konfigurasi ---------------- */}
      <aside className="print-side">
        <div className="panel-head"><span>Pusat Cetak</span></div>
        <div className="thumb-scroll">
          {CATEGORIES.map((cat) => (
            <div key={cat}>
              <div className="section-label" style={{ position: "static" }}>{cat}</div>
              {DOCS.filter((d) => d.category === cat).map((d) => {
                const disabled = (d.needsModel && !model) || (d.needsResult && !result);
                return (
                  <div key={d.id} className={`doc-item ${active === d.id ? "on" : ""}`}
                    onClick={() => setActive(d.id)}>
                    <input
                      type="checkbox"
                      checked={enabled[d.id] && !disabled}
                      disabled={disabled}
                      onChange={(e) => setEnabled({ ...enabled, [d.id]: e.target.checked })}
                      onClick={(e) => e.stopPropagation()}
                    />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 11, color: disabled ? "var(--txt-3)" : "var(--txt-0)" }}>{d.name}</div>
                      <div className="mono" style={{ fontSize: 9, color: "var(--txt-3)" }}>{d.no}</div>
                    </div>
                  </div>
                );
              })}
            </div>
          ))}
        </div>

        <div style={{ padding: 10, borderTop: "1px solid var(--line)" }}>
          <div className="field">
            <label>Skala tampilan</label>
            <input type="range" min={60} max={160} value={scale * 100}
              onChange={(e) => setScale(Number(e.target.value) / 100)} />
            <span className="mono small muted">{Math.round(scale * 100)}%</span>
          </div>
          <button className="btn primary" style={{ width: "100%", marginBottom: 6 }} onClick={() => onExportPdf(doc.name)}>
            Cetak / Simpan PDF
          </button>
          <div className="small muted" style={{ lineHeight: 1.5 }}>
            {included.length} dokumen dipilih. Gunakan dialog cetak peramban → “Simpan sebagai PDF”.
          </div>
        </div>
      </aside>

      {/* ---------------- pratinjau ---------------- */}
      <div className="print-preview-area">
        <div className="sheet" style={{ transform: `scale(${scale})`, transformOrigin: "top center" }}>
          {header}
          {blocked ? (
            <div style={{ padding: "40px 0", textAlign: "center", color: "#777", fontSize: 11 }}>
              {missingModel && <div>Dokumen ini memerlukan model struktur yang dimuat.</div>}
              {missingResult && <div>Dokumen ini memerlukan hasil analisis. Jalankan solver terlebih dahulu.</div>}
            </div>
          ) : (
            <DocBody doc={active} model={model} result={result} meta={meta}
              standards={standards} workspaces={workspaces} schedule={schedule} q={q} totals={totals} />
          )}
          {footer}
        </div>
      </div>
    </div>
  );
}

/* =========================================================================
   Isi dokumen
   ========================================================================= */
function DocBody({
  doc, model, result, meta, standards, workspaces, schedule, q, totals,
}: {
  doc: DocId; model: StructuralModel | null; result: AnalysisResult | null;
  meta: DemoMeta | null; standards: Standard[]; workspaces: Workspace[];
  schedule: ReturnType<typeof sectionSchedule>; q: ReturnType<typeof memberQuantities>;
  totals: ReturnType<typeof modelTotals> | null;
}) {
  switch (doc) {
    case "ringkasan":
      return <DocSummary model={model} result={result} meta={meta} totals={totals} />;
    case "laporan-hitung":
      return <DocCalcReport model={model!} result={result!} meta={meta} />;
    case "gaya-batang":
      return <DocForces model={model!} result={result!} />;
    case "perpindahan":
      return <DocDisp model={model!} result={result!} />;
    case "reaksi":
      return <DocReactions model={model!} result={result!} />;
    case "denah":
      return <DocPlan model={model!} />;
    case "potongan":
      return <DocSection model={model!} />;
    case "jadwal-material":
      return <DocSectionSchedule model={model!} schedule={schedule} totals={totals!} />;
    case "jadwal-bim":
      return <DocBimSchedule model={model!} q={q} totals={totals!} />;
    case "register-standar":
      return <DocStandards standards={standards} />;
    case "katalog-workspace":
      return <DocWorkspaceCatalog workspaces={workspaces} />;
  }
}

const th: React.CSSProperties = { border: "1px solid #999", padding: "3px 5px", background: "#e8e8e8", fontSize: 8.5, textAlign: "left" };
const td: React.CSSProperties = { border: "1px solid #bbb", padding: "2.5px 5px", fontSize: 8.5 };
const tdn: React.CSSProperties = { ...td, textAlign: "right" };
const h2: React.CSSProperties = { fontSize: 10, fontWeight: 700, margin: "12px 0 5px", color: "#111", textTransform: "uppercase", letterSpacing: "0.05em" };

function Table({ head, rows }: { head: string[]; rows: (string | number | JSX.Element)[][] }) {
  return (
    <table style={{ borderCollapse: "collapse", width: "100%", tableLayout: "auto" }}>
      <thead><tr>{head.map((h, i) => <th key={i} style={{ ...th, textAlign: i === 0 ? "left" : "right" }}>{h}</th>)}</tr></thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>{r.map((c, j) => <td key={j} style={j === 0 ? td : tdn}>{c}</td>)}</tr>
        ))}
      </tbody>
    </table>
  );
}

function KV({ rows }: { rows: [string, string][] }) {
  return (
    <table style={{ borderCollapse: "collapse", width: "100%" }}>
      <tbody>
        {rows.map(([k, v], i) => (
          <tr key={i}>
            <td style={{ ...td, width: "34%", color: "#444", background: "#f6f6f6" }}>{k}</td>
            <td style={{ ...td }}>{v}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function DocSummary({ model, result, meta, totals }: any) {
  return (
    <>
      <div style={h2}>1. Identitas Model</div>
      <KV rows={[
        ["Nama model", model?.name ?? "—"],
        ["ID model", model?.id ?? "—"],
        ["Dimensi analisis", model?.dimension ?? "—"],
        ["Jumlah titik nodal", String(model?.nodes.length ?? 0)],
        ["Jumlah anggota", String(model?.members.length ?? 0)],
        ["Satuan", "Panjang m · Gaya N · Massa kg/m³"],
        ["Sumber data", meta?.synthetic ? "DEMONSTRASI SINTETIS (bukan data nyata)" : "Input pengguna"],
      ]} />
      <div style={h2}>2. Statistik Geometri</div>
      <KV rows={[
        ["Total panjang anggota", `${fmtID(totals?.totalLength)} m`],
        ["Volume total", `${fmtID(totals?.volume)} m³`],
        ["Massa total", `${fmtID(totals?.mass)} kg`],
        ["Berat total (g = 9,80665)", `${fmtID((totals?.weight ?? 0) / 1000)} kN`],
        ["Volume beton", `${fmtID(totals?.concreteVolume)} m³`],
        ["Massa baja", `${fmtID(totals?.steelMass)} kg`],
        ["Tinggi struktur", `${fmtID(totals?.height)} m`],
      ]} />
      <div style={h2}>3. Status Analisis</div>
      {result ? (
        <KV rows={[
          ["Metode", result.method],
          ["Status solver", result.solver_status === "converged" ? "KONVERGEN" : result.solver_status],
          ["Derajat kebebasan", String(result.dof_count)],
          ["Perpindahan maksimum", `${fmtID(result.max_displacement * 1000, 4)} mm`],
          ["Frekuensi alami", result.frequencies_hz.length ? result.frequencies_hz.map((f: number) => `${fmtID(f, 3)} Hz`).join(", ") : "Tidak dijalankan"],
        ]} />
      ) : (
        <div style={{ fontSize: 9, color: "#900", border: "1px solid #c99", background: "#fdf0f0", padding: 7 }}>
          Belum ada hasil analisis untuk model ini. Jalankan solver terlebih dahulu.
        </div>
      )}
      <div style={h2}>4. Klasifikasi & Asumsi</div>
      <ul style={{ fontSize: 8.5, lineHeight: 1.65, paddingLeft: 16, margin: 0, color: "#333" }}>
        <li>Tingkat: <b>ANALISIS PENDAHULUAN / TERVALIDASI NUMERIK</b> — bukan pemeriksaan desain memenuhi kode.</li>
        <li>Analisis linear elastis, kecil-deformasi, material homogen isotropik.</li>
        <li>Tumpuan ideal jepit/sendi sesuai data model; tidak ada interaksi tanah-struktur.</li>
        <li>Berat sendiri hanya disertakan bila opsi diaktifkan.</li>
        <li>Tidak ada faktor beban, kombinasi, atau faktor reduksi kekuatan.</li>
        <li>Wajib ditinjau engineer penanggung jawab sebelum dipakai untuk konstruksi.</li>
      </ul>
    </>
  );
}

function DocCalcReport({ model, result, meta }: { model: StructuralModel; result: AnalysisResult; meta: DemoMeta | null }) {
  return (
    <>
      <div style={h2}>1. Dasar Perhitungan</div>
      <KV rows={[
        ["Metode analisis", result.method],
        ["Formulasi elemen", model.dimension === "2D" ? "Rangka 2D Euler-Bernoulli (6 DOF/elem)" : "Rangka 3D Euler-Bernoulli (12 DOF/elem)"],
        ["Massa", model.dimension === "2D" ? "Massa konsisten (Hermite)" : "Massa terkelompok translasi"],
        ["Solver", "Metode kekakuan langsung — solusi langsung (tanpa iterasi)"],
        ["Status konvergensi", result.solver_status],
        ["Standar desain", "TIDAK DITERAPKAN — analisis saja"],
        ["Sumber data", meta?.synthetic ? "Demonstrasi sintetis" : "Input pengguna"],
      ]} />

      <div style={h2}>2. Material</div>
      <Table head={["ID", "Nama", "E (GPa)", "ν", "ρ (kg/m³)", "fy (MPa)"]}
        rows={model.materials.map((m) => [
          m.id, m.name, fmtID(m.E / 1e9, 1), fmtID(m.nu, 3), fmtID(m.rho, 0),
          m.fy ? fmtID(m.fy / 1e6, 0) : "—",
        ])} />

      <div style={h2}>3. Penampang</div>
      <Table head={["Penampang", "A (m²)", "Iz (m⁴)", "Iy (m⁴)", "J (m⁴)", "Berat (N/m)"]}
        rows={model.sections.map((s) => [
          s.name, s.A.toExponential(3), s.Iz.toExponential(3),
          s.Iy ? s.Iy.toExponential(3) : "—", s.J ? s.J.toExponential(3) : "—",
          s.weight_per_m ? fmtID(s.weight_per_m, 1) : "—",
        ])} />

      <div style={h2}>4. Kondisi Batas</div>
      <Table head={["Titik", "x (m)", "y (m)", "z (m)", "Restrain"]}
        rows={model.nodes.filter((n) => n.restraint.some(Boolean)).map((n) => [
          n.id, fmtID(n.x, 3), fmtID(n.y, 3), fmtID(n.z, 3),
          model.dimension === "2D" ? ["ux", "uy", "rz"].filter((_, i) => n.restraint[i]).join(" ") : "6-DOF",
        ])} />

      <div style={h2}>5. Beban</div>
      <Table head={["Anggota/Titik", "Tipe", "Nilai", "Kasus"]}
        rows={[
          ...model.member_loads.map((l) => [
            l.member_id, l.type,
            (l as any).w !== undefined ? `${fmtID((l as any).w / 1000)} kN/m` : `${fmtID(((l as any).p ?? 0) / 1000)} kN`,
            l.case,
          ]),
          ...model.nodal_loads.map((l) => [
            l.node_id, "Nodal",
            `Fx ${fmtID((l.fx ?? 0) / 1000)} / Fy ${fmtID((l.fy ?? 0) / 1000)} kN`, l.case,
          ]),
        ]} />
      {model.member_loads.length + model.nodal_loads.length === 0 && (
        <div style={{ fontSize: 9, color: "#900", marginTop: 4 }}>
          Tidak ada beban terdefinisi — hasil akan nol. Tambahkan beban pada model.
        </div>
      )}

      <div style={h2}>6. Hasil Ringkas</div>
      <KV rows={[
        ["Derajat kebebasan", String(result.dof_count)],
        ["Perpindahan maksimum", `${fmtID(result.max_displacement * 1000, 4)} mm`],
        ["Jumlah anggota", String(model.members.length)],
        ["Reaksi tumpuan", String(Object.keys(result.reactions).length)],
        ["Frekuensi alami", result.frequencies_hz.length ? result.frequencies_hz.map((f: number) => `${fmtID(f, 3)} Hz`).join(", ") : "—"],
      ]} />
      <div style={{ ...h2, marginTop: 14 }}>7. Catatan Solver</div>
      <div style={{ fontSize: 8.5, lineHeight: 1.6, color: "#333", border: "1px solid #bbb", padding: 7, background: "#fafafa" }}>
        {result.notes || "—"}
      </div>
      <div style={{ fontSize: 8.5, lineHeight: 1.6, color: "#900", border: "1px solid #c99", background: "#fdf0f0", padding: 7, marginTop: 8 }}>
        ANALISIS INI BUKAN PEMERIKSAAN DESAIN. Kekuatan, stabilitas, dan kelayakan layan sesuai
        SNI/standar lain belum diperiksa. Hasil wajib diverifikasi engineer berlisensi.
      </div>
    </>
  );
}

function DocForces({ model, result }: { model: StructuralModel; result: AnalysisResult }) {
  return (
    <>
      <Table head={["Anggota", "Penampang", "L (m)", "N (kN)", "V_i (kN)", "V_j (kN)", "M_i (kN·m)", "M_j (kN·m)", "T (kN·m)"]}
        rows={model.members.map((m) => {
          const f = result.member_forces[m.id];
          if (!f) return [m.id, m.section_id, "—", "—", "—", "—", "—", "—", "—"];
          return [
            m.id, m.section_id, fmtID(f.length, 2),
            fmtID(f.axial_i / 1000, 2), fmtID(f.shear_y_i / 1000, 2), fmtID(f.shear_y_j / 1000, 2),
            fmtID(f.moment_z_i / 1000, 2), fmtID(f.moment_z_j / 1000, 2),
            fmtID((f.torsion_i ?? 0) / 1000, 2),
          ];
        })} />
      <div style={{ fontSize: 8, color: "#555", marginTop: 5 }}>
        Gaya dalam sumbu lokal elemen pada ujung i dan j. Konvensi: tarik positif untuk N.
      </div>
    </>
  );
}

function DocDisp({ model, result }: { model: StructuralModel; result: AnalysisResult }) {
  return (
    <>
      <Table head={["Titik", "x (m)", "y (m)", "ux (mm)", "uy (mm)", "rz (×10⁻³ rad)", "Status"]}
        rows={model.nodes.map((n) => {
          const d = result.displacements[n.id] ?? [0, 0, 0];
          return [
            n.id, fmtID(n.x, 2), fmtID(n.y, 2),
            fmtID((d[0] ?? 0) * 1000, 4), fmtID((d[1] ?? 0) * 1000, 4),
            fmtID((d[2] ?? 0) * 1000, 3),
            n.restraint.some(Boolean) ? "Tumpuan" : "Bebas",
          ];
        })} />
      <div style={{ fontSize: 8, color: "#555", marginTop: 5 }}>
        Perpindahan maksimum: {fmtID(result.max_displacement * 1000, 4)} mm
      </div>
    </>
  );
}

function DocReactions({ model, result }: { model: StructuralModel; result: AnalysisResult }) {
  const rxn = Object.entries(result.reactions);
  const sumRy = rxn.reduce((s, [, r]) => s + (r[1] ?? 0), 0);
  const sumRx = rxn.reduce((s, [, r]) => s + (r[0] ?? 0), 0);
  return (
    <>
      <Table head={["Tumpuan", "Rx (kN)", "Ry (kN)", "Mz (kN·m)"]}
        rows={[
          ...rxn.map(([id, r]) => [id, fmtID((r[0] ?? 0) / 1000, 2), fmtID((r[1] ?? 0) / 1000, 2), fmtID((r[2] ?? 0) / 1000, 2)]),
          ["Σ TOTAL", fmtID(sumRx / 1000, 2), fmtID(sumRy / 1000, 2), "—"],
        ]} />
      <div style={h2}>Keseimbangan Global</div>
      <KV rows={[
        ["Σ Rx", `${fmtID(sumRx / 1000, 2)} kN`],
        ["Σ Ry", `${fmtID(sumRy / 1000, 2)} kN`],
        ["Konvensi", "Reaksi tumpuan pada struktur (Ry positif = ke atas)"],
      ]} />
      <div style={{ fontSize: 8, color: "#555", marginTop: 5 }}>
        Pemeriksaan keseimbangan: jumlah reaksi vertikal harus sama dengan total beban vertikal terapan.
      </div>
    </>
  );
}

/* ---------------- GAMBAR ---------------- */
function DocPlan({ model }: { model: StructuralModel }) {
  const W = 680, H = 430, PAD = 46;
  const xs = model.nodes.map((n) => n.x);
  const ys = model.nodes.map((n) => n.y);
  const minX = Math.min(...xs, 0), maxX = Math.max(...xs, 1);
  const minY = Math.min(...ys, 0), maxY = Math.max(...ys, 1);
  const sx = (W - 2 * PAD) / (maxX - minX || 1);
  const sy = (H - 2 * PAD) / (maxY - minY || 1);
  const s = Math.min(sx, sy);
  const ox = (W - (maxX - minX) * s) / 2 - minX * s;
  const oy = (H + (maxY - minY) * s) / 2 + minY * s;
  const P = (x: number, y: number) => ({ px: ox + x * s, py: oy - y * s });
  const nodeById = new Map(model.nodes.map((n) => [n.id, n]));

  // garis dimensi horizontal di bawah
  const dimY = H - 18;
  const gridXs = Array.from(new Set(model.nodes.map((n) => +n.x.toFixed(3)))).sort((a, b) => a - b);

  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", border: "1px solid #bbb", background: "#fff" }}>
        <rect x={0} y={0} width={W} height={H} fill="#fff" />
        {/* grid bantu */}
        {gridXs.map((gx) => {
          const p = P(gx, minY);
          return <line key={`g${gx}`} x1={p.px} y1={12} x2={p.px} y2={H - 30} stroke="#e2e2e2" strokeWidth={0.8} strokeDasharray="4 3" />;
        })}
        {/* anggota */}
        {model.members.map((m) => {
          const a = nodeById.get(m.ni); const b = nodeById.get(m.nj);
          if (!a || !b) return null;
          const p1 = P(a.x, a.y); const p2 = P(b.x, b.y);
          return (
            <g key={m.id}>
              <line x1={p1.px} y1={p1.py} x2={p2.px} y2={p2.py} stroke="#111" strokeWidth={1.8} />
              <text x={(p1.px + p2.px) / 2 + 3} y={(p1.py + p2.py) / 2 - 3} fontSize={6.5} fill="#333">{m.section_id}</text>
            </g>
          );
        })}
        {/* tumpuan */}
        {model.nodes.filter((n) => n.restraint.some(Boolean)).map((n) => {
          const p = P(n.x, n.y);
          return <polygon key={n.id} points={`${p.px},${p.py} ${p.px - 5},${p.py + 9} ${p.px + 5},${p.py + 9}`} fill="#111" />;
        })}
        {/* label sumbu */}
        {model.nodes.filter((n) => n.restraint.some(Boolean)).map((n) => {
          const p = P(n.x, n.y);
          return <text key={`l${n.id}`} x={p.px} y={p.py + 18} fontSize={6} textAnchor="middle" fill="#666">{n.id}</text>;
        })}
        {/* dimensi antar grid */}
        {gridXs.slice(1).map((gx, i) => {
          const x0 = P(gridXs[i], 0).px; const x1 = P(gx, 0).px;
          return (
            <g key={`d${gx}`}>
              <line x1={x0} y1={dimY} x2={x1} y2={dimY} stroke="#111" strokeWidth={0.7} />
              <line x1={x0} y1={dimY - 4} x2={x0} y2={dimY + 4} stroke="#111" strokeWidth={0.7} />
              <line x1={x1} y1={dimY - 4} x2={x1} y2={dimY + 4} stroke="#111" strokeWidth={0.7} />
              <text x={(x0 + x1) / 2} y={dimY - 5} fontSize={6.5} textAnchor="middle" fill="#111">
                {fmtID(gx - gridXs[i], 2)} m
              </text>
            </g>
          );
        })}
        {/* skala */}
        <g>
          <line x1={16} y1={H - 12} x2={16 + s * 2} y2={H - 12} stroke="#111" strokeWidth={1.2} />
          <text x={16} y={H - 16} fontSize={6} fill="#111">0</text>
          <text x={16 + s * 2} y={H - 16} fontSize={6} textAnchor="end" fill="#111">2 m</text>
        </g>
        <text x={W - 12} y={14} fontSize={7} textAnchor="end" fill="#555">DENAH UMUM — tampak atas, tanpa skala tetap (diukur dari gambar)</text>
      </svg>
      <div style={{ fontSize: 8, color: "#555", marginTop: 5 }}>
        Gambar dibangkitkan dari koordinat nodal sebenarnya. Dimensi antar grid dalam meter.
        {model.dimension === "3D" && " Model 3D diproyeksikan ke bidang XY (x, y)."}
      </div>
    </>
  );
}

function DocSection({ model }: { model: StructuralModel }) {
  const W = 680, H = 340, PAD = 44;
  const xs = model.nodes.map((n) => n.x);
  const ys = model.nodes.map((n) => n.y);
  const minX = Math.min(...xs, 0), maxX = Math.max(...xs, 1);
  const minY = Math.min(...ys, 0), maxY = Math.max(...ys, 1);
  const s = Math.min((W - 2 * PAD) / (maxX - minX || 1), (H - 2 * PAD) / (maxY - minY || 1));
  const ox = (W - (maxX - minX) * s) / 2 - minX * s;
  const oy = (H + (maxY - minY) * s) / 2 + minY * s;
  const P = (x: number, y: number) => ({ px: ox + x * s, py: oy - y * s });
  const nodeById = new Map(model.nodes.map((n) => [n.id, n]));
  const levels = Array.from(new Set(model.nodes.map((n) => +n.y.toFixed(3)))).sort((a, b) => a - b);

  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", border: "1px solid #bbb", background: "#fff" }}>
        <rect width={W} height={H} fill="#fff" />
        {/* garis level */}
        {levels.map((ly) => {
          const p = P(Math.min(...xs), ly);
          return (
            <g key={`lv${ly}`}>
              <line x1={14} y1={p.py} x2={W - 14} y2={p.py} stroke="#e4e4e4" strokeDasharray="3 3" strokeWidth={0.7} />
              <text x={18} y={p.py - 3} fontSize={6.2} fill="#777">+{fmtID(ly, 2)} m</text>
            </g>
          );
        })}
        {model.members.map((m) => {
          const a = nodeById.get(m.ni); const b = nodeById.get(m.nj);
          if (!a || !b) return null;
          const p1 = P(a.x, a.y); const p2 = P(b.x, b.y);
          const isVertical = Math.abs(b.y - a.y) > Math.abs(b.x - a.x);
          return <line key={m.id} x1={p1.px} y1={p1.py} x2={p2.px} y2={p2.py}
            stroke={isVertical ? "#333" : "#111"} strokeWidth={isVertical ? 2.4 : 1.8} />;
        })}
        {model.nodes.filter((n) => n.restraint.some(Boolean)).map((n) => {
          const p = P(n.x, n.y);
          return <polygon key={n.id} points={`${p.px},${p.py} ${p.px - 5},${p.py + 9} ${p.px + 5},${p.py + 9}`} fill="#111" />;
        })}
        {/* dimensi tinggi total */}
        {(() => {
          const x = W - 24;
          const y0 = P(0, minY).py; const y1 = P(0, maxY).py;
          return (
            <g>
              <line x1={x} y1={y0} x2={x} y2={y1} stroke="#111" strokeWidth={0.7} />
              <line x1={x - 4} y1={y0} x2={x + 4} y2={y0} stroke="#111" strokeWidth={0.7} />
              <line x1={x - 4} y1={y1} x2={x + 4} y2={y1} stroke="#111" strokeWidth={0.7} />
              <text x={x + 7} y={(y0 + y1) / 2} fontSize={6.5} fill="#111" transform={`rotate(90 ${x + 7} ${(y0 + y1) / 2})`} textAnchor="middle">
                {fmtID(maxY - minY, 2)} m
              </text>
            </g>
          );
        })()}
        <text x={W - 12} y={14} fontSize={7} textAnchor="end" fill="#555">POTONGAN MEMANJANG — proyeksi XY</text>
      </svg>
      <div style={{ fontSize: 8, color: "#555", marginTop: 5 }}>
        Level elevasi ditandai. Garis tebal = kolom; garis tipis = balok.
      </div>
    </>
  );
}

function DocSectionSchedule({ model, schedule, totals }: any) {
  return (
    <>
      <div style={h2}>Rekap per Penampang</div>
      <Table head={["Penampang", "Material", "Jml", "Panjang (m)", "Volume (m³)", "Massa (kg)", "Berat (kN)"]}
        rows={schedule.map((r: any) => [
          r.sectionId, r.materialId, r.count,
          fmtID(r.totalLength), fmtID(r.volume, 3), fmtID(r.mass, 1), fmtID(r.weight / 1000, 2),
        ])} />
      <div style={h2}>Total Proyek</div>
      <KV rows={[
        ["Total panjang", `${fmtID(totals.totalLength)} m`],
        ["Total volume", `${fmtID(totals.volume, 3)} m³`],
        ["Total massa", `${fmtID(totals.mass, 1)} kg`],
        ["Total berat", `${fmtID(totals.weight / 1000, 2)} kN`],
        ["Volume beton", `${fmtID(totals.concreteVolume, 3)} m³`],
        ["Massa baja", `${fmtID(totals.steelMass, 1)} kg`],
      ]} />
      <div style={{ fontSize: 8, color: "#900", marginTop: 8, border: "1px solid #c99", background: "#fdf0f0", padding: 6 }}>
        Volume dihitung dari luas penampang × panjang antar nodal. <b>Belum termasuk</b> bekisting,
        tulangan, sambungan, atau faktor susut/waste. Harga satuan dan BOQ belum disediakan —
        harga harus berasal dari basis data harga resmi pengguna.
      </div>
    </>
  );
}

function DocBimSchedule({ model, q, totals }: any) {
  return (
    <>
      <div style={h2}>Jadwal Elemen Struktur</div>
      <Table head={["ID", "Tipe", "Penampang", "Material", "L (m)", "A (m²)", "V (m³)", "Massa (kg)"]}
        rows={q.map((r: any) => [
          r.id, r.type, r.sectionId, r.materialId,
          fmtID(r.length, 2), r.area.toExponential(2), fmtID(r.volume, 3), fmtID(r.mass, 1),
        ])} />
      <div style={h2}>Rekap</div>
      <KV rows={[
        ["Jumlah elemen", String(q.length)],
        ["Total volume", `${fmtID(totals.volume, 3)} m³`],
        ["Total massa", `${fmtID(totals.mass, 1)} kg`],
        ["Total berat", `${fmtID(totals.weight / 1000, 2)} kN`],
      ]} />
      <div style={{ fontSize: 8, color: "#555", marginTop: 8 }}>
        Jadwal BIM ini diturunkan dari model struktur (bukan objek BIM arsitektur lengkap).
        Atribut tipe/penampang/material berasal dari data model yang sebenarnya.
      </div>
    </>
  );
}

function DocStandards({ standards }: { standards: Standard[] }) {
  return (
    <>
      <div style={h2}>Register Standar</div>
      <Table head={["Kode", "Judul", "Edisi", "Domain", "Status Validasi", "Catatan"]}
        rows={standards.map((s) => [s.code, s.title, s.edition, s.domain, s.validation_status.toUpperCase(), s.notes || "—"])} />
      <div style={{ fontSize: 8, color: "#900", marginTop: 8, border: "1px solid #c99", background: "#fdf0f0", padding: 6 }}>
        Tidak ada standar yang diaktifkan secara otomatis. Status <b>planned</b>/<b>partial</b> berarti
        pemeriksaan desain belum lengkap dan tidak boleh dianggap memenuhi kode.
      </div>
    </>
  );
}

function DocWorkspaceCatalog({ workspaces }: { workspaces: Workspace[] }) {
  const counts = workspaces.reduce((a, w) => { a[w.status] = (a[w.status] ?? 0) + 1; return a; }, {} as Record<string, number>);
  return (
    <>
      <div style={h2}>Status 28 Workspace</div>
      <Table head={["No", "Workspace", "Kelompok", "Status"]}
        rows={workspaces.map((w) => [String(w.no).padStart(2, "0"), w.name, w.group, w.status.toUpperCase()])} />
      <div style={h2}>Rekap</div>
      <KV rows={[
        ["Tersedia", String(counts["tersedia"] ?? 0)],
        ["Sebagian", String(counts["sebagian"] ?? 0)],
        ["Visualisasi", String(counts["visualisasi"] ?? 0)],
        ["Direncanakan", String(counts["direncanakan"] ?? 0)],
        ["Tanggal laporan", nowID()],
      ]} />
    </>
  );
}
