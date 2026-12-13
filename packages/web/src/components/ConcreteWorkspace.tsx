/**
 * Rekayasa Beton Bertulang (#10) — SNI 2847:2019.
 *
 * Desain balok tulangan tunggal (22.2), tulangan minimum, dan geser (22.5).
 * Luas tulangan dihitung server dari jumlah & diameter batang — bukan diketik.
 */
import { useState } from "react";
import { api } from "../lib/api";
import ConcreteSection from "./ConcreteSection";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface Check {
  name: string; clause: string; demand: number; capacity: number;
  unit: string; ratio: number; ok: boolean; detail: string;
}
interface AgentFinding {
  key: string; label: string; value: string | number; unit: string;
  clause: string; level: "info" | "warn" | "crit"; detail: string;
}
interface AgentAdvice { action: string; rationale: string; priority: number; clause: string }
interface AgentReport {
  module: string; title: string; role: string;
  findings: AgentFinding[]; advice: AgentAdvice[];
  report: { summary_client: string; summary_technical: string; disclaimer: string; standards: string[] };
}

interface DesignResult {
  checks: Check[];
  summary: { ok: boolean; governing: Check; max_ratio: number; count: number };
  [key: string]: unknown;
}

const fmt = (v: number, d = 2) =>
  Number.isFinite(v) ? v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d }) : "—";

export default function ConcreteWorkspace({ log }: Props) {
  const [fc, setFc] = useState(25);
  const [fy, setFy] = useState(420);
  const [b, setB] = useState(300);
  const [h, setH] = useState(500);
  const [cover, setCover] = useState(40);
  const [barDia, setBarDia] = useState(19);
  const [nBars, setNBars] = useState(4);
  const [M, setM] = useState(120);
  const [V, setV] = useState(60);              // kN, geser balok
  const [nLegs, setNLegu] = useState(2);       // kaki sengkang
  const [stirrupSpacing, setStirrupSpacing] = useState(150);
  // Geser pons (pelat dua arah): kolom + tinggi efektif pelat.
  const [ponsVu, setPonsVu] = useState(450);   // kN
  const [ponsD, setPonsD] = useState(440);     // mm
  const [ponsB1, setPonsB1] = useState(400);   // mm
  const [ponsB2, setPonsB2] = useState(400);   // mm

  const [res, setRes] = useState<DesignResult | null>(null);
  const [agent, setAgent] = useState<AgentReport | null>(null);
  const [agentErr, setAgentErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [pons, setPons] = useState<DesignResult | null>(null);
  const [ponsErr, setPonsErr] = useState<string | null>(null);

  const As = nBars * Math.PI * (barDia / 2) ** 2;   // informasi, dihitung server juga
  // Luas sengkang = jumlah kaki x luas satu kaki (Ø sengkang dipakai bersama).
  const Av = Math.round(nLegs * Math.PI * (10 / 2) ** 2);   // Ø10 -> 78,5 mm2/kaki
  const stirrupDia = 10;

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      setAgent(null); setAgentErr(null);
      // Kirim kN·m APA ADANYA: rute /api/design/concrete yang mengonversi ke
      // N·mm. Dulu layar mengalikan 1e6 sendiri; setelah rute juga mengonversi,
      // itu menjadi 1e12 dan rasio meledak. Satu tempat, satu kebenaran.
      // V dalam kN dikirim apa adanya; rute yang mengonversi ke N.
      const r = await api.designConcrete({
        fc, fy, b, h, cover, bar_diameter: barDia, n_bars: nBars, M, V,
        stirrup_area: Av, stirrup_spacing: stirrupSpacing,
      });
      setRes(r as DesignResult);
      const g = (r as DesignResult).summary.governing;
      log("ok", `Beton: penentu ${g.clause} — rasio ${fmt(g.ratio, 3)}.`);
      log("solver", g.detail);
      try {
        const rep = await api.agentRun<AgentReport>("concrete", {
          engine: r, inputs: { M_kNm: M, fc_MPa: fc, fy_MPa: fy, b_mm: b, h_mm: h },
        });
        setAgent(rep);
        log("info", `Agen beton: ${rep.findings.length} temuan, ${rep.advice.length} saran.`);
      } catch (e) {
        // Agen gagal TIDAK boleh menyembunyikan hasil mesin yang sudah benar.
        setAgentErr((e as Error).message);
        log("warn", `Analisa agen tidak tersedia: ${(e as Error).message}`);
      }
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Desain beton gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const runPons = async () => {
    setBusy(true); setPonsErr(null);
    try {
      // 450 kN dikirim sebagai `demand`; rute mengonversi kN -> N.
      const r = await api.designPunching({
        demand: ponsVu, fc, d: ponsD, b1: ponsB1, b2: ponsB2,
      });
      setPons(r as DesignResult);
      const g = (r as DesignResult).summary.governing;
      log("ok", `Geser pons: rasio ${fmt(g.ratio, 3)} (${g.clause}).`);
    } catch (e) {
      setPonsErr((e as Error).message);
      log("err", `Geser pons gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const num = (label: string, v: number, set: (x: number) => void, unit: string) => (
    <div className="field" style={{ margin: 0, width: 124 }}>
      <label>{label} <span className="muted">({unit})</span></label>
      <input type="number" step="any" value={v} aria-label={label}
        onChange={(e) => { set(Number(e.target.value)); setRes(null); }} />
    </div>
  );

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Rekayasa Beton Bertulang</h3>
        <span className="badge info">SNI 2847:2019 · 22.2 / 22.5</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Tiga pemeriksaan dalam satu layar: <b>lentur</b> (22.2), <b>geser balok</b> (22.5)
        dengan sengkang dari jumlah kaki × Ø{stirrupDia} @{stirrupSpacing} mm, dan
        <b> geser pons</b> pelat (22.6). Luas baja dihitung server dari jumlah × diameter;
        tinggi efektif dari selimut + sengkang. Penulangan otomatis belum ada — Anda
        menentukan jumlah &amp; diameter.
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 12 }}>
        {num("fc'", fc, setFc, "MPa")}
        {num("fy", fy, setFy, "MPa")}
        {num("b", b, setB, "mm")}
        {num("h", h, setH, "mm")}
        {num("Selimut", cover, setCover, "mm")}
        {num("Ø tulangan", barDia, setBarDia, "mm")}
        {num("Jumlah", nBars, setNBars, "buah")}
        {num("M", M, setM, "kN·m")}
        {num("V", V, setV, "kN")}
        {num("Kaki sengkang", nLegs, setNLegu, "buah")}
        {num("Jarak sengkang", stirrupSpacing, setStirrupSpacing, "mm")}
        <div className="grow" />
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Periksa SNI"}
        </button>
      </div>

      <div className="kv-grid" style={{ marginBottom: 12 }}>
        <div className="kv"><div className="k">As terpasang</div><div className="v mono">{fmt(As, 0)} mm²</div></div>
        <div className="kv"><div className="k">Luas penampang</div><div className="v mono">{fmt(b * h, 0)} mm²</div></div>
        <div className="kv"><div className="k">ρ terpasang</div><div className="v mono">{fmt((As / (b * h)) * 100, 3)} %</div></div>
        <div className="kv"><div className="k">Momen rencana</div><div className="v mono">{fmt(M, 1)} kN·m</div></div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "minmax(300px, 360px) 1fr", gap: 14, marginBottom: 12 }}>
        <div>
          <h4 style={{ margin: "0 0 6px", fontSize: 12 }}>Penampang penulangan (dari masukan Anda)</h4>
          <ConcreteSection b={b} h={h} cover={cover} barDiameter={barDia} nBars={nBars}
            stirrupDiameter={stirrupDia} stirrupSpacing={stirrupSpacing} shearKN={V} />
        </div>
        <div className="note small">
          <b>Yang perlu dibaca dari gambar:</b> jarak bersih antar batang menentukan apakah
          tulangan benar-benar bisa dituang dan dipadatkan. Bila bertumpuk, tambah jumlah
          batang beralih ke diameter lebih besar — bukan menambah batang di baris yang sama.
          <div style={{ marginTop: 6 }} className="muted">
            Gambar berskala dengan proporsi sebenarnya; tinggi efektif d ditandai garis biru.
          </div>
        </div>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)" }}>{err}</div>}

      {res && (
        <>
          <div className="note small" style={{ marginBottom: 12, borderColor: res.summary.ok ? "var(--ok)" : "var(--bad)" }}>
            <b>Rasio penentu {fmt(res.summary.max_ratio, 3)}</b> pada {res.summary.governing.clause} —{" "}
            {res.summary.governing.name}.{" "}
            <span className="muted">Memenuhi persamaan SNI untuk masukan ini; bukan pernyataan aman.</span>
          </div>

          <table className="table">
            <thead>
              <tr><th>Pemeriksaan</th><th>Pasal</th><th>Gaya</th><th>Kapasitas</th><th>Rasio</th><th>Rincian</th></tr>
            </thead>
            <tbody>
              {res.checks.map((c) => (
                <tr key={c.name}>
                  <td>{c.name}</td>
                  <td className="mono">{c.clause}</td>
                  <td className="mono">{fmt(c.demand)}</td>
                  <td className="mono">{fmt(c.capacity)}</td>
                  <td className="mono" style={{ color: c.ok ? "var(--ok)" : "var(--bad)" }}>{fmt(c.ratio, 3)}</td>
                  <td className="small muted">{c.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>

          {/* ---- Geser pons pelat (22.6) ---- */}
          <h4 style={{ margin: "18px 0 8px", fontSize: 12 }}>
            Geser pons pelat dua arah — SNI 2847:2019 22.6
          </h4>
          <div className="row wrap" style={{ gap: 10, marginBottom: 8 }}>
            {num("Vu pons", ponsVu, setPonsVu, "kN")}
            {num("d pelat", ponsD, setPonsD, "mm")}
            {num("Kolom b1", ponsB1, setPonsB1, "mm")}
            {num("Kolom b2", ponsB2, setPonsB2, "mm")}
            <div className="grow" />
            <button className="btn" onClick={runPons} disabled={busy}>
              {busy ? "Menghitung…" : "Periksa geser pons"}
            </button>
          </div>
          <div className="note small" style={{ marginBottom: 10 }}>
            Gaya pons diketik dalam <b>kN</b> dan dikonversi rute ke N. Sebelum perbaikan,
            mesin membaca 450 kN sebagai 450 N sehingga rasio tampak 0,0002 — seribu kali
            lebih kecil dari seharusnya. Konversi kini di satu tempat.
          </div>

          {ponsErr && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)" }}>{ponsErr}</div>}

          {pons && (
            <>
              <div className="note small" style={{ marginBottom: 8, borderColor: pons.summary.ok ? "var(--ok)" : "var(--bad)" }}>
                <b>Rasio pons {fmt(pons.summary.max_ratio, 3)}</b> pada {pons.summary.governing.clause}.{" "}
                <span className="muted">Memenuhi persamaan SNI untuk masukan ini; bukan pernyataan aman.</span>
              </div>
              <table className="table small" style={{ marginBottom: 12 }}>
                <thead><tr><th>Pemeriksaan</th><th>Pasal</th><th>Gaya (N)</th><th>Kapasitas (N)</th><th>Rasio</th><th>Rincian</th></tr></thead>
                <tbody>
                  {pons.checks.map((c) => (
                    <tr key={c.name}>
                      <td>{c.name}</td>
                      <td className="mono">{c.clause}</td>
                      <td className="mono">{fmt(c.demand, 0)}</td>
                      <td className="mono">{fmt(c.capacity, 0)}</td>
                      <td className="mono" style={{ color: c.ok ? "var(--ok)" : "var(--bad)" }}>{fmt(c.ratio, 3)}</td>
                      <td className="small muted">{c.detail}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}

          {agentErr && (
            <div className="note small" style={{ marginTop: 12, borderColor: "var(--warn)" }}>
              Analisa agen tidak tersedia: {agentErr}. Hasil mesin di atas tetap sah.
            </div>
          )}

          {agent && (
            <section className="agent-report" style={{ marginTop: 16 }}>
              <div className="row" style={{ justifyContent: "space-between", alignItems: "baseline" }}>
                <h4 style={{ margin: 0 }}>Agen modul — {agent.title}</h4>
                <button className="btn" onClick={() => window.print()}>Cetak laporan</button>
              </div>
              <p className="small muted" style={{ marginTop: 4 }}>{agent.role}</p>

              {agent.advice.length > 0 && (
                <div className="note small" style={{ borderColor: "var(--warn)", marginBottom: 12 }}>
                  <b>{agent.advice.length} saran sebelum pekerjaan dilanjutkan:</b>
                  <ol style={{ margin: "6px 0 0 18px", padding: 0 }}>
                    {agent.advice.map((a, i) => (
                      <li key={i} style={{ marginBottom: 4 }}>
                        {a.action} <span className="muted">({a.clause}) {a.rationale}</span>
                      </li>
                    ))}
                  </ol>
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
                    <thead><tr><th>Temuan</th><th>Nilai</th><th>Pasal</th></tr></thead>
                    <tbody>
                      {agent.findings.map((f) => (
                        <tr key={f.key}>
                          <td>{f.label}</td>
                          <td className="mono">{fmt(Number(f.value), 3)} {f.unit}</td>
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
        </>
      )}
    </div>
  );
}
