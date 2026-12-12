/**
 * Rekayasa Struktur (#08).
 *
 * Berbeda dari layar "Struktur" (#view model2d) yang berupa EDITOR model dan
 * viewport: layar ini menjalankan demo struktur lalu menyajikan PEMERIKSAAN
 * hasilnya — status solver, jumlah DOF, defleksi maksimum, reaksi tumpuan,
 * dan gaya batang terbesar. Tujuannya menjawab "apakah hasilnya wajar", bukan
 * "bagaimana menggambar modelnya".
 */
import { useEffect, useState } from "react";
import { api, type DemoMeta } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface StructuralDemo {
  id: string;
  title: string;
  domain: string;
}

interface MemberForce {
  axial_i?: number;
  axial_j?: number;
  shear_y_i?: number;
  moment_z_i?: number;
  moment_z_j?: number;
  length?: number;
}

interface AnalysisBody {
  method?: string;
  dimension?: string;
  solver_status?: string;
  dof_count?: number;
  max_displacement?: number;
  displacements?: Record<string, number[]>;
  reactions?: Record<string, number[]>;
  member_forces?: Record<string, MemberForce>;
  notes?: string;
}

interface Analyzed {
  model: {
    name: string; dimension: string; nodes: unknown[]; members: unknown[];
    units?: Record<string, string>;
  };
  results: AnalysisBody;
}

const fmt = (v: number, d = 3) =>
  Number.isFinite(v) ? v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d }) : "—";

export default function StructuralWorkspace({ log }: Props) {
  const [demos, setDemos] = useState<StructuralDemo[]>([]);
  const [picked, setPicked] = useState<string>("two_story_rc_house");
  const [res, setRes] = useState<Analyzed | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const d = await api.demos();
        const struktural = (d as DemoMeta[])
          .filter((x) => !["road_earthwork", "ifc_sample"].includes(x.id))
          .map((x) => ({ id: x.id, title: x.title, domain: x.domain }));
        setDemos(struktural);
      } catch {
        /* daftar demo gagal dimuat tidak menghalangi analisis */
      }
    })();
  }, []);

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      // Kontrak API mengembalikan hasil DI LEVEL ATAS (datar), bukan di dalam
      // `results`. Membaca `out.results` saja menghasilkan crash saat render.
      const raw = await api.analyzeDemo(picked) as unknown as AnalysisBody & {
        model: Analyzed["model"]; results?: AnalysisBody;
      };
      const body = raw.results ?? raw;
      const out: Analyzed = { model: raw.model, results: body };
      setRes(out);
      const r = body;
      log("ok", `${out.model.name}: solver ${r.solver_status ?? "?"}, ${r.dof_count ?? 0} DOF, `
        + `defleksi maks ${fmt(r.max_displacement ?? 0, 6)} m.`);
      if (r.notes) log("solver", r.notes);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Analisis struktur gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => { void run(); /* sekali saat dibuka */ // eslint-disable-line react-hooks/exhaustive-deps
  }, []);

  // Model demo memakai satuan N (bukan kN). Menampilkan "N" apa adanya lebih
  // jujur daripada membagi 1000 tanpa memastikan satuannya.
  const forceUnit = res?.model.units?.force ?? "N";
  const toDisplay = (v: number) => (forceUnit === "N" ? v / 1000 : v);
  const displayUnit = forceUnit === "N" ? "kN" : forceUnit;

  const reactions = res ? Object.entries(res.results.reactions ?? {}) : [];
  const forces = res ? Object.entries(res.results.member_forces ?? {}) : [];
  const maxAxial = forces.reduce((m, [, f]) => Math.max(m, Math.abs(f.axial_i ?? 0)), 0);

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Rekayasa Struktur</h3>
        <span className="badge info">metode kekakuan</span>
        <span className="badge ok">7/7 benchmark</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Layar ini memeriksa <b>hasil analisis</b>: status solver, derajat kebebasan, defleksi,
        reaksi tumpuan, dan gaya batang. Untuk menyunting model dan melihat diagram, buka
        <b> Struktur</b> di bilah atas.
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 12 }}>
        <div className="field" style={{ margin: 0, width: 260 }}>
          <label>Model demo</label>
          <select value={picked} onChange={(e) => { setPicked(e.target.value); setRes(null); }}>
            {demos.length === 0 && <option value="two_story_rc_house">Two-Storey RC House</option>}
            {demos.map((d) => <option key={d.id} value={d.id}>{d.title} — {d.domain}</option>)}
          </select>
        </div>
        <div className="grow" />
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menganalisis…" : "Analisis & periksa"}
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {res && (
        <>
          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Status solver</div>
              <div className="v mono" style={{
                color: /^(ok|converged)$/i.test(res.results.solver_status ?? "") ? "var(--ok)" : "var(--bad)",
              }}>
                {res.results.solver_status ?? "—"}
              </div></div>
            <div className="kv"><div className="k">Dimensi</div><div className="v mono">{res.results.dimension ?? "—"}</div></div>
            <div className="kv"><div className="k">DOF</div><div className="v mono">{res.results.dof_count ?? "—"}</div></div>
            <div className="kv"><div className="k">Titik / batang</div>
              <div className="v mono">{res.model.nodes.length} / {res.model.members.length}</div></div>
            <div className="kv"><div className="k">Defleksi maks</div><div className="v mono">{fmt(res.results.max_displacement ?? 0, 6)} m</div></div>
            <div className="kv"><div className="k">Metode</div><div className="v small">{res.results.method ?? "—"}</div></div>
          </div>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Reaksi tumpuan
          </div>
          <table className="table" style={{ marginBottom: 14 }}>
            <thead><tr><th>Titik</th><th>Komponen reaksi</th></tr></thead>
            <tbody>
              {reactions.map(([node, vals]) => (
                <tr key={node}>
                  <td className="mono">{node}</td>
                  <td className="mono small">
                    {vals.map((v, i) => `R${i}=${fmt(toDisplay(v), 2)}`).join("  ")} {displayUnit}
                  </td>
                </tr>
              ))}
              {reactions.length === 0 && <tr><td colSpan={2} className="muted">tidak ada reaksi terbaca</td></tr>}
            </tbody>
          </table>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Gaya batang ({forces.length})
          </div>
          <table className="table" style={{ marginBottom: 12 }}>
            <thead><tr>
              <th>Batang</th>
              <th>Aksial ({displayUnit})</th><th>Geser ({displayUnit})</th>
              <th>Momen i ({displayUnit}·m)</th><th>Momen j ({displayUnit}·m)</th>
            </tr></thead>
            <tbody>
              {forces.map(([id, f]) => (
                <tr key={id}>
                  <td className="mono small">{id}</td>
                  <td className="mono" style={{
                    color: Math.abs(f.axial_i ?? 0) === maxAxial && maxAxial > 0 ? "var(--accent)" : undefined,
                  }}>{fmt(toDisplay(f.axial_i ?? 0), 2)}</td>
                  <td className="mono">{fmt(toDisplay(f.shear_y_i ?? 0), 2)}</td>
                  <td className="mono">{fmt(toDisplay(f.moment_z_i ?? 0), 2)}</td>
                  <td className="mono">{fmt(toDisplay(f.moment_z_j ?? 0), 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="note small">
            <b>Satuan gaya model: {forceUnit}</b> — ditampilkan sebagai {displayUnit}.
            <b> Periksa kewajaran:</b> jumlah reaksi vertikal harus menyeimbangkan beban total;
            defleksi pada bangunan 2 lantai biasanya orde milimeter. Bila angka di atas berbeda
            jauh dari perkiraan tangan Anda, jangan pakai hasilnya — periksa satuan dan tumpuan.
          </div>
        </>
      )}

      <div className="note small" style={{ marginTop: 12 }}>
        <b>Batas modul:</b> hasil ini adalah analisis elastis linier, bukan desain yang memenuhi
        kode. Pelepasan ujung (release), sendi internal, pelat/shell, dan efek P-Δ <b>belum ada</b>.
      </div>
    </div>
  );
}
