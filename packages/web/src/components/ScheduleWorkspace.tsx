/**
 * Simulasi Urutan Konstruksi 4D (#19).
 *
 * Menampilkan hasil CPM/PDM dari server: lintasan kritis, float, kurva-S
 * progres & biaya, dan histogram sumber daya. Jadwal yang dipakai adalah
 * contoh sintetis — jadwal nyata dikirim lewat POST /api/schedule/compute.
 */
import { useEffect, useState } from "react";
import DemoDatasetWorkspace, { type LogFn } from "./DemoDatasetWorkspace";
import {
  api, type ResourceHistogram, type SCurve, type ScheduleResult,
} from "../lib/api";

interface Props { log: LogFn }

interface Bundle {
  schedule: ScheduleResult;
  curve: SCurve;
  resources: ResourceHistogram;
}

const loadAll = async (): Promise<Bundle> => {
  const [schedule, curve, resources] = await Promise.all([
    api.scheduleDemo(), api.scheduleSCurve(), api.scheduleResources(),
  ]);
  return { schedule, curve, resources };
};

const fmtMoney = (v: number) =>
  v.toLocaleString("id-ID", { maximumFractionDigits: 0 });

export default function ScheduleWorkspace({ log }: Props) {
  return (
    <DemoDatasetWorkspace
      title="Simulasi Urutan Konstruksi (4D)"
      badge="jadwal contoh sintetis"
      log={log}
      loader={loadAll}
      provenance={
        <>
          Durasi, hubungan antar-aktivitas, dan biaya di bawah adalah <b>contoh sintetis</b>.
          Mesin CPM/PDM-nya nyata: ES/EF/LS/LF, float, lintasan kritis, dan kurva-S
          dihitung server dari data ini.
        </>
      }
      limitation={
        <>Yang belum ada: animasi 4D tersambung ke model 3D, penjadwalan sumber daya
        terbatas (levelling), dan kalender kerja/libur. Modul ini menghitung jadwal, bukan
        mengatur ulang jadwal.</>
      }
      describe={(d: Bundle) =>
        `Jadwal: ${d.schedule.activities.length} aktivitas, durasi ${d.schedule.project_duration} hari, ` +
        `${d.schedule.critical_path.length} aktivitas kritis.`
      }
    >
      {(d: Bundle) => <ScheduleBody data={d} />}
    </DemoDatasetWorkspace>
  );
}

function ScheduleBody({ data }: { data: Bundle }) {
  const { schedule, curve, resources } = data;
  const [showCriticalOnly, setShowCriticalOnly] = useState(false);
  const rows = showCriticalOnly
    ? schedule.activities.filter((a) => a.critical)
    : schedule.activities;

  const maxCost = Math.max(...curve.periods.map((p) => p.cumulative_cost), 1);
  const totalCost = curve.periods.length
    ? curve.periods[curve.periods.length - 1].cumulative_cost
    : 0;

  return (
    <>
      <div className="kv-grid" style={{ marginBottom: 14 }}>
        <div className="kv"><div className="k">Aktivitas</div><div className="v">{schedule.activities.length}</div></div>
        <div className="kv"><div className="k">Durasi proyek</div><div className="v">{schedule.project_duration} hari</div></div>
        <div className="kv"><div className="k">Aktivitas kritis</div><div className="v" style={{ color: "var(--warn)" }}>{schedule.critical_path.length}</div></div>
        <div className="kv"><div className="k">Biaya kumulatif</div><div className="v mono">Rp {fmtMoney(totalCost)}</div></div>
        <div className="kv"><div className="k">Sumber daya</div><div className="v">{resources.resources.length} jenis</div></div>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        <b>Lintasan kritis:</b>{" "}
        <span className="mono">{schedule.critical_path.join(" → ")}</span>
      </div>

      <div className="row wrap" style={{ gap: 8, marginBottom: 10 }}>
        <button className={`btn sm${showCriticalOnly ? " primary" : ""}`}
          onClick={() => setShowCriticalOnly((v) => !v)}>
          {showCriticalOnly ? "Tampilkan semua" : "Hanya aktivitas kritis"}
        </button>
      </div>

      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Aktivitas (CPM)
      </div>
      <table className="table" style={{ marginBottom: 14 }}>
        <thead>
          <tr>
            <th>ID</th><th>Aktivitas</th><th>Durasi</th>
            <th>ES</th><th>EF</th><th>LS</th><th>LF</th>
            <th>Float total</th><th>Kritis</th><th>Biaya</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((a) => (
            <tr key={a.id} style={a.critical ? { color: "var(--warn)" } : undefined}>
              <td className="mono">{a.id}</td>
              <td>{a.name}</td>
              <td className="mono">{a.duration}</td>
              <td className="mono">{a.es}</td>
              <td className="mono">{a.ef}</td>
              <td className="mono">{a.ls}</td>
              <td className="mono">{a.lf}</td>
              <td className="mono">{a.total_float}</td>
              <td className="mono">{a.critical ? "ya" : "—"}</td>
              <td className="mono">{fmtMoney(a.cost)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
        <div>
          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Kurva-S — progres & biaya kumulatif
          </div>
          <div style={{ padding: 10, border: "1px solid var(--line)", borderTop: "none" }}>
            <div className="small muted" style={{ marginBottom: 8 }}>
              Bar = biaya kumulatif per periode; garis = % progres.
            </div>
            <div style={{ display: "flex", alignItems: "flex-end", gap: 2, height: 110 }}>
              {curve.periods.map((p) => (
                <div key={p.period} title={`Hari ${p.day}: ${p.percent_complete}% · Rp ${fmtMoney(p.cumulative_cost)}`}
                  style={{
                    flex: 1, minWidth: 2,
                    height: `${Math.max(2, (p.cumulative_cost / maxCost) * 100)}%`,
                    background: "var(--accent)", opacity: 0.55,
                  }} />
              ))}
            </div>
            <div className="small muted mono" style={{ marginTop: 8 }}>
              {curve.periods.length} periode · akhir {curve.periods.length ? curve.periods[curve.periods.length - 1].percent_complete.toFixed(1) : 0}%
            </div>
          </div>
        </div>

        <div>
          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Histogram sumber daya (orang/hari)
          </div>
          <div style={{ padding: 10, border: "1px solid var(--line)", borderTop: "none" }}>
            {resources.resources.map((r) => {
              const series = resources.series[r] ?? [];
              const max = Math.max(...series, 1);
              const peak = Math.max(...series, 0);
              return (
                <div key={r} style={{ marginBottom: 10 }}>
                  <div className="small mono" style={{ marginBottom: 3 }}>
                    {r} — puncak {peak}
                  </div>
                  <div style={{ display: "flex", alignItems: "flex-end", gap: 1, height: 26 }}>
                    {series.map((v, i) => (
                      <div key={i} title={`hari ${i + 1}: ${v}`}
                        style={{
                          flex: 1, minWidth: 1,
                          height: `${Math.max(2, (v / max) * 100)}%`,
                          background: v > 0 ? "var(--ok)" : "var(--line)",
                          opacity: v > 0 ? 0.7 : 0.3,
                        }} />
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </>
  );
}
