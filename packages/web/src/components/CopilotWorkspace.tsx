/**
 * Kopilot AI Teknik (#27) — analisis berbasis aturan, BUKAN model bahasa.
 *
 * Dulu layar ini meninjau model contoh. Sekarang ia meninjau model yang sedang
 * terbuka di aplikasi: `/api/copilot/review` menjalankan solver pada model itu,
 * lalu memeriksa keluarannya.
 *
 * Hukum yang ditegakkan server dan diperlihatkan di sini: kopilot HANYA
 * menyarankan. Ia tidak pernah menyatakan struktur aman atau layak, dan layar
 * ini menolak menampilkan kesimpulan semacam itu.
 */
import { useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
  model?: unknown;
}

interface Finding {
  code: string; severity: string; message: string; basis: string; suggestion: string;
}
interface ReviewResult {
  check: { findings: Finding[] };
  review: { findings: Finding[] };
  rule: string;
}

const SEV: Record<string, string> = {
  info: "var(--muted)", saran: "var(--warn)", perhatian: "var(--warn)",
  kritikal: "var(--bad)", kritis: "var(--bad)", galat: "var(--bad)",
};

export default function CopilotWorkspace({ log, model }: Props) {
  const [res, setRes] = useState<ReviewResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [drift, setDrift] = useState(0.005);

  const hasModel = !!model;

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      // Model contoh diambil dari server: skemanya pasti sah. Mengarang model
      // sendiri berulang kali ditolak (400/500) karena restraint & satuan rumit.
      const payload = hasModel ? model : await api.demo("two_story_rc_house");
      const r = await api.copilotReview<ReviewResult>({ model: payload, drift_limit: drift });
      setRes(r);
      log("ok", `Kopilot: ${r.check.findings.length + r.review.findings.length} temuan.`);
      if (!hasModel) {
        log("warn", "Belum ada model terbuka — tinjauan memakai model contoh rumah 2 lantai.");
      }
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Tinjauan kopilot gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const all = res ? [...res.check.findings, ...res.review.findings] : [];

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Kopilot AI Teknik</h3>
        <span className="badge info">berbasis aturan — bukan LLM</span>
        <span className={`badge ${hasModel ? "ok" : "warn"}`}>
          {hasModel ? "model aktif" : "belum ada model"}
        </span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Kopilot <b>hanya menyarankan</b>. Ia tidak pernah menyatakan struktur aman atau
        layak, dan setiap temuannya menyebut dasar pemeriksaan serta pasal/metode yang dipakai.
        {!hasModel && <> Belum ada model terbuka di aplikasi — tinjauan akan memakai
        <b> model contoh rumah 2 lantai</b> dari server, dan hal itu dicatat di konsol.
        Buka model Anda sendiri agar tinjauannya bermakna.</>}
      </div>

      <div className="row wrap" style={{ gap: 10, alignItems: "center", marginBottom: 12 }}>
        <label className="small muted">Batas drift&nbsp;
          <input type="number" step="0.001" value={drift} aria-label="batas drift"
            onChange={(e) => setDrift(Number(e.target.value))} style={{ width: 90 }} />
        </label>
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Meninjau…" : "Tinjau model"}
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {res && (
        <>
          <div className="note small" style={{ marginBottom: 12, borderColor: "var(--ok)" }}>
            <b>Aturan yang berlaku:</b> {res.rule}
          </div>

          {all.length === 0 ? (
            <div className="note small">Tidak ada temuan pada model ini.</div>
          ) : (
            <table className="table small">
              <thead><tr><th>Kode</th><th>Tingkat</th><th>Temuan</th><th>Dasar</th><th>Saran</th></tr></thead>
              <tbody>
                {all.map((f, i) => (
                  <tr key={`${f.code}-${i}`}>
                    <td className="mono">{f.code}</td>
                    <td style={{ color: SEV[f.severity] ?? "inherit" }}>{f.severity}</td>
                    <td>{f.message}</td>
                    <td className="small muted mono">{f.basis}</td>
                    <td className="small">{f.suggestion}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <p className="small muted" style={{ marginTop: 8 }}>
            Kesimpulan akhir tetap pada insinyur penanggung jawab. Daftar ini adalah bahan
            pemeriksaan, bukan pengganti peninjauan teknis.
          </p>
        </>
      )}
    </div>
  );
}
