/**
 * CAD 2D — panel ekspor DXF (#5).
 *
 * Unduhan memakai tautan biasa ke `/api/cad2d/demo/dxf` (bukan fetch + Blob)
 * supaya peramban menangani nama berkas dari `Content-Disposition` dan
 * pengguna melihat progres unduhan seperti biasa.
 *
 * Rekap entitas diambil dari server: jumlah per jenis dan per layer adalah
 * hasil pembacaan ulang berkas DXF yang benar-benar diunduh, bukan hitungan
 * peramban.
 */
import { useEffect, useState } from "react";
import { api, type DxfSummary } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

export default function CadExportWorkspace({ log }: Props) {
  const [summary, setSummary] = useState<DxfSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    api.dxfSummary()
      .then((s) => {
        if (!alive) return;
        setSummary(s);
        log("ok", `DXF siap: ${s.entity_count} entitas, ${s.format}, ${s.bytes} byte.`);
      })
      .catch((e) => {
        if (!alive) return;
        setError((e as Error).message);
        log("err", `Rekap DXF gagal: ${(e as Error).message}`);
      });
    return () => { alive = false; };
  }, [log]);

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Ekspor DXF — Drafting CAD 2D</h3>
        <span className="badge ok">berkas nyata</span>
        <span className="badge warn">DWG belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 14 }}>
        Berkas ditulis sebagai <b>DXF R12 (AC1009)</b> — format paling luas didukung
        AutoCAD, BricsCAD, LibreCAD, dan QCAD. Satuan gambar dinyatakan lewat
        <span className="mono"> $INSUNITS = 4</span> (milimeter), sehingga gambar
        terbuka pada ukuran sebenarnya tanpa diskalakan manual.
      </div>

      {error && (
        <div className="note small" style={{ marginBottom: 12, borderColor: "var(--bad)", color: "var(--bad)" }}>
          {error}
        </div>
      )}

      <div className="row wrap" style={{ gap: 10, marginBottom: 16 }}>
        <a className="btn primary" href={api.dxfDownloadUrl()} download="gambar-contoh.dxf">
          Unduh gambar-contoh.dxf
        </a>
        {summary && (
          <span className="small muted mono">
            {summary.format} · {summary.bytes} byte · {summary.entity_count} entitas
          </span>
        )}
      </div>

      {summary && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
          <div>
            <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
              Entitas per jenis
            </div>
            <table className="table">
              <thead><tr><th>Jenis</th><th>Jumlah</th></tr></thead>
              <tbody>
                {Object.entries(summary.by_type).map(([k, v]) => (
                  <tr key={k}><td className="mono">{k}</td><td className="mono">{v}</td></tr>
                ))}
                <tr>
                  <td><b>Total</b></td>
                  <td className="mono"><b>{summary.entity_count}</b></td>
                </tr>
              </tbody>
            </table>
          </div>

          <div>
            <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
              Entitas per layer
            </div>
            <table className="table">
              <thead><tr><th>Layer</th><th>Jumlah</th></tr></thead>
              <tbody>
                {Object.entries(summary.by_layer).map(([k, v]) => (
                  <tr key={k}><td className="mono">{k}</td><td className="mono">{v}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {summary?.notes?.length ? (
        <div className="note small" style={{ marginTop: 14, marginBottom: 12 }}>
          <b>Batasan yang dinyatakan terbuka:</b>
          <ul style={{ margin: "6px 0 0 16px" }}>
            {summary.notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
          DWG (biner Autodesk) tidak didukung: menulisnya tanpa pustaka berpemilik
          berisiko menghasilkan berkas yang ditolak CAD. Gunakan DXF.
        </div>
      ) : null}
    </div>
  );
}
