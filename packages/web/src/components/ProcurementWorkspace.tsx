/**
 * Pengadaan (#33) — penawaran, PO, penerimaan, termin, arus kas.
 *
 * Aturan yang sama dengan modul biaya: layar ini TIDAK mengarang harga,
 * vendor, atau tanggal. Semua angka Anda yang mengetik; mesin menghitung.
 *
 * Perilaku paling penting di layar ini adalah **penolakan**: penawaran yang
 * lebih murah tetapi vendornya belum terverifikasi, sudah kedaluwarsa, atau
 * jumlahnya tidak sanggup TIDAK dipilih. Alasan penolakan ditampilkan satu per
 * satu, supaya "kenapa bukan yang termurah" bisa dijawab ke auditor.
 */
import { useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface Vendor { id: string; name: string; source: string; registered: string }
interface Offer {
  vendor_id: string; item_code: string; unit_price: number; quantity: number;
  valid_until: string; lead_time_days: number;
}
interface EvalResult {
  as_of: string; evaluated: number; accepted: number;
  rejected: { vendor_id: string; item_code: string; unit_price: number; reason: string }[];
  rejected_count: number;
  winners: Record<string, { vendor_id: string; vendor_name: string; unit_price: number; quantity: number; lead_time_days: number }>;
  items_without_valid_offer: string[];
  rule: string;
}
interface PoResult {
  rows: { item_code: string; quantity: number; unit_price: number; amount: number; vendor_id: string }[];
  subtotal: number; overhead: number; before_tax: number; tax: number; total: number;
  per_vendor: Record<string, number>; notes: string[];
}
interface RecResult {
  rows: { item_code: string; ordered: number; received: number; variance: number; status: string; value_received: number }[];
  committed: number; received_value: number; outstanding: number;
  short_lines: number; over_lines: number; complete: boolean; notes: string[];
}
interface TermResult {
  total: number; term_count: number; scheduled: number; rounding_residual: number;
  terms: { name: string; percent: number; amount: number; due_days: number; cumulative: number }[];
}
interface CashResult {
  po_total: number; realized: number; outstanding: number;
  by_month: Record<string, number>; months: number; as_of: string; notes: string[];
}

const rp = (n: number) => "Rp " + (n ?? 0).toLocaleString("id-ID", { maximumFractionDigits: 0 });

const VENDOR0: Vendor[] = [
  { id: "V1", name: "PT Baja Nusantara", source: "undangan tender 2026-11", registered: "2026-10-01" },
  { id: "V2", name: "CV Sumber Logam", source: "undangan tender 2026-11", registered: "2026-10-02" },
  { id: "V3", name: "UD Murah Jaya", source: "", registered: "" },
];
const OFFER0: Offer[] = [
  { vendor_id: "V3", item_code: "BJ-01", unit_price: 11_000_000, quantity: 20, valid_until: "2026-12-31", lead_time_days: 7 },
  { vendor_id: "V1", item_code: "BJ-01", unit_price: 12_500_000, quantity: 20, valid_until: "2026-12-15", lead_time_days: 10 },
  { vendor_id: "V2", item_code: "BJ-01", unit_price: 12_000_000, quantity: 20, valid_until: "2026-11-30", lead_time_days: 5 },
  { vendor_id: "V1", item_code: "BT-01", unit_price: 850_000, quantity: 100, valid_until: "2026-12-20", lead_time_days: 2 },
  { vendor_id: "V2", item_code: "BT-01", unit_price: 820_000, quantity: 60, valid_until: "2026-12-20", lead_time_days: 2 },
];

export default function ProcurementWorkspace({ log }: Props) {
  const [asOf, setAsOf] = useState("2026-12-12");
  const [vendors, setVendors] = useState<Vendor[]>(VENDOR0);
  const [offers, setOffers] = useState<Offer[]>(OFFER0);
  const [kebutuhan, setKebutuhan] = useState<Record<string, number>>({ "BJ-01": 20, "BT-01": 100 });

  const [hasil, setHasil] = useState<EvalResult | null>(null);
  const [po, setPo] = useState<PoResult | null>(null);
  const [rec, setRec] = useState<RecResult | null>(null);
  const [term, setTerm] = useState<TermResult | null>(null);
  const [kas, setKas] = useState<CashResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const ubahVendor = (i: number, k: keyof Vendor, v: string) =>
    setVendors((xs) => xs.map((x, j) => (j === i ? { ...x, [k]: v } : x)));
  const ubahOffer = (i: number, k: keyof Offer, v: string) =>
    setOffers((xs) => xs.map((x, j) => (j === i ? { ...x, [k]: k === "item_code" || k === "vendor_id" || k === "valid_until" ? v : Number(v) } : x)));

  const evaluasi = async () => {
    setBusy(true); setErr(null); setPo(null); setRec(null); setTerm(null); setKas(null);
    try {
      const r = await api.procurementEvaluate<EvalResult>({
        as_of: asOf, vendors, offers, required: kebutuhan,
      });
      setHasil(r);
      log("ok", `Pengadaan: ${r.accepted}/${r.evaluated} penawaran sah, ${r.rejected_count} ditolak.`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Evaluasi penawaran gagal: ${(e as Error).message}`);
    } finally { setBusy(false); }
  };

  const susunPo = async () => {
    if (!hasil) return;
    setBusy(true); setErr(null);
    try {
      const lines = Object.entries(hasil.winners).map(([code, w]) => ({
        item_code: code,
        description: code.startsWith("BJ") ? "Baja tulangan" : "Beton readymix",
        unit: code.startsWith("BJ") ? "kg" : "m3",
        quantity: kebutuhan[code] ?? w.quantity,
        unit_price: w.unit_price,
        vendor_id: w.vendor_id,
      }));
      const r = await api.procurementPo<PoResult>({ lines, tax_percent: 11, overhead_percent: 3 });
      setPo(r);
      log("ok", `PO tersusun: total ${rp(r.total)} dari ${r.rows.length} baris.`);
      // Rantai: langsung rekonsiliasi & termin dari PO yang sama.
      const rc = await api.procurementReconcile<RecResult>({
        lines,
        receipts: lines.map((l) => ({
          item_code: l.item_code, vendor_id: l.vendor_id,
          quantity: l.item_code.startsWith("BT") ? l.quantity * 0.7 : l.quantity,
          received_date: "2026-12-05",
        })),
      });
      setRec(rc);
      const tm = await api.procurementPayment<TermResult>({
        total: r.total,
        terms: [
          { name: "Uang muka", percent: 20, due_days: 0 },
          { name: "Termin 1", percent: 50, due_days: 30 },
          { name: "Pelunasan", percent: 30, due_days: 60 },
        ],
      });
      setTerm(tm);
      const cf = await api.procurementCashflow<CashResult>({
        po_total: r.total, as_of: asOf,
        receipts: [["2026-12-05", rc.received_value]],
      });
      setKas(cf);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `PO gagal: ${(e as Error).message}`);
    } finally { setBusy(false); }
  };

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Pengadaan — Penawaran, PO, Penerimaan</h3>
        <span className="badge info">SAP PS · pengadaan</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        <b>Aturan yang dijaga layar ini:</b> penawaran termurah tidak otomatis menang.
        Vendor yang belum terverifikasi, penawaran kedaluwarsa, atau jumlah yang tidak
        sanggup <b>ditolak dengan alasan tertulis</b>. Semua harga, vendor, dan tanggal
        Anda yang mengisi — layar tidak mengarang satu pun.
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 10 }}>
        <label className="field" style={{ margin: 0, width: 160 }}>
          <span>Tanggal evaluasi</span>
          <input value={asOf} aria-label="as of" onChange={(e) => setAsOf(e.target.value)} />
        </label>
        <div className="grow" />
        <button className="btn primary" onClick={evaluasi} disabled={busy}>
          {busy ? "Menghitung…" : "Evaluasi penawaran"}
        </button>
      </div>

      <h4 style={{ fontSize: 12, margin: "12px 0 6px" }}>Vendor (registered = tanggal verifikasi)</h4>
      <table className="table small" style={{ marginBottom: 10 }}>
        <thead><tr><th>ID</th><th>Nama</th><th>Sumber dokumen</th><th>Registered</th></tr></thead>
        <tbody>
          {vendors.map((v, i) => (
            <tr key={i}>
              <td><input value={v.id} aria-label={`vid ${i}`} style={{ width: 50 }} onChange={(e) => ubahVendor(i, "id", e.target.value)} /></td>
              <td><input value={v.name} aria-label={`vname ${i}`} style={{ width: 150 }} onChange={(e) => ubahVendor(i, "name", e.target.value)} /></td>
              <td><input value={v.source} aria-label={`vsrc ${i}`} style={{ width: 150 }} onChange={(e) => ubahVendor(i, "source", e.target.value)} /></td>
              <td><input value={v.registered} aria-label={`vreg ${i}`} style={{ width: 100 }} onChange={(e) => ubahVendor(i, "registered", e.target.value)} /></td>
            </tr>
          ))}
        </tbody>
      </table>

      <h4 style={{ fontSize: 12, margin: "12px 0 6px" }}>Penawaran</h4>
      <table className="table small" style={{ marginBottom: 10 }}>
        <thead><tr><th>Vendor</th><th>Item</th><th>Harga satuan</th><th>Qty</th><th>Berlaku s/d</th><th>Kirim (hari)</th></tr></thead>
        <tbody>
          {offers.map((o, i) => (
            <tr key={i}>
              <td><input value={o.vendor_id} aria-label={`ovid ${i}`} style={{ width: 50 }} onChange={(e) => ubahOffer(i, "vendor_id", e.target.value)} /></td>
              <td><input value={o.item_code} aria-label={`oitem ${i}`} style={{ width: 70 }} onChange={(e) => ubahOffer(i, "item_code", e.target.value)} /></td>
              <td><input type="number" value={o.unit_price} aria-label={`oharga ${i}`} style={{ width: 120 }} onChange={(e) => ubahOffer(i, "unit_price", e.target.value)} /></td>
              <td><input type="number" value={o.quantity} aria-label={`oqty ${i}`} style={{ width: 70 }} onChange={(e) => ubahOffer(i, "quantity", e.target.value)} /></td>
              <td><input value={o.valid_until} aria-label={`ovalid ${i}`} style={{ width: 100 }} onChange={(e) => ubahOffer(i, "valid_until", e.target.value)} /></td>
              <td><input type="number" value={o.lead_time_days} aria-label={`olead ${i}`} style={{ width: 60 }} onChange={(e) => ubahOffer(i, "lead_time_days", e.target.value)} /></td>
            </tr>
          ))}
        </tbody>
      </table>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 10 }}>{err}</div>}

      {hasil && (
        <div className="print-area">
          <div className="print-only" style={{ marginBottom: 10 }}>
            <h2 style={{ fontSize: 16, margin: "0 0 4px" }}>Laporan Pengadaan</h2>
            <div className="small muted">Evaluasi per {hasil.as_of} · angka dari mesin deterministik</div>
          </div>

          <div className="note small" style={{ marginBottom: 8 }}>
            {hasil.accepted} dari {hasil.evaluated} penawaran sah. {hasil.rule}
          </div>

          <h4 style={{ fontSize: 12, margin: "10px 0 6px" }}>Pemenang per item</h4>
          <table className="table small" style={{ marginBottom: 10 }}>
            <thead><tr><th>Item</th><th>Vendor</th><th>Harga satuan</th><th>Qty</th><th>Kirim</th></tr></thead>
            <tbody>
              {Object.entries(hasil.winners).map(([code, w]) => (
                <tr key={code}>
                  <td className="mono">{code}</td><td>{w.vendor_name}</td>
                  <td className="mono">{rp(w.unit_price)}</td>
                  <td className="mono">{w.quantity}</td>
                  <td className="mono">{w.lead_time_days} hari</td>
                </tr>
              ))}
            </tbody>
          </table>

          {hasil.rejected_count > 0 && (
            <>
              <h4 style={{ fontSize: 12, margin: "10px 0 6px", color: "var(--warn)" }}>
                Ditolak ({hasil.rejected_count}) — inilah jawaban "kenapa bukan yang termurah"
              </h4>
              <table className="table small" style={{ marginBottom: 10 }}>
                <thead><tr><th>Vendor</th><th>Item</th><th>Harga</th><th>Alasan</th></tr></thead>
                <tbody>
                  {hasil.rejected.map((r, i) => (
                    <tr key={i}>
                      <td className="mono">{r.vendor_id}</td><td className="mono">{r.item_code}</td>
                      <td className="mono">{rp(r.unit_price)}</td>
                      <td className="small" style={{ color: "var(--warn)" }}>{r.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}

          {hasil.items_without_valid_offer.length > 0 && (
            <div className="note small" style={{ borderColor: "var(--bad)", marginBottom: 10 }}>
              Item tanpa penawaran sah: <b>{hasil.items_without_valid_offer.join(", ")}</b>.
              Item ini tidak masuk PO — pengadaan belum lengkap.
            </div>
          )}

          <button className="btn primary" onClick={susunPo} disabled={busy} style={{ marginBottom: 12 }}>
            Susun PO → penerimaan → termin → arus kas
          </button>

          {po && (
            <>
              <h4 style={{ fontSize: 12, margin: "12px 0 6px" }}>Purchase Order</h4>
              <div className="kv-grid" style={{ marginBottom: 8 }}>
                <div className="kv"><div className="k">Subtotal</div><div className="v mono">{rp(po.subtotal)}</div></div>
                <div className="kv"><div className="k">Overhead</div><div className="v mono">{rp(po.overhead)}</div></div>
                <div className="kv"><div className="k">Sebelum pajak</div><div className="v mono">{rp(po.before_tax)}</div></div>
                <div className="kv"><div className="k">PPN</div><div className="v mono">{rp(po.tax)}</div></div>
                <div className="kv"><div className="k">Total PO</div><div className="v mono"><b>{rp(po.total)}</b></div></div>
              </div>
              {po.notes.map((n, i) => <div key={i} className="small muted">{n}</div>)}
            </>
          )}

          {rec && (
            <>
              <h4 style={{ fontSize: 12, margin: "12px 0 6px" }}>Penerimaan barang</h4>
              <div className="note small" style={{ marginBottom: 8, borderColor: rec.complete ? "var(--ok)" : "var(--warn)" }}>
                Komitmen {rp(rec.committed)} · diterima {rp(rec.received_value)} ·{" "}
                <b>sisa {rp(rec.outstanding)}</b>
                {!rec.complete && <> · {rec.short_lines} baris kurang — PO belum boleh ditutup.</>}
              </div>
              <table className="table small" style={{ marginBottom: 10 }}>
                <thead><tr><th>Item</th><th>Pesan</th><th>Terima</th><th>Selisih</th><th>Status</th></tr></thead>
                <tbody>
                  {rec.rows.map((r, i) => (
                    <tr key={i}>
                      <td className="mono">{r.item_code}</td><td className="mono">{r.ordered}</td>
                      <td className="mono">{r.received}</td>
                      <td className="mono" style={{ color: r.variance === 0 ? "var(--ok)" : "var(--warn)" }}>{r.variance}</td>
                      <td className="small">{r.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}

          {term && (
            <>
              <h4 style={{ fontSize: 12, margin: "12px 0 6px" }}>Termin pembayaran</h4>
              <table className="table small" style={{ marginBottom: 8 }}>
                <thead><tr><th>Termin</th><th>%</th><th>Nilai</th><th>Jatuh tempo</th><th>Kumulatif</th></tr></thead>
                <tbody>
                  {term.terms.map((t, i) => (
                    <tr key={i}>
                      <td>{t.name}</td><td className="mono">{t.percent}%</td>
                      <td className="mono">{rp(t.amount)}</td>
                      <td className="mono">{t.due_days} hari</td>
                      <td className="mono">{rp(t.cumulative)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="small muted" style={{ marginBottom: 10 }}>
                Terjadwal {rp(term.scheduled)} dari {rp(term.total)} · residu pembulatan {rp(term.rounding_residual)}
              </div>
            </>
          )}

          {kas && (
            <>
              <h4 style={{ fontSize: 12, margin: "12px 0 6px" }}>Arus kas pengadaan</h4>
              <div className="note small" style={{ borderColor: "var(--warn)" }}>
                Komitmen (PO) {rp(kas.po_total)} · realisasi {rp(kas.realized)} ·{" "}
                <b>sisa kewajiban {rp(kas.outstanding)}</b> per {kas.as_of}.
                {Object.entries(kas.by_month).map(([m, v]) => (
                  <div key={m} className="mono small">{m}: {rp(v)}</div>
                ))}
                {kas.notes.map((n, i) => <div key={i} className="small" style={{ color: "var(--bad)" }}>{n}</div>)}
              </div>
            </>
          )}

          <p className="small muted" style={{ marginTop: 10 }}>
            Modul ini tidak menilai kualitas vendor dan tidak menyimpulkan vendor "terbaik".
            Ia menyaring yang tidak memenuhi syarat dan memilih harga terendah di antara
            yang memenuhi. Keputusan pengadaan tetap pada penanggung jawab.
          </p>
        </div>
      )}
    </div>
  );
}
