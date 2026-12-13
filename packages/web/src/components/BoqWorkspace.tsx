/**
 * Quantity Surveying & BOQ (#23).
 *
 * Dulu layar ini hanya menekan endpoint demo: angkanya tetap, tidak peduli
 * proyek apa yang dibuka. Sekarang harga dan volume berasal dari pengguna,
 * dan dikirim ke `POST /api/cost/bq` yang menegakkan aturan provenance —
 * setiap harga WAJIB punya sumber dan tanggal berlaku.
 *
 * Layar tidak menghitung biaya sendiri: seluruh total adalah keluaran mesin.
 */
import { useState } from "react";
import { api, type Bq } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface PriceRow {
  code: string; description: string; unit: string;
  unit_price: number; source: string; effective_date: string;
}
interface LineRow {
  code: string; description: string; unit: string;
  quantity: number; price_code: string;
}

/** Contoh awal ditandai jelas sebagai contoh; pengguna wajib menggantinya. */
const DEMO_PRICES: PriceRow[] = [
  { code: "M01", description: "Beton readymix K-300", unit: "m3", unit_price: 1250000, source: "CONTOH SINTETIS", effective_date: "2026-01-01" },
  { code: "M02", description: "Besi beton D13", unit: "kg", unit_price: 14500, source: "CONTOH SINTETIS", effective_date: "2026-01-01" },
  { code: "W01", description: "Pekerja terampil", unit: "org-hari", unit_price: 185000, source: "CONTOH SINTETIS", effective_date: "2026-01-01" },
];
const DEMO_LINES: LineRow[] = [
  { code: "A.1", description: "Kolom beton K-300", unit: "m3", quantity: 12.5, price_code: "M01" },
  { code: "A.2", description: "Pembesian kolom", unit: "kg", quantity: 1240, price_code: "M02" },
];

const num = (v: number, d = 2) =>
  v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
const money = (v: number) => "Rp " + v.toLocaleString("id-ID", { maximumFractionDigits: 0 });

export default function BoqWorkspace({ log }: Props) {
  const [prices, setPrices] = useState<PriceRow[]>(DEMO_PRICES);
  const [lines, setLines] = useState<LineRow[]>(DEMO_LINES);
  const [overhead, setOverhead] = useState(8);
  const [tax, setTax] = useState(11);
  const [res, setRes] = useState<Bq | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const setPrice = (i: number, patch: Partial<PriceRow>) =>
    setPrices((p) => p.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const setLine = (i: number, patch: Partial<LineRow>) =>
    setLines((l) => l.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      // Harga contoh tidak boleh ikut terkirim diam-diam: server akan menolak
      // bila sumber kosong, dan itu memang yang kita inginkan.
      const r = await api.costBq<Bq>({
        prices, lines, overhead_percent: overhead, tax_percent: tax,
      });
      setRes(r);
      log("ok", `BOQ: ${lines.length} baris, ${prices.length} harga.`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Perhitungan BOQ gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const synthetic = prices.filter((p) => /sintetis/i.test(p.source)).length;

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Quantity Surveying &amp; BOQ</h3>
        <span className={`badge ${synthetic ? "warn" : "ok"}`}>
          {synthetic ? `${synthetic} harga contoh sintetis` : "harga Anda"}
        </span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Volume dan harga di bawah <b>milik Anda</b>. Server menolak harga tanpa sumber dan
        tanggal berlaku — itu yang membuat BOQ ini bisa dipertanggungjawabkan.
      </div>

      <h4 style={{ margin: "0 0 6px" }}>Basis harga</h4>
      <table className="table small" style={{ marginBottom: 14 }}>
        <thead>
          <tr><th>Kode</th><th>Uraian</th><th>Sat.</th><th>Harga satuan</th><th>Sumber</th><th>Berlaku</th></tr>
        </thead>
        <tbody>
          {prices.map((p, i) => (
            <tr key={i}>
              <td><input value={p.code} aria-label="kode harga" onChange={(e) => setPrice(i, { code: e.target.value })} style={{ width: 62 }} /></td>
              <td><input value={p.description} aria-label="uraian harga" onChange={(e) => setPrice(i, { description: e.target.value })} style={{ width: "100%" }} /></td>
              <td><input value={p.unit} aria-label="satuan harga" onChange={(e) => setPrice(i, { unit: e.target.value })} style={{ width: 62 }} /></td>
              <td><input type="number" value={p.unit_price} aria-label="harga satuan" onChange={(e) => setPrice(i, { unit_price: Number(e.target.value) })} style={{ width: 120 }} /></td>
              <td><input value={p.source} aria-label="sumber harga" onChange={(e) => setPrice(i, { source: e.target.value })} style={{ width: 130 }} /></td>
              <td><input value={p.effective_date} aria-label="tanggal berlaku" onChange={(e) => setPrice(i, { effective_date: e.target.value })} style={{ width: 100 }} /></td>
            </tr>
          ))}
        </tbody>
      </table>

      <h4 style={{ margin: "0 0 6px" }}>Baris BOQ</h4>
      <table className="table small" style={{ marginBottom: 12 }}>
        <thead>
          <tr><th>Kode</th><th>Uraian pekerjaan</th><th>Sat.</th><th>Volume</th><th>Kode harga</th></tr>
        </thead>
        <tbody>
          {lines.map((l, i) => (
            <tr key={i}>
              <td><input value={l.code} aria-label="kode baris" onChange={(e) => setLine(i, { code: e.target.value })} style={{ width: 62 }} /></td>
              <td><input value={l.description} aria-label="uraian baris" onChange={(e) => setLine(i, { description: e.target.value })} style={{ width: "100%" }} /></td>
              <td><input value={l.unit} aria-label="satuan baris" onChange={(e) => setLine(i, { unit: e.target.value })} style={{ width: 62 }} /></td>
              <td><input type="number" value={l.quantity} aria-label="volume" onChange={(e) => setLine(i, { quantity: Number(e.target.value) })} style={{ width: 90 }} /></td>
              <td><input value={l.price_code} aria-label="kode harga baris" onChange={(e) => setLine(i, { price_code: e.target.value })} style={{ width: 80 }} /></td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="row wrap" style={{ marginBottom: 12, gap: 10, alignItems: "center" }}>
        <label className="small muted">Overhead %&nbsp;
          <input type="number" value={overhead} aria-label="overhead" onChange={(e) => setOverhead(Number(e.target.value))} style={{ width: 64 }} />
        </label>
        <label className="small muted">Pajak %&nbsp;
          <input type="number" value={tax} aria-label="pajak" onChange={(e) => setTax(Number(e.target.value))} style={{ width: 64 }} />
        </label>
        <button className="btn primary" onClick={run} disabled={busy}>
          {busy ? "Menghitung…" : "Hitung BOQ"}
        </button>
        <button className="btn" onClick={() => { setPrices((p) => [...p, { code: "", description: "", unit: "", unit_price: 0, source: "", effective_date: "" }]); }}>
          Tambah harga
        </button>
        <button className="btn" onClick={() => { setLines((l) => [...l, { code: "", description: "", unit: "", quantity: 0, price_code: "" }]); }}>
          Tambah baris
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {res && (
        <>
          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Subtotal</div><div className="v mono">{money(res.subtotal ?? 0)}</div></div>
            <div className="kv"><div className="k">Overhead</div><div className="v mono">{money(res.overhead ?? 0)}</div></div>
            <div className="kv"><div className="k">Pajak</div><div className="v mono">{money(res.tax ?? 0)}</div></div>
            <div className="kv"><div className="k">Total</div><div className="v mono"><b>{money(res.total ?? 0)}</b></div></div>
          </div>

          {(res.rows ?? []).length > 0 && (
            <table className="table small">
              <thead><tr><th>Kode</th><th>Uraian</th><th>Vol</th><th>Sat.</th><th>Harga</th><th>Jumlah</th></tr></thead>
              <tbody>
                {res.rows.map((r, i) => (
                  <tr key={i}>
                    <td className="mono">{r.code}</td>
                    <td>{r.description}</td>
                    <td className="mono">{num(r.quantity, 2)}</td>
                    <td>{r.unit}</td>
                    <td className="mono">{money(r.unit_price ?? 0)}</td>
                    <td className="mono">{money(r.amount ?? 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <p className="small muted" style={{ marginTop: 8 }}>
            Seluruh angka di atas adalah keluaran mesin biaya dari harga dan volume yang Anda
            isi. Layar ini tidak menebak harga dan tidak menambahkan pos yang tidak Anda masukkan.
          </p>
        </>
      )}
    </div>
  );
}
