/**
 * Estimasi Biaya Konstruksi (#24) — analisis varians biaya (earned value).
 *
 * Dulu layar ini identik dengan #23 (memuat harga + BOQ contoh yang sama), jadi
 * dua kartu katalog membuka layar yang sama. Sekarang pembagiannya jelas:
 *   #23 Quantity Surveying -> menyusun BOQ (volume x harga).
 *   #24 Estimasi Biaya     -> mengukur kinerja biaya atas BOQ itu: PV, EV, AC,
 *                             CPI, SPI, dan prakiraan biaya akhir.
 *
 * Satuan adalah sumber kesalahan yang paling mudah terjadi di sini: mesin
 * meminta progres dalam PERSEN 0..100 dan biaya dalam RUPIAH. Layar menuliskan
 * satuannya pada label, dan memperingatkan bila progres diisi 0..1.
 */
import { useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface EvResult {
  bac: number; pv: number; ev: number; ac: number;
  cv: number; sv: number; cpi: number | null; spi: number | null;
  cost_status: string; schedule_status: string;
  eac?: number | null; etc?: number | null; vac?: number | null;
  notes?: string[];
}

const money = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : "Rp " + v.toLocaleString("id-ID", { maximumFractionDigits: 0 });
const ratio = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : v.toLocaleString("id-ID", { minimumFractionDigits: 3, maximumFractionDigits: 3 });

export default function EstimationWorkspace({ log }: Props) {
  const [bac, setBac] = useState(5_000_000_000);
  const [planned, setPlanned] = useState(40);
  const [actual, setActual] = useState(35);
  const [ac, setAc] = useState(1_900_000_000);
  const [res, setRes] = useState<EvResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // Peringatan satuan: progres 0..1 adalah kekeliruan yang paling sering.
  const looksFraction = planned <= 1 && actual <= 1;

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const r = await api.costEarnedValue<EvResult>({
        bac, planned_progress: planned, actual_progress: actual, actual_cost: ac,
      });
      setRes(r);
      log("ok", `Varians: CPI ${ratio(r.cpi)}, SPI ${ratio(r.spi)}.`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Analisis varians gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Estimasi Biaya Konstruksi</h3>
        <span className="badge info">earned value</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Angka ini <b>mengukur</b> kinerja biaya proyek yang sudah disusun BOQ-nya di
        #23. Progres diisi dalam <b>persen 0–100</b> dan biaya dalam <b>rupiah</b> —
        bukan fraksi 0–1.
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 10, marginBottom: 12 }}>
        <label className="field" style={{ margin: 0 }}>
          <span>BAC — anggaran total (Rp)</span>
          <input type="number" value={bac} aria-label="BAC"
            onChange={(e) => setBac(Number(e.target.value))} />
        </label>
        <label className="field" style={{ margin: 0 }}>
          <span>Progres rencana (%)</span>
          <input type="number" value={planned} aria-label="progres rencana"
            onChange={(e) => setPlanned(Number(e.target.value))} />
        </label>
        <label className="field" style={{ margin: 0 }}>
          <span>Progres aktual (%)</span>
          <input type="number" value={actual} aria-label="progres aktual"
            onChange={(e) => setActual(Number(e.target.value))} />
        </label>
        <label className="field" style={{ margin: 0 }}>
          <span>AC — biaya aktual terpakai (Rp)</span>
          <input type="number" value={ac} aria-label="biaya aktual"
            onChange={(e) => setAc(Number(e.target.value))} />
        </label>
      </div>

      {looksFraction && (
        <div className="note small" style={{ borderColor: "var(--warn)", marginBottom: 12 }}>
          Progres yang Anda isi ≤ 1. Bila maksudnya 40%, tulis <b>40</b> — bukan 0,40.
          Mesin membaca persen penuh; 0,40 akan terbaca sebagai 0,4%.
        </div>
      )}

      <button className="btn primary" onClick={run} disabled={busy} style={{ marginBottom: 12 }}>
        {busy ? "Menghitung…" : "Analisis varians"}
      </button>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {res && (
        <>
          <div className="kv-grid" style={{ marginBottom: 12 }}>
            <div className="kv"><div className="k">PV — nilai rencana</div><div className="v mono">{money(res.pv)}</div></div>
            <div className="kv"><div className="k">EV — nilai hasil</div><div className="v mono">{money(res.ev)}</div></div>
            <div className="kv"><div className="k">AC — biaya aktual</div><div className="v mono">{money(res.ac)}</div></div>
            <div className="kv"><div className="k">CV — varians biaya</div><div className="v mono" style={{ color: res.cv < 0 ? "var(--bad)" : "var(--ok)" }}>{money(res.cv)}</div></div>
            <div className="kv"><div className="k">SV — varians jadwal</div><div className="v mono" style={{ color: res.sv < 0 ? "var(--bad)" : "var(--ok)" }}>{money(res.sv)}</div></div>
            <div className="kv"><div className="k">CPI</div><div className="v mono">{ratio(res.cpi)}</div></div>
            <div className="kv"><div className="k">SPI</div><div className="v mono">{ratio(res.spi)}</div></div>
            {res.eac !== undefined && <div className="kv"><div className="k">EAC — prakiraan akhir</div><div className="v mono">{money(res.eac)}</div></div>}
            {res.vac !== undefined && <div className="kv"><div className="k">VAC — selisih akhir</div><div className="v mono">{money(res.vac)}</div></div>}
          </div>

          <div className="note small" style={{ marginBottom: 10 }}>
            <b>Status biaya:</b> {res.cost_status}. <b>Status jadwal:</b> {res.schedule_status}.
          </div>

          {res.notes && res.notes.length > 0 && (
            <ul className="small muted" style={{ margin: "0 0 8px 18px" }}>
              {res.notes.map((n, i) => <li key={i}>{n}</li>)}
            </ul>
          )}
          <p className="small muted">
            Progres fisik adalah hasil pengukuran Anda, bukan taksiran modul. Prakiraan
            biaya akhir memakai asumsi yang dinyatakan di atas, bukan janji.
          </p>
        </>
      )}
    </div>
  );
}
