/**
 * Simulasi Gempa & Dinamik (#14) — SNI 1726:2019.
 *
 * Tiga hal ditampilkan, semuanya dihitung server:
 *   1. Kurva spektrum respons desain dari SDS/SD1 yang diisi pengguna.
 *   2. Geser dasar statik ekivalen V = Cs·W beserta batas bawah Cs.
 *   3. Partisipasi modal + geser dasar modal pada model contoh 2 lantai.
 *
 * Batas modul dinyatakan di layar: spektrum situs MCER, kombinasi dua arah,
 * torsi, CQC, dan riwayat waktu belum ada.
 */
import { useEffect, useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface SpectrumPoint {
  T_s: number; Sa_over_g: number; T0_s: number; TS_s: number; TL_s: number;
  branch: string;
}

interface ModeRow {
  mode: number;
  mass_fraction_x: number;
  mass_fraction_y: number;
  mass_eff_x: number;
  mass_eff_y: number;
  note?: string | null;
}

interface ModalDemo {
  model: { id: string; name: string; dimension: string; nodes: number; members: number };
  frequencies_hz: number[];
  periods_s: (number | null)[];
  total_mass: number;
  modes: ModeRow[];
  modal_base_shear: Record<string, { V_modal_kN: number; per_mode: { mode: number; T_s: number; Sa_over_g: number; mass_fraction: number; V_kN: number }[] }>;
  static_base_shear: { V_kN: number; Cs: number; Ta_s: number; governing: string; T0_s: number; TS_s: number } | null;
  notes: string[];
}

interface StaticRow {
  Cs: number; V_kN: number; Ta_s: number; governing: string; T0_s: number; TS_s: number;
}

const fmt = (v: number, d = 3) =>
  Number.isFinite(v) ? v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d }) : "—";

export default function SeismicWorkspace({ log }: Props) {
  const [sds, setSds] = useState(1.0);
  const [sd1, setSd1] = useState(0.6);
  const [tl, setTl] = useState(4.0);
  const [R, setR] = useState(8.0);
  const [Ie, setIe] = useState(1.0);
  const [W, setW] = useState(10000);

  const [curve, setCurve] = useState<SpectrumPoint[] | null>(null);
  const [statik, setStatik] = useState<ModalDemo["static_base_shear"] | null>(null);
  const [modal, setModal] = useState<ModalDemo | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const c = await api.seismicSpectrum<SpectrumPoint[]>(sds, sd1, tl);
      const s = await api.seismicBaseShearStatic<StaticRow>({ sds, sd1, R, Ie, W_kN: W });
      const m = await api.seismicModalDemo<ModalDemo>(sds, sd1, tl);
      setCurve(c);
      setStatik(s);
      setModal(m);
      log("ok", `Gempa: Cs=${s.Cs.toFixed(4)}, V=${s.V_kN.toFixed(0)} kN statik; V modal ${m.modal_base_shear.x.V_modal_kN.toFixed(0)} kN.`);
      log("solver", `Spektrum T0=${fmt(c[0].T0_s, 3)} s, TS=${fmt(c[0].TS_s, 3)} s, TL=${fmt(c[0].TL_s, 1)} s.`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Analisis gempa gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => { void run(); /* sekali saat dibuka */ // eslint-disable-line react-hooks/exhaustive-deps
  }, []);

  const maxSa = curve ? Math.max(...curve.map((c) => c.Sa_over_g)) : 1;

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Simulasi Gempa &amp; Dinamik</h3>
        <span className="badge info">SNI 1726:2019</span>
        <span className="badge warn">riwayat waktu belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        SDS dan SD1 adalah <b>masukan Anda</b> dari peta gempa yang berlaku — layar ini tidak
        membangkitkan spektrum situs. Geser dasar statik, partisipasi modal, dan geser modal
        dihitung server.
      </div>

      <div className="row wrap" style={{ gap: 8, marginBottom: 12 }}>
        {([
          ["SDS", sds, setSds], ["SD1", sd1, setSd1], ["TL (s)", tl, setTl],
          ["R", R, setR], ["Ie", Ie, setIe], ["W (kN)", W, setW],
        ] as const).map(([label, val, set]) => (
          <div className="field" style={{ margin: 0, width: 108 }} key={label}>
            <label>{label}</label>
            <input type="number" step="any" value={val} aria-label={label}
              onChange={(e) => set(Number(e.target.value))} />
          </div>
        ))}
        <div className="grow" />
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Hitung gempa"}
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)" }}>{err}</div>}

      {curve && (
        <>
          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Spektrum respons desain (Pasal 6.4)
          </div>
          <div style={{ padding: 10, border: "1px solid var(--line)", borderTop: "none", marginBottom: 14 }}>
            <div style={{ display: "flex", alignItems: "flex-end", gap: 1, height: 130 }}>
              {curve.map((c, i) => (
                <div key={i} title={`T=${fmt(c.T_s, 2)} s · Sa=${fmt(c.Sa_over_g, 3)} g (${c.branch})`}
                  style={{
                    flex: 1, minWidth: 1,
                    height: `${Math.max(1, (c.Sa_over_g / maxSa) * 100)}%`,
                    background: c.branch === "dataran" ? "var(--accent)" : "var(--ok)",
                    opacity: 0.65,
                  }} />
              ))}
            </div>
            <div className="small muted mono" style={{ marginTop: 6 }}>
              T0 = {fmt(curve[0].T0_s, 3)} s · TS = {fmt(curve[0].TS_s, 3)} s · TL = {fmt(curve[0].TL_s, 1)} s ·
              Sa maks = {fmt(maxSa, 3)} g
            </div>
          </div>
        </>
      )}

      {statik && (
        <>
          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Geser dasar statik ekivalen (Pasal 7.8.1.1)
          </div>
          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Cs</div><div className="v mono">{fmt(statik.Cs, 5)}</div></div>
            <div className="kv"><div className="k">V = Cs·W</div><div className="v mono">{fmt(statik.V_kN, 1)} kN</div></div>
            <div className="kv"><div className="k">Ta</div><div className="v mono">{fmt(statik.Ta_s, 3)} s</div></div>
            <div className="kv"><div className="k">Penentu</div><div className="v small">{statik.governing}</div></div>
          </div>
        </>
      )}

      {modal && (
        <>
          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Partisipasi modal — {modal.model.name} ({modal.model.dimension})
          </div>
          <table className="table" style={{ marginBottom: 12 }}>
            <thead>
              <tr><th>Mode</th><th>f (Hz)</th><th>T (s)</th><th>Porsi massa X</th><th>Porsi massa Y</th><th>Catatan</th></tr>
            </thead>
            <tbody>
              {modal.modes.map((m, i) => (
                <tr key={m.mode}>
                  <td className="mono">{m.mode + 1}</td>
                  <td className="mono">{fmt(modal.frequencies_hz[i] ?? 0, 2)}</td>
                  <td className="mono">{fmt(1 / (modal.frequencies_hz[i] || 1), 4)}</td>
                  <td className="mono">{fmt(m.mass_fraction_x * 100, 2)}%</td>
                  <td className="mono">{fmt(m.mass_fraction_y * 100, 2)}%</td>
                  <td className="small muted">{m.note ?? "—"}</td>
                </tr>
              ))}
              <tr>
                <td colSpan={3}><b>Total</b></td>
                <td className="mono"><b>{fmt(modal.modes.reduce((s, m) => s + m.mass_fraction_x, 0) * 100, 2)}%</b></td>
                <td className="mono"><b>{fmt(modal.modes.reduce((s, m) => s + m.mass_fraction_y, 0) * 100, 2)}%</b></td>
                <td className="small muted">total massa {fmt(modal.total_mass, 0)}</td>
              </tr>
            </tbody>
          </table>

          {Object.entries(modal.modal_base_shear).map(([dir, v]) => (
            <div key={dir} style={{ marginBottom: 12 }}>
              <div className="small" style={{ marginBottom: 4 }}>
                <b>Geser dasar modal arah {dir.toUpperCase()}:</b>{" "}
                <span className="mono">{fmt(v.V_modal_kN, 1)} kN</span>
                {modal.static_base_shear && (
                  <span className="muted"> · statik {fmt(modal.static_base_shear.V_kN, 1)} kN</span>
                )}
              </div>
              <table className="table">
                <thead><tr><th>Mode</th><th>T (s)</th><th>Sa (g)</th><th>Porsi</th><th>V (kN)</th></tr></thead>
                <tbody>
                  {v.per_mode.map((p) => (
                    <tr key={p.mode}>
                      <td className="mono">{p.mode + 1}</td>
                      <td className="mono">{fmt(p.T_s, 4)}</td>
                      <td className="mono">{fmt(p.Sa_over_g, 3)}</td>
                      <td className="mono">{fmt(p.mass_fraction * 100, 2)}%</td>
                      <td className="mono">{fmt(p.V_kN, 1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}

          <ul className="small muted" style={{ margin: "10px 0 0 16px" }}>
            {modal.notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
        </>
      )}

      <div className="note small" style={{ marginTop: 14 }}>
        <b>Batas modul:</b> spektrum situs MCER dengan amplifikasi, kombinasi dua arah 100 %/30 %
        (Pasal 7.9.2.1), torsi bawaan & tak terduga (7.8.4.3), CQC untuk mode berdekatan, dan
        riwayat waktu <b>belum ada</b>. Yang tersedia adalah spektrum desain, geser dasar
        statik & modal, partisipasi massa, dan simpangan antar-lantai.
      </div>
    </div>
  );
}
