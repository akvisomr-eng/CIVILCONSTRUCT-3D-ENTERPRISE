/**
 * Survei Tanah & Rekayasa Geospasial (#02).
 *
 * Yang ditampilkan hanya yang dapat dihitung dari titik survei yang Anda
 * masukkan: cakupan, statistik elevasi, dan luas/perimeter batas (shoelace).
 * Tidak ada koreksi geoid, proyeksi peta, atau reduksi sudut — dan itu
 * dinyatakan, bukan disembunyikan.
 */
import { useMemo, useState } from "react";
import { api } from "../lib/api";
import ContourMap, { type DtmResult } from "./ContourMap";
import EarthworkSection from "./EarthworkSection";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface AgentReport {
  module: string; title: string; role: string;
  findings: { key: string; label: string; value: string | number; unit: string; clause: string; level: string; detail: string }[];
  advice: { action: string; rationale: string; priority: number; clause: string }[];
  report: { summary_client: string; summary_technical: string; disclaimer: string; standards: string[] };
}

interface BoundaryResult {
  area: number;
  perimeter: number;
  z_stats?: { n: number; min: number; max: number; mean: number; range: number } | null;
  point_count: number;
}

const DEFAULT_POINTS = `0,0\n30,0\n30,24\n0,24`;
const DEFAULT_ELEV = `12.40\n12.85\n12.62\n12.20\n12.95\n12.55`;

export default function SurveyWorkspace({ log }: Props) {
  const [pointsText, setPointsText] = useState(DEFAULT_POINTS);
  const [elevText, setElevText] = useState(DEFAULT_ELEV);
  const [boundary, setBoundary] = useState<BoundaryResult | null>(null);
  const [dtm, setDtm] = useState<DtmResult | null>(null);
  const [gridZ, setGridZ] = useState<number[][] | null>(null);
  const [agent, setAgent] = useState<AgentReport | null>(null);
  const [agentErr, setAgentErr] = useState<string | null>(null);
  const [levels, setLevels] = useState(6);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const parsePoints = (): number[][] => {
    const rows = pointsText.split("\n").map((l) => l.trim()).filter(Boolean);
    const pts = rows.map((l) => {
      const parts = l.split(/[,;\s]+/).map(Number);
      if (parts.length < 2 || parts.some((v) => !Number.isFinite(v))) {
        throw new Error(`Baris "${l}" bukan pasangan x,y yang sah`);
      }
      return [parts[0], parts[1]];
    });
    if (pts.length < 3) throw new Error("Batas butuh minimal 3 titik");
    return pts;
  };

  const parseElev = (): number[] => {
    const vals = elevText.split(/[\n,;\s]+/).map((s) => s.trim()).filter(Boolean).map(Number);
    if (vals.length === 0 || vals.some((v) => !Number.isFinite(v))) {
      throw new Error("Elevasi harus berupa angka, satu per baris");
    }
    return vals;
  };

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const pts = parsePoints();
      const elev = parseElev();
      const payload = {
        polygon: pts,
        z: elev,
        x0: 0, y0: 0,
        dx: Math.max(1, Math.abs(Math.max(...pts.map((p) => p[0])) - Math.min(...pts.map((p) => p[0]))) / Math.max(1, Math.sqrt(elev.length) | 0)),
        dy: Math.max(1, Math.abs(Math.max(...pts.map((p) => p[1])) - Math.min(...pts.map((p) => p[1]))) / Math.max(1, Math.sqrt(elev.length) | 0)),
      };
      const r = await api.surveyBoundary<BoundaryResult>(payload);
      setBoundary(r);
      const zs = r.z_stats;
      log("ok", `Batas ${r.area.toFixed(2)} m², keliling ${r.perimeter.toFixed(2)} m.`);
      if (zs) log("solver", `Elevasi ${zs.n} titik: min ${zs.min}, maks ${zs.max}, rata-rata ${zs.mean} m.`);

      setDtm(null); setGridZ(null); setAgent(null); setAgentErr(null);

      // Kontur memakai elevasi yang Anda ketik. Bila jumlahnya mengisi bujur
      // sangkar (n x n), ia dibentuk menjadi grid teratur; bila tidak, kontur
      // tidak dipaksakan — data yang tidak membentuk grid tidak boleh ditebak.
      const n = Math.floor(Math.sqrt(elev.length));
      if (n >= 2 && n * n === elev.length) {
        const z: number[][] = [];
        for (let iy = 0; iy < n; iy += 1) {
          z.push(elev.slice(iy * n, iy * n + n));
        }
        const gridW = Math.max(...pts.map((q) => q[0])) - Math.min(...pts.map((q) => q[0]));
        const gridH = Math.max(...pts.map((q) => q[1])) - Math.min(...pts.map((q) => q[1]));
        const d = await api.dtm<DtmResult>({
          grid: { x0: 0, y0: 0, dx: gridW / (n - 1), dy: gridH / (n - 1), z },
          levels,
        });
        setDtm(d);
        setGridZ(z);
        log("solver", `Kontur ${d.levels.length} lapis; kemiringan maks ${d.slope.max_deg.toFixed(1)}°.`);
      } else {
        log("warn", `Kontur butuh elevasi berjumlah n² (4, 9, 16, …); Anda mengisi ${elev.length}.`);
      }

      try {
        const rep = await api.agentRun<AgentReport>("survey", { engine: r, inputs: { titik: r.point_count } });
        setAgent(rep);
        log("info", `Agen survei: ${rep.findings.length} temuan, ${rep.advice.length} saran.`);
      } catch (e) {
        setAgentErr((e as Error).message);
        log("warn", `Analisa agen tidak tersedia: ${(e as Error).message}`);
      }
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Perhitungan survei gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Survei Tanah &amp; Rekayasa Geospasial</h3>
        <span className="badge info">koordinat lokal</span>
        <span className="badge warn">proyeksi peta belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Titik batas dan elevasi di bawah adalah <b>data Anda</b> (nilai awal = contoh sintetis).
        Luas dan keliling dihitung dengan rumus shoelace pada koordinat lokal yang Anda isi.
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 12 }}>
        <div className="field" style={{ margin: 0 }}>
          <label>Batas lahan — x,y per baris (m)</label>
          <textarea rows={6} value={pointsText} aria-label="Titik batas"
            onChange={(e) => { setPointsText(e.target.value); setBoundary(null); }}
            style={{ width: "100%", fontFamily: "var(--mono)", fontSize: 11 }} />
        </div>
        <div className="field" style={{ margin: 0 }}>
          <label>Elevasi titik ukur — satu per baris (m)</label>
          <textarea rows={6} value={elevText} aria-label="Elevasi"
            onChange={(e) => { setElevText(e.target.value); setBoundary(null); }}
            style={{ width: "100%", fontFamily: "var(--mono)", fontSize: 11 }} />
        </div>
      </div>

      <div className="row" style={{ marginBottom: 12 }}>
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Hitung luas & elevasi"}
        </button>
        <label className="small muted" style={{ display: "flex", alignItems: "center", gap: 6 }}>
          Lapis kontur
          <input type="number" min={2} max={40} value={levels} aria-label="Jumlah lapis kontur"
            onChange={(e) => setLevels(Math.min(40, Math.max(2, Number(e.target.value) || 6)))}
            style={{ width: 64 }} />
        </label>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {boundary && (
        <div className="kv-grid" style={{ marginBottom: 14 }}>
          <div className="kv"><div className="k">Luas batas</div><div className="v mono">{boundary.area.toFixed(2)} m²</div></div>
          <div className="kv"><div className="k">Keliling</div><div className="v mono">{boundary.perimeter.toFixed(2)} m</div></div>
          {boundary.z_stats && (
            <>
              <div className="kv"><div className="k">Titik elevasi</div><div className="v mono">{boundary.z_stats.n}</div></div>
              <div className="kv"><div className="k">Elevasi min / maks</div><div className="v mono">{boundary.z_stats.min} / {boundary.z_stats.max} m</div></div>
              <div className="kv"><div className="k">Elevasi rata-rata</div><div className="v mono">{boundary.z_stats.mean} m</div></div>
            </>
          )}
        </div>
      )}

      {dtm && (
        <section style={{ marginBottom: 16 }}>
          <h4 style={{ margin: "0 0 6px" }}>Bentuk lahan — kontur dari elevasi Anda</h4>
          <ContourMap dtm={dtm} />
          <h4 style={{ margin: "12px 0 6px" }}>Penampang tanah asli (baris tengah)</h4>
          {gridZ && gridZ.length > 0 ? (
            <EarthworkSection
              existing={gridZ[Math.floor(gridZ.length / 2)]}
              dx={dtm.dx}
              label="Penampang tanah asli"
            />
          ) : null}
        </section>
      )}

      {agentErr && (
        <div className="note small" style={{ borderColor: "var(--warn)", marginBottom: 12 }}>
          Analisa agen tidak tersedia: {agentErr}. Hasil mesin di atas tetap sah.
        </div>
      )}

      {agent && (
        <section className="agent-report" style={{ marginBottom: 16 }}>
          <div className="row" style={{ justifyContent: "space-between", alignItems: "baseline" }}>
            <h4 style={{ margin: 0 }}>Agen modul — {agent.title}</h4>
            <button className="btn" onClick={() => window.print()}>Cetak laporan</button>
          </div>
          <p className="small muted" style={{ marginTop: 4 }}>{agent.role}</p>
          {agent.advice.length > 0 && (
            <div className="note small" style={{ borderColor: "var(--warn)", marginBottom: 10 }}>
              <b>{agent.advice.length} catatan:</b>
              <ul style={{ margin: "6px 0 0 18px", padding: 0 }}>
                {agent.advice.map((a, i) => (
                  <li key={i} style={{ marginBottom: 4 }}>{a.action} <span className="muted">{a.rationale}</span></li>
                ))}
              </ul>
            </div>
          )}
          <div className="report-two-part">
            <div>
              <h5>Ringkasan untuk klien</h5>
              <p>{agent.report.summary_client}</p>
            </div>
            <div>
              <h5>Lampiran teknis</h5>
              <p className="small">{agent.report.summary_technical}</p>
              <table className="table small">
                <thead><tr><th>Temuan</th><th>Nilai</th><th>Sumber</th></tr></thead>
                <tbody>
                  {agent.findings.map((f) => (
                    <tr key={f.key}>
                      <td>{f.label}</td>
                      <td className="mono">{typeof f.value === "number" ? f.value.toFixed(3) : f.value} {f.unit}</td>
                      <td className="mono">{f.clause || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="small muted">Standar: {agent.report.standards.join("; ")}</p>
            </div>
          </div>
          <p className="small muted" style={{ marginTop: 8 }}>{agent.report.disclaimer}</p>
        </section>
      )}

      <div className="note small">
        <b>Batas modul:</b> koordinat diperlakukan sebagai bidang datar lokal. Proyeksi peta
        (UTM/geografis), koreksi geoid, reduksi sudut-jarak, dan pengolahan data total station
        mentah <b>belum ada</b>. Untuk luas lahan yang mengikat secara legal, gunakan data
        berproyeksi resmi.
      </div>
    </div>
  );
}
