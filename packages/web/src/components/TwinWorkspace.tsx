/**
 * Digital Twin (#20).
 *
 * Membandingkan as-built terhadap desain. Tidak ada sensor terhubung — modul
 * tidak berpura-pura memilikinya, dan layar ini menyatakan itu lebih dulu
 * sebelum menampilkan angka apa pun.
 */
import DemoDatasetWorkspace, { type LogFn } from "./DemoDatasetWorkspace";
import { api, type TwinAsBuilt } from "../lib/api";

interface Props { log: LogFn }

const SEVERITY_COLOR: Record<string, string> = {
  sesuai: "var(--ok)",
  perhatian: "var(--warn)",
  kritis: "var(--bad)",
};

const fmt = (v: number, d = 2) =>
  v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });

export default function TwinWorkspace({ log }: Props) {
  return (
    <DemoDatasetWorkspace
      title="Digital Twin"
      badge="deviasi contoh sintetis"
      log={log}
      loader={api.twinDemo}
      provenance={
        <>
          Deviasi di bawah adalah <b>contoh sintetis</b> untuk memperagakan perbandingan
          as-built vs desain. Tidak ada sensor, total station, atau model as-built nyata
          yang terhubung ke layar ini.
        </>
      }
      limitation={
        <>Belum ada: koneksi sensor/wearable, derau pengukuran nyata, riwayat waktu, dan
        ambang batas per elemen. Modul membandingkan angka yang Anda kirim; ia tidak
        mengukur apa pun sendiri.</>
      }
      describe={(d: TwinAsBuilt) => {
        const worst = d.points.reduce(
          (m, p) => (p.deviation_mm.total > m.deviation_mm.total ? p : m),
          d.points[0],
        );
        return `Twin: ${d.points.length} titik, deviasi terbesar ${worst ? fmt(worst.deviation_mm.total) : 0} mm (${worst?.element_id ?? "—"}).`;
      }}
    >
      {(d: TwinAsBuilt) => {
        const max = Math.max(...d.points.map((p) => p.deviation_mm.total), 1);
        const counts = d.points.reduce<Record<string, number>>((acc, p) => {
          acc[p.severity] = (acc[p.severity] ?? 0) + 1;
          return acc;
        }, {});

        return (
          <>
            <div className="kv-grid" style={{ marginBottom: 14 }}>
              <div className="kv"><div className="k">Titik</div><div className="v">{d.points.length}</div></div>
              {Object.entries(counts).map(([sev, n]) => (
                <div className="kv" key={sev}>
                  <div className="k">{sev}</div>
                  <div className="v" style={{ color: SEVERITY_COLOR[sev] ?? "var(--txt)" }}>{n}</div>
                </div>
              ))}
              <div className="kv"><div className="k">Deviasi maks</div>
                <div className="v mono">{fmt(max)} mm</div></div>
            </div>

            <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
              Deviasi per titik
            </div>
            <table className="table">
              <thead>
                <tr>
                  <th>Elemen</th><th>Titik</th>
                  <th>Δx</th><th>Δy</th><th>Δz</th><th>Planar</th><th>Total</th>
                  <th>Status</th><th style={{ width: 120 }}>Skala</th>
                </tr>
              </thead>
              <tbody>
                {d.points.map((p) => (
                  <tr key={p.element_id}>
                    <td className="mono">{p.element_id}</td>
                    <td className="small">{p.point}</td>
                    <td className="mono">{fmt(p.deviation_mm.dx)}</td>
                    <td className="mono">{fmt(p.deviation_mm.dy)}</td>
                    <td className="mono">{fmt(p.deviation_mm.dz)}</td>
                    <td className="mono">{fmt(p.deviation_mm.planar)}</td>
                    <td className="mono">{fmt(p.deviation_mm.total)}</td>
                    <td style={{ color: SEVERITY_COLOR[p.severity], fontWeight: 600 }}>{p.severity}</td>
                    <td>
                      <div style={{ height: 6, background: "var(--line)", borderRadius: 2 }}>
                        <div style={{
                          width: `${(p.deviation_mm.total / max) * 100}%`,
                          height: "100%",
                          background: SEVERITY_COLOR[p.severity] ?? "var(--accent)",
                          borderRadius: 2,
                        }} />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {d.notes?.length ? (
              <ul className="small muted" style={{ margin: "10px 0 0 16px" }}>
                {d.notes.map((n) => <li key={n}>{n}</li>)}
              </ul>
            ) : null}
          </>
        );
      }}
    </DemoDatasetWorkspace>
  );
}
