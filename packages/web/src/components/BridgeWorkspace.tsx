/**
 * Rekayasa Jembatan (#15).
 *
 * Berbeda dari #08 (Rekayasa Struktur: model sembarang, editor penuh): layar
 * ini menjalankan model jembatan 4 bentang menerus yang sudah ada dan
 * menampilkan hasil analisisnya — momen tumpuan, defleksi, reaksi — supaya
 * perilaku menerus terlihat. Ini BUKAN modul desain jembatan.
 */
import { useEffect, useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface MemberForce {
  moment_z_i?: number;
  moment_z_j?: number;
  shear_y_i?: number;
  shear_y_j?: number;
  axial_i?: number;
  axial_j?: number;
  length?: number;
}

interface Analysis {
  method?: string;
  dimension?: string;
  solver_status?: string;
  dof_count?: number;
  displacements?: Record<string, number[]>;
  reactions?: Record<string, number[]>;
  member_forces?: Record<string, MemberForce>;
  max_displacement?: number;
  notes?: string;
}

const fmt = (v: number, d = 2) => v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });

/** Model demo memakai satuan N.m; layar menampilkan kNm agar terbaca. */
const kNm = (v: number) => v / 1000;
const kN = (v: number) => v / 1000;

export default function BridgeWorkspace({ log }: Props) {
  const [res, setRes] = useState<Analysis | null>(null);
  const [model, setModel] = useState<{ name: string; nodes: number; members: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const out = await api.analyzeDemo("multi_span_bridge");
      const o = out as unknown as { model?: { name: string; nodes?: unknown[]; members?: unknown[] }; results?: Analysis } & Analysis;
      const results = o.results ?? o;
      setRes(results);
      if (o.model) {
        setModel({
          name: o.model.name,
          nodes: Array.isArray(o.model.nodes) ? o.model.nodes.length : 0,
          members: Array.isArray(o.model.members) ? o.model.members.length : 0,
        });
      }
      const nForce = Object.keys(results.member_forces ?? {}).length;
      log("ok", `Jembatan 4 bentang dianalisis: ${nForce} batang dengan gaya (${results.solver_status ?? "?"}).`);
      log("solver", `Defleksi maks ${fmt(results.max_displacement ?? 0, 6)} m, ${results.dof_count ?? 0} DOF (satuan gaya model: N).`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Analisis jembatan gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => { void run(); /* sekali saat layar dibuka */ // eslint-disable-line react-hooks/exhaustive-deps
  }, []);

  const moments = Object.entries(res?.member_forces ?? {}).map(([id, f]) => ({ id, ...f }));
  const maxAbs = moments.reduce(
    (m, f) => Math.max(m, Math.abs(f.moment_z_i ?? 0), Math.abs(f.moment_z_j ?? 0)), 0) || 1;

  const maxDisp = res?.max_displacement ?? 0;

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Rekayasa Jembatan</h3>
        <span className="badge info">4 bentang menerus</span>
        <span className="badge warn">desain jembatan belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Model jembatan 4 × 20 m menerus dianalisis dengan metode kekakuan yang sama seperti #08.
        <b> Ini bukan modul desain jembatan</b>: tidak ada prategang, pembebanan lalu lintas
        sesuai standar, atau pemeriksaan kegempaan jembatan.
      </div>

      <div className="row" style={{ marginBottom: 12 }}>
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menganalisis…" : "Analisis ulang"}
        </button>
        {model && (
          <span className="small muted" style={{ marginLeft: 10, alignSelf: "center" }}>
            {model.name} · {model.nodes} titik · {model.members} batang
          </span>
        )}
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {res && (
        <>
          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Defleksi maks</div><div className="v mono">{fmt(maxDisp, 6)} m</div></div>
            <div className="kv"><div className="k">Batang</div><div className="v mono">{moments.length}</div></div>
            <div className="kv"><div className="k">Momen terbesar</div><div className="v mono">{fmt(kNm(maxAbs), 1)} kNm</div></div>
            <div className="kv"><div className="k">Tumpuan</div><div className="v mono">{res.reactions ? Object.keys(res.reactions).length : 0}</div></div>
          </div>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Momen ujung per batang (kNm)
          </div>
          <table className="table" style={{ marginBottom: 12 }}>
            <thead><tr><th>Batang</th><th>M i (kNm)</th><th>M j (kNm)</th><th>Aksial (kN)</th><th /></tr></thead>
            <tbody>
              {moments.map((f) => (
                <tr key={f.id}>
                  <td className="mono small">{f.id}</td>
                  <td className="mono">{fmt(kNm(f.moment_z_i ?? 0), 1)}</td>
                  <td className="mono">{fmt(kNm(f.moment_z_j ?? 0), 1)}</td>
                  <td className="mono">{f.axial_i === undefined ? "—" : fmt(kN(f.axial_i), 1)}</td>
                  <td style={{ width: 90 }}>
                    <div style={{ height: 6, background: "var(--line)" }}>
                      <div style={{
                        height: 6, width: `${Math.min(100, (Math.abs(f.moment_z_i ?? 0) / maxAbs) * 100)}%`,
                        background: (f.moment_z_i ?? 0) >= 0 ? "var(--accent)" : "var(--bad)",
                      }} />
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      <div className="note small">
        <b>Batas modul:</b> beban lalu lintas bersifat ilustratif, bukan pembebanan standar
        jembatan. Prategang, gelagar komposit, penurunan tumpuan, dan ketahanan gempa
        jembatan <b>belum ada</b>. Untuk jembatan nyata, gunakan standar beban jembatan yang
        berlaku dan engineer berlisensi.
      </div>
    </div>
  );
}
