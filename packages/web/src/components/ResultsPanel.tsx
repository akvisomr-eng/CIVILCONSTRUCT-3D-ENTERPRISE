/**
 * Results / reporting workspace: result tables generated from the solver output,
 * plus a traceability block naming the exact method and a printable calculation
 * report. Values are formatted from live API data - nothing is fabricated.
 */
import { useMemo } from "react";
import type { AnalysisResult, DemoMeta, StructuralModel } from "../lib/api";
import { fmtID } from "../lib/calc";

type Tab = "member" | "node" | "reaction" | "modes" | "trace";

export default function ResultsPanel({
  model, result, meta, tab, setTab, onExportCsv,
}: {
  model: StructuralModel | null;
  result: AnalysisResult | null;
  meta: DemoMeta | null;
  tab: Tab;
  setTab: (t: Tab) => void;
  onExportCsv: () => void;
}) {
  const rows = useMemo(() => {
    if (!model || !result) return [];
    return model.members.map((m) => {
      const f = result.member_forces[m.id];
      return {
        id: m.id, sec: m.section_id, mat: m.material_id, L: f?.length ?? 0,
        N: f?.axial_i ?? 0,
        Vi: f?.shear_y_i ?? 0, Vj: f?.shear_y_j ?? 0,
        Mi: f?.moment_z_i ?? 0, Mj: f?.moment_z_j ?? 0,
        T: f?.torsion_i ?? 0,
      };
    });
  }, [model, result]);

  const nodeRows = useMemo(() => {
    if (!model || !result) return [];
    return model.nodes.map((n) => {
      const d = result.displacements[n.id] ?? [0, 0, 0];
      return {
        id: n.id, x: n.x, y: n.y,
        ux: d[0] ?? 0, uy: d[1] ?? 0, rz: d[2] ?? 0,
        fixed: n.restraint.some(Boolean),
        R: result.reactions[n.id],
      };
    });
  }, [model, result]);

  const rxn = useMemo(() => Object.entries(result?.reactions ?? {}).map(([id, r]) => ({
    id, Rx: r[0] ?? 0, Ry: r[1] ?? 0, Mz: r[2] ?? 0,
  })), [result]);

  const sumRy = rxn.reduce((s, r) => s + r.Ry, 0);

  return (
    <div style={{ display: "flex", height: "100%", minHeight: 0 }}>
      {/* tab strip */}
      <div style={{ width: 148, borderRight: "1px solid var(--line)", background: "var(--bg-1)", flex: "0 0 auto" }}>
        <div className="panel-head"><span>Hasil</span></div>
        {([["member", "Gaya batang"], ["node", "Perpindahan"], ["reaction", "Reaksi"], ["modes", "Data modal"], ["trace", "Keterlacakan"]] as [Tab, string][]).map(([k, label]) => (
          <div key={k} className={`tree-item ${tab === k ? "on" : ""}`} onClick={() => setTab(k)}>
            <span className="tree-label">{label}</span>
          </div>
        ))}
        <div style={{ padding: 10 }}>
          <button className="btn sm" style={{ width: "100%" }} disabled={!result} onClick={onExportCsv} title="Unduh tabel hasil sebagai CSV">
            Ekspor CSV
          </button>
        </div>
        {meta?.synthetic && (
          <div style={{ padding: "0 10px" }}>
            <div className="badge warn" style={{ display: "block", textAlign: "center", padding: 5 }}>DEMO SINTETIS</div>
          </div>
        )}
      </div>

      <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", background: "var(--bg-0)" }}>
        {!result && (
          <div className="empty" style={{ marginTop: 60 }}>
            Belum ada keluaran solver.<br />
            Pilih model demonstrasi lalu tekan <b>Jalankan analisis</b>.<br />
            <span className="muted small">Hasil muncul di sini hanya setelah solver kekakuan langsung selesai.</span>
          </div>
        )}

        {result && tab === "member" && (
          <div className="scroll-y" style={{ flex: 1 }}>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Anggota</th><th>Penampang</th><th className="num">L (m)</th>
                  <th className="num">N (kN)</th><th className="num">V_i (kN)</th><th className="num">V_j (kN)</th>
                  <th className="num">M_i (kN·m)</th><th className="num">M_j (kN·m)</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td style={{ color: "var(--accent)" }}>{r.id}</td>
                    <td>{r.sec}</td>
                    <td className="num">{r.L.toFixed(2)}</td>
                    <td className="num">{fmtID(r.N / 1000, 2)}</td>
                    <td className="num">{fmtID(r.Vi / 1000, 2)}</td>
                    <td className="num">{fmtID(r.Vj / 1000, 2)}</td>
                    <td className="num">{fmtID(r.Mi / 1000, 2)}</td>
                    <td className="num">{fmtID(r.Mj / 1000, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {result && tab === "node" && (
          <div className="scroll-y" style={{ flex: 1 }}>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Titik</th><th className="num">x</th><th className="num">y</th>
                  <th className="num">u_x (mm)</th><th className="num">u_y (mm)</th><th className="num">θ_z (×10⁻³ rad)</th><th>Tumpuan</th>
                </tr>
              </thead>
              <tbody>
                {nodeRows.map((r) => (
                  <tr key={r.id}>
                    <td style={{ color: "var(--accent)" }}>{r.id}</td>
                    <td className="num">{r.x.toFixed(2)}</td>
                    <td className="num">{r.y.toFixed(2)}</td>
                    <td className="num">{(r.ux * 1000).toFixed(4)}</td>
                    <td className="num">{(r.uy * 1000).toFixed(4)}</td>
                    <td className="num">{(r.rz * 1000).toExponential(3)}</td>
                    <td>{r.fixed ? <span className="badge ok">tertahan</span> : <span className="muted">bebas</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {result && tab === "reaction" && (
          <div className="scroll-y" style={{ flex: 1 }}>
            <table className="tbl">
              <thead>
                <tr><th>Tumpuan</th><th className="num">R_x (kN)</th><th className="num">R_y (kN)</th><th className="num">M_z (kN·m)</th></tr>
              </thead>
              <tbody>
                {rxn.map((r) => (
                  <tr key={r.id}>
                    <td style={{ color: "var(--accent)" }}>{r.id}</td>
                    <td className="num">{fmtID(r.Rx / 1000, 2)}</td>
                    <td className="num">{fmtID(r.Ry / 1000, 2)}</td>
                    <td className="num">{fmtID(r.Mz / 1000, 2)}</td>
                  </tr>
                ))}
                <tr>
                  <td style={{ color: "var(--txt-3)" }}>Σ</td>
                  <td className="num" />
                  <td className="num" style={{ color: "var(--ok)" }}>{fmtID(sumRy / 1000, 2)}</td>
                  <td />
                </tr>
              </tbody>
            </table>
            <div className="pad note small">
              Reaksi tumpuan sebagaimana dikembalikan solver (reaksi tumpuan pada struktur; R_y positif bekerja ke atas).
              Pemeriksaan keseimbangan global: ΣR_y sama dengan total beban vertikal terapan.
            </div>
          </div>
        )}

        {result && tab === "modes" && (
          <div className="scroll-y" style={{ flex: 1 }}>
            {result.frequencies_hz?.length ? (
              <table className="tbl">
                <thead><tr><th>Mode</th><th className="num">Frekuensi (Hz)</th><th className="num">Periode (s)</th></tr></thead>
                <tbody>
                  {result.frequencies_hz.map((f, i) => (
                    <tr key={i}>
                      <td style={{ color: "var(--accent)" }}>{i + 1}</td>
                      <td className="num">{f.toFixed(4)}</td>
                      <td className="num">{(1 / f).toFixed(5)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div className="empty">
                Tidak ada data modal pada proses ini.<br />
                Aktifkan <b>Analisis modal</b> di panel properti lalu jalankan ulang.
              </div>
            )}
          </div>
        )}

        {result && tab === "trace" && (
          <div className="pad scroll-y" style={{ flex: 1 }}>
            <div className="kv-grid" style={{ marginBottom: 12 }}>
              <div className="kv"><div className="k">Solver</div><div className="v" style={{ fontSize: 11 }}>Kekakuan langsung</div></div>
              <div className="kv"><div className="k">Metode</div><div className="v" style={{ fontSize: 10 }}>{result.method}</div></div>
              <div className="kv"><div className="k">Status</div><div className="v" style={{ color: result.solver_status === "converged" ? "var(--ok)" : "var(--bad)", fontSize: 12 }}>{result.solver_status}</div></div>
              <div className="kv"><div className="k">DOF</div><div className="v">{result.dof_count}</div></div>
              <div className="kv"><div className="k">Dimensi</div><div className="v">{result.dimension}</div></div>
              <div className="kv"><div className="k">δ maks</div><div className="v">{(result.max_displacement * 1000).toFixed(4)} mm</div></div>
            </div>

            <table className="tbl" style={{ marginBottom: 12 }}>
              <thead><tr><th>Masukan</th><th>Nilai yang dipakai</th></tr></thead>
              <tbody>
                <tr><td>Model</td><td>{model?.name}</td></tr>
                <tr><td>Satuan</td><td>panjang m · gaya N</td></tr>
                <tr><td>Titik nodal</td><td>{model?.nodes.length}</td></tr>
                <tr><td>Anggota</td><td>{model?.members.length}</td></tr>
                <tr><td>Tipe elemen</td><td>{Array.from(new Set(model?.members.map((m) => m.type))).join(", ")}</td></tr>
                <tr><td>Material</td><td>{model?.materials.map((m) => `${m.id} (E=${(m.E / 1e9).toFixed(1)} GPa)`).join("; ")}</td></tr>
                <tr><td>Kondisi batas</td><td>{model?.nodes.filter((n) => n.restraint.some(Boolean)).length} titik tertahan</td></tr>
                <tr><td>Kasus / pola beban</td><td>{model?.member_loads.map((l) => `${l.type}@${l.member_id}`).concat(model?.nodal_loads.map((l) => `nodal@${l.node_id}`) ?? []).join(", ") || "tidak ada"}</td></tr>
                <tr><td>Standar desain</td><td>tidak berlaku — analisis saja (tanpa pemeriksaan desain kode)</td></tr>
                <tr><td>Mesh</td><td>tidak berlaku — formulasi elemen rangka/truss kekakuan konsisten</td></tr>
                <tr><td>Konvergensi</td><td><span style={{ color: result.solver_status === "converged" ? "var(--ok)" : "var(--bad)" }}>{result.solver_status}</span> (solusi langsung, tanpa iterasi)</td></tr>
              </tbody>
            </table>

            <div className="note small" style={{ marginBottom: 8 }}>{result.notes}</div>
            <div className="note warn small" style={{ marginBottom: 8 }}>
              Klasifikasi: <b>ANALISIS NUMERIK PENDAHULUAN</b>. Hasil solver dapat dilacak
              (metode, material, geometri, kondisi batas, beban, konvergensi). Pemeriksaan desain
              berbasis kode (kekuatan, stabilitas, kelayakan layan menurut SNI/standar lain) adalah
              modul terpisah dan TIDAK termasuk di sini. Semua konstruksi nyata memerlukan tinjauan engineer.
            </div>
            {result.metadata && Object.keys(result.metadata).length > 0 && (
              <div className="mono small muted" style={{ lineHeight: 1.7, whiteSpace: "pre-wrap" }}>
                {JSON.stringify(result.metadata, null, 2)}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
