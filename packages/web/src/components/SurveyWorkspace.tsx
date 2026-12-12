/**
 * Survei Tanah & Rekayasa Geospasial (#02).
 *
 * Yang ditampilkan hanya yang dapat dihitung dari titik survei yang Anda
 * masukkan: cakupan, statistik elevasi, dan luas/perimeter batas (shoelace).
 * Tidak ada koreksi geoid, proyeksi peta, atau reduksi sudut — dan itu
 * dinyatakan, bukan disembunyikan.
 */
import { useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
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

      <div className="note small">
        <b>Batas modul:</b> koordinat diperlakukan sebagai bidang datar lokal. Proyeksi peta
        (UTM/geografis), koreksi geoid, reduksi sudut-jarak, dan pengolahan data total station
        mentah <b>belum ada</b>. Untuk luas lahan yang mengikat secara legal, gunakan data
        berproyeksi resmi.
      </div>
    </div>
  );
}
