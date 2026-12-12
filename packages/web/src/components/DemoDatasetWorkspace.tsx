/**
 * Layar bersama untuk workspace yang HANYA punya data contoh sintetis.
 *
 * Dipakai #18 fabrikasi, #19 jadwal 4D, #20 digital twin, #25 mutu, #26 K3.
 * Setiap layar menyatakan dengan tegas bahwa angka berasal dari contoh
 * sintetis dan tidak boleh dipakai sebagai keputusan proyek. Tidak ada tombol
 * yang berpura-pura menghitung sesuatu yang tidak dihitung server.
 */
import { useEffect, useState, type ReactNode } from "react";
import type { LogLine } from "./Console";

export type LogFn = (level: LogLine["level"], msg: string) => void;

interface Props {
  title: string;
  badge: string;
  /** Kalimat yang menyatakan asal data dan batasnya. */
  provenance: ReactNode;
  /** Kalimat tentang apa yang TIDAK dapat dilakukan layar ini. */
  limitation: ReactNode;
  log: LogFn;
  loader: () => Promise<unknown>;
  children: (data: never) => ReactNode;
  /**
   * Ringkasan satu baris untuk konsol, dipanggil setelah data termuat.
   * Tidak boleh mengarang: hanya boleh merangkum data yang diterima.
   */
  describe?: (data: never) => string;
}

export default function DemoDatasetWorkspace({
  title, badge, provenance, limitation, log, loader, children, describe,
}: Props) {
  const [data, setData] = useState<unknown>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    let alive = true;
    setBusy(true);
    loader()
      .then((d) => {
        if (!alive) return;
        setData(d);
        setError(null);
        log("ok", describe ? describe(d as never) : `${title}: data contoh dimuat.`);
      })
      .catch((e) => {
        if (!alive) return;
        setError((e as Error).message);
        log("err", `${title} gagal dimuat: ${(e as Error).message}`);
      })
      .finally(() => { if (alive) setBusy(false); });
    return () => { alive = false; };
  }, [loader, log, title, describe]);

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>{title}</h3>
        <span className="badge warn">{badge}</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        {provenance}
      </div>

      {busy && <div className="small muted">Memuat…</div>}

      {error && (
        <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)" }}>
          {error}
        </div>
      )}

      {data !== null && !error && children(data as never)}

      <div className="note small" style={{ marginTop: 14 }}>
        <b>Batas modul:</b> {limitation}
      </div>
    </div>
  );
}
