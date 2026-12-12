/**
 * Rekayasa Pondasi (#12).
 *
 * Dua modul yang BENAR-BENAR ada: daya dukung dangkal (Terzaghi) dan kapasitas
 * tiang tunggal dari tahanan satuan yang diisi pengguna. Tidak ada rakit,
 * grup tiang, atau penurunan konsolidasi — dan layar menyatakan itu.
 *
 * Seluruh angka dihitung server lewat /api/geotech/*; layar ini tidak
 * memakai rumus sendiri.
 */
import { useState } from "react";
import { api } from "../lib/api";

interface GroupResult {
  n_pile: number;
  efficiency: number;
  governing: string;
  single_pile_ultimate_kN: number;
  group_ultimate_individual_kN: number;
  group_ultimate_block_kN: number;
  group_ultimate_kN: number;
  group_allowable_kN: number;
  block_geometry: { width_m: number; depth_m: number };
  notes: string[];
}

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface Check {
  name: string;
  clause: string;
  demand: number;
  capacity: number;
  unit: string;
  ratio: number;
  ok: boolean;
  detail: string;
}

interface DesignResult {
  checks: Check[];
  summary: {
    ok: boolean;
    governing: Check;
    max_ratio: number;
    min_capacity: number;
    count: number;
  };
  factors?: Record<string, number>;
  [key: string]: unknown;
}

const fmt = (v: number, d = 2) =>
  v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });

export default function FoundationWorkspace({ log }: Props) {
  const [tab, setTab] = useState<"shallow" | "pile" | "group">("shallow");

  // Daya dukung dangkal (Terzaghi)
  const [bear, setBear] = useState({ c: 25, phi_deg: 30, gamma: 18, B: 1.5, Df: 1.2 });
  // Tiang tunggal
  const [pile, setPile] = useState({ diameter: 0.4, length: 12, skin_friction: 35, end_bearing: 400 });
  // Grup tiang
  const [group, setGroup] = useState({ n_rows: 2, n_cols: 2, spacing: 1.2 });
  const [groupRes, setGroupRes] = useState<GroupResult | null>(null);

  const [res, setRes] = useState<DesignResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      if (tab === "group") {
        const g = await api.geotechPileGroup<GroupResult>({ ...pile, ...group });
        setGroupRes(g);
        log("ok", `Grup tiang ${g.n_pile} tiang: kapasitas izin ${fmt(g.group_allowable_kN)} kN (η=${fmt(g.efficiency, 3)}, menentukan: ${g.governing}).`);
        log("solver", `Individual ${fmt(g.group_ultimate_individual_kN)} kN vs blok ${fmt(g.group_ultimate_block_kN)} kN.`);
        return;
      }
      const r = tab === "shallow"
        ? await api.geotechBearing(bear)
        : await api.geotechPile(pile);
      setRes(r as DesignResult);
      const g = (r as DesignResult).summary.governing;
      log("ok", `${g.name}: kapasitas ${fmt(g.capacity)} ${g.unit} (${g.clause}).`);
      log("solver", g.detail);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Perhitungan pondasi gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const num = (
    label: string, value: number, key: string,
    set: (v: number) => void, unit: string,
  ) => (
    <div className="field" style={{ margin: 0, width: 132 }} key={key}>
      <label>{label} <span className="muted">({unit})</span></label>
      <input
        type="number" value={value} step="any"
        onChange={(e) => { set(Number(e.target.value)); setRes(null); }}
        aria-label={label}
      />
    </div>
  );

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Rekayasa Pondasi</h3>
        <span className="badge info">Terzaghi + tiang tunggal</span>
        <span className="badge warn">rakit &amp; grup tiang belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Angka dihitung server dari masukan Anda. Parameter tanah (c, φ, γ, tahanan satuan)
        <b> harus berasal dari penyelidikan tanah</b> — layar ini tidak menebaknya.
      </div>

      <div className="row wrap" style={{ gap: 8, marginBottom: 12 }}>
        <button className={`btn sm${tab === "shallow" ? " primary" : ""}`}
          onClick={() => { setTab("shallow"); setRes(null); }}>
          Daya dukung dangkal
        </button>
        <button className={`btn sm${tab === "pile" ? " primary" : ""}`}
          onClick={() => { setTab("pile"); setRes(null); setGroupRes(null); }}>
          Tiang tunggal
        </button>
        <button className={`btn sm${tab === "group" ? " primary" : ""}`}
          onClick={() => { setTab("group"); setRes(null); setGroupRes(null); }}>
          Grup tiang
        </button>
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 12 }}>
        {tab === "shallow" ? (
          <>
            {num("Kohesi c", bear.c, "c", (v) => setBear({ ...bear, c: v }), "kPa")}
            {num("Sudut geser φ", bear.phi_deg, "phi", (v) => setBear({ ...bear, phi_deg: v }), "°")}
            {num("Berat volume γ", bear.gamma, "gamma", (v) => setBear({ ...bear, gamma: v }), "kN/m³")}
            {num("Lebar B", bear.B, "B", (v) => setBear({ ...bear, B: v }), "m")}
            {num("Kedalaman Df", bear.Df, "Df", (v) => setBear({ ...bear, Df: v }), "m")}
          </>
        ) : (
          <>
            {num("Diameter", pile.diameter, "d", (v) => setPile({ ...pile, diameter: v }), "m")}
            {num("Panjang", pile.length, "L", (v) => setPile({ ...pile, length: v }), "m")}
            {num("Tahanan gesek", pile.skin_friction, "fs", (v) => setPile({ ...pile, skin_friction: v }), "kPa")}
            {num("Tahanan ujung", pile.end_bearing, "qb", (v) => setPile({ ...pile, end_bearing: v }), "kPa")}
            {tab === "group" && (
              <>
                {num("Jumlah baris", group.n_rows, "nr", (v) => setGroup({ ...group, n_rows: v }), "baris")}
                {num("Jumlah kolom", group.n_cols, "nc", (v) => setGroup({ ...group, n_cols: v }), "kolom")}
                {num("Jarak tiang", group.spacing, "s", (v) => setGroup({ ...group, spacing: v }), "m")}
              </>
            )}
          </>
        )}
        <div className="grow" />
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Hitung"}
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)" }}>{err}</div>}

      {res && (
        <>
          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Kapasitas izin</div>
              <div className="v mono">{fmt(res.summary.min_capacity)} {res.summary.governing.unit}</div></div>
            <div className="kv"><div className="k">Rasio</div>
              <div className="v" style={{ color: res.summary.ok ? "var(--ok)" : "var(--bad)" }}>
                {fmt(res.summary.max_ratio, 3)}
              </div></div>
            <div className="kv"><div className="k">Jumlah pemeriksaan</div><div className="v">{res.summary.count}</div></div>
          </div>

          {tab === "group" && groupRes && (
            <div className="kv-grid" style={{ marginBottom: 12 }}>
              <div className="kv"><div className="k">Jumlah tiang</div><div className="v mono">{groupRes.n_pile}</div></div>
              <div className="kv"><div className="k">Efisiensi η</div><div className="v mono">{fmt(groupRes.efficiency, 4)}</div></div>
              <div className="kv"><div className="k">Menentukan</div><div className="v small">{groupRes.governing}</div></div>
              <div className="kv"><div className="k">Individual</div><div className="v mono">{fmt(groupRes.group_ultimate_individual_kN, 1)} kN</div></div>
              <div className="kv"><div className="k">Blok</div><div className="v mono">{fmt(groupRes.group_ultimate_block_kN, 1)} kN</div></div>
              <div className="kv"><div className="k">Kapasitas izin</div><div className="v mono">{fmt(groupRes.group_allowable_kN, 1)} kN</div></div>
            </div>
          )}

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Pemeriksaan
          </div>
          <table className="table" style={{ marginBottom: 14 }}>
            <thead>
              <tr><th>Pemeriksaan</th><th>Acuan</th><th>Tegangan</th><th>Kapasitas</th><th>Sat.</th><th>Rincian</th></tr>
            </thead>
            <tbody>
              {res.checks.map((c) => (
                <tr key={c.name}>
                  <td>{c.name}</td>
                  <td className="small muted">{c.clause}</td>
                  <td className="mono">{fmt(c.demand)}</td>
                  <td className="mono">{fmt(c.capacity)}</td>
                  <td className="mono">{c.unit}</td>
                  <td className="small">{c.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>

          {res.factors && (
            <div className="small mono muted">
              Faktor: {Object.entries(res.factors).map(([k, v]) => `${k}=${fmt(v, 3)}`).join(" · ")}
            </div>
          )}

          <div className="note small" style={{ marginTop: 12, borderColor: "var(--warn)" }}>
            <b>Batas:</b> kapasitas izin bukan izin kerja. Hasil ini memakai faktor keamanan
            global (SF), bukan faktor beban & tahanan (LRFD). Rakit, grup tiang, penurunan
            konsolidasi, dan likuifaksi belum dimodelkan.
          </div>
        </>
      )}
    </div>
  );
}
