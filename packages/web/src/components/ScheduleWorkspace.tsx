/**
 * Penjadwalan & 4D (#19).
 *
 * Dulu layar ini menampilkan jadwal contoh yang tidak berubah. Sekarang CPM
 * dihitung dari aktivitas yang Anda masukkan: durasi, pendahulu (FS/SS/FF/SF),
 * sumber daya, dan biaya.
 *
 * Jalur kritis adalah keluaran mesin, bukan tebakan layar. Bila ada siklus
 * (A menunggu B dan B menunggu A), server menolak — dan itu memang harus.
 */
import { useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface Act {
  id: string; name: string; duration: number;
  pred: string;   // "A:FS" gaya ringkas, boleh kosong
  resources: string; // "pekerja=2;alat=1"
  cost: number;
}
interface ActResult {
  id: string; name: string; duration: number;
  es: number; ef: number; ls: number; lf: number;
  total_float: number; free_float: number; critical: boolean;
}
interface CpmResult {
  activities: ActResult[];
  project_duration?: number; critical_path?: string[];
  notes?: string[];
}

const DEMO: Act[] = [
  { id: "A", name: "Galian tanah", duration: 5, pred: "", resources: "pekerja=4", cost: 25000000 },
  { id: "B", name: "Pondasi telapak", duration: 8, pred: "A:FS", resources: "pekerja=6", cost: 85000000 },
  { id: "C", name: "Kolom lantai 1", duration: 6, pred: "B:FS", resources: "pekerja=5", cost: 62000000 },
];

const parsePred = (s: string): [string, string, number][] => {
  const out: [string, string, number][] = [];
  for (const part of s.split(/[,;]+/).map((x) => x.trim()).filter(Boolean)) {
    const [id, type = "FS", lag = "0"] = part.split(":").map((x) => x.trim());
    if (!id) throw new Error(`Pendahulu "${part}" tidak punya id`);
    const t = type.toUpperCase();
    if (!["FS", "SS", "FF", "SF"].includes(t)) {
      throw new Error(`Jenis pendahulu "${type}" tidak dikenal (FS/SS/FF/SF)`);
    }
    const lagN = Number(lag);
    if (!Number.isFinite(lagN)) throw new Error(`Lag "${lag}" bukan angka`);
    out.push([id, t, lagN]);
  }
  return out;
};

const parseRes = (s: string): Record<string, number> => {
  const out: Record<string, number> = {};
  for (const part of s.split(/[,;]+/).map((x) => x.trim()).filter(Boolean)) {
    const [k, v] = part.split("=").map((x) => x.trim());
    if (!k || v === undefined) throw new Error(`Sumber daya "${part}" harus berbentuk nama=jumlah`);
    const n = Number(v);
    if (!Number.isFinite(n)) throw new Error(`Jumlah sumber daya "${v}" bukan angka`);
    out[k] = n;
  }
  return out;
};

export default function ScheduleWorkspace({ log }: Props) {
  const [rows, setRows] = useState<Act[]>(DEMO);
  const [res, setRes] = useState<CpmResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const setRow = (i: number, patch: Partial<Act>) =>
    setRows((r) => r.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const activities = rows.map((r) => ({
        id: r.id, name: r.name, duration: r.duration,
        predecessors: parsePred(r.pred),
        resources: parseRes(r.resources),
        cost: r.cost,
      }));
      const r = await api.scheduleCompute<CpmResult>({ activities, project_start: 0 });
      setRes(r);
      const krit = (r.critical_path ?? []).join(" → ");
      log("ok", `CPM: ${activities.length} aktivitas${krit ? `, jalur kritis ${krit}` : ""}.`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Perhitungan CPM gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Penjadwalan &amp; 4D</h3>
        <span className="badge info">CPM dari aktivitas Anda</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Durasi dalam hari. Pendahulu ditulis <span className="mono">A:FS</span> — jenis
        FS/SS/FF/SF, boleh dengan lag <span className="mono">A:FS:2</span>. Jalur kritis
        dihitung mesin; bila ada siklus, server menolak dan itu disampaikan apa adanya.
      </div>

      <table className="table small" style={{ marginBottom: 12 }}>
        <thead>
          <tr><th>ID</th><th>Nama pekerjaan</th><th>Durasi (hari)</th><th>Pendahulu</th><th>Sumber daya</th><th>Biaya (Rp)</th></tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td><input value={r.id} aria-label="id aktivitas" onChange={(e) => setRow(i, { id: e.target.value })} style={{ width: 54 }} /></td>
              <td><input value={r.name} aria-label="nama pekerjaan" onChange={(e) => setRow(i, { name: e.target.value })} style={{ width: "100%" }} /></td>
              <td><input type="number" value={r.duration} aria-label="durasi" onChange={(e) => setRow(i, { duration: Number(e.target.value) })} style={{ width: 80 }} /></td>
              <td><input value={r.pred} aria-label="pendahulu" onChange={(e) => setRow(i, { pred: e.target.value })} style={{ width: 90, fontFamily: "var(--mono)" }} /></td>
              <td><input value={r.resources} aria-label="sumber daya" onChange={(e) => setRow(i, { resources: e.target.value })} style={{ width: 120, fontFamily: "var(--mono)" }} /></td>
              <td><input type="number" value={r.cost} aria-label="biaya" onChange={(e) => setRow(i, { cost: Number(e.target.value) })} style={{ width: 120 }} /></td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="row wrap" style={{ gap: 10, marginBottom: 12 }}>
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Hitung CPM"}
        </button>
        <button className="btn" onClick={() => setRows((r) => [...r, { id: "", name: "", duration: 1, pred: "", resources: "", cost: 0 }])}>
          Tambah aktivitas
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {res && (
        <>
          {res.project_duration !== undefined && (
            <div className="kv-grid" style={{ marginBottom: 12 }}>
              <div className="kv"><div className="k">Durasi proyek</div><div className="v mono">{res.project_duration} hari</div></div>
              <div className="kv"><div className="k">Aktivitas kritis</div><div className="v mono">{res.activities.filter((a) => a.critical).length}</div></div>
            </div>
          )}
          <table className="table small">
            <thead>
              <tr><th>ID</th><th>Pekerjaan</th><th>Durasi</th><th>ES</th><th>EF</th><th>LS</th><th>LF</th><th>Float</th><th>Kritis</th></tr>
            </thead>
            <tbody>
              {res.activities.map((a) => (
                <tr key={a.id} style={{ fontWeight: a.critical ? 600 : 400 }}>
                  <td className="mono">{a.id}</td>
                  <td>{a.name}</td>
                  <td className="mono">{a.duration}</td>
                  <td className="mono">{a.es}</td>
                  <td className="mono">{a.ef}</td>
                  <td className="mono">{a.ls}</td>
                  <td className="mono">{a.lf}</td>
                  <td className="mono">{a.total_float}</td>
                  <td style={{ color: a.critical ? "var(--bad)" : "var(--muted)" }}>{a.critical ? "ya" : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {res.notes && res.notes.length > 0 && (
            <ul className="small muted" style={{ margin: "8px 0 0 18px" }}>
              {res.notes.map((n, i) => <li key={i}>{n}</li>)}
            </ul>
          )}
        </>
      )}
    </div>
  );
}
