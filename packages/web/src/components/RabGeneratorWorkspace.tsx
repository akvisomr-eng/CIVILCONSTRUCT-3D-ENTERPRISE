/**
 * Generator RAB (#30).
 *
 * Alur nyata: master data harga → koefisien AHSP → HSP → volume → RAB.
 * Tidak ada satu pun angka yang dikarang di layar ini: HSP dihitung server,
 * volume diisi pengguna, dan pekerjaan tanpa volume DILAPORKAN — bukan
 * dianggap nol lalu hilang dari total.
 *
 * Perbedaan dengan #24: #24 menjumlahkan harga satuan yang SUDAH jadi;
 * layar ini MENYUSUN harga satuan itu dari bahan/upah/alat/angkutan.
 */
import { useMemo, useState } from "react";
import type { LogFn } from "./DemoDatasetWorkspace";
import { api } from "../lib/api";

interface HspLine { kind: string; code: string; name: string; coefficient: number; quantity: number; unit: string; unit_price: number; cost: number; source: string; loss_pct?: number; haul_km?: number; detail?: string }
interface Hsp {
  code: string; name: string; unit: string; lines: HspLine[];
  subtotal_material: number; subtotal_wage: number; subtotal_tool: number;
  transport_cost: number; overhead: number; total: number; tonnage: number;
  source: string; date: string;
}
interface RabRow { code: string; name: string; unit: string; volume: number | null; hsp: number; amount: number | null; status: string }
interface WbsGroup { wbs: string; items: RabRow[]; subtotal: number }
interface Rab {
  rows: RabRow[]; hsp: Record<string, Hsp>; subtotal: number;
  items_without_volume: string[]; complete: boolean;
  wbs_groups?: WbsGroup[]; ppn_pct?: number; ppn?: number; grand_total?: number; tax_note?: string;
  freshness?: { ok: boolean; message: string; stale_count: number; oldest_age_days: number | null };
}

const rp = (v: number) => "Rp " + v.toLocaleString("id-ID", { maximumFractionDigits: 0 });
const num = (v: number, d = 2) => v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });

export default function RabGeneratorWorkspace({ log }: { log: LogFn }) {
  const [hsp, setHsp] = useState<Hsp[] | null>(null);
  const [rab, setRab] = useState<Rab | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [volumes, setVolumes] = useState<Record<string, string>>({});
  const [ppn, setPpn] = useState(11);
  const [open, setOpen] = useState<string | null>(null);

  const load = async () => {
    setBusy(true); setErr(null);
    try {
      const d = await api.priceAhspDemo() as unknown as { hsp: Hsp[]; rab: Rab };
      setHsp(d.hsp);
      setRab(d.rab);
      const init: Record<string, string> = {};
      for (const h of d.hsp) init[h.code] = "";
      setVolumes(init);
      log("ok", `AHSP contoh dihitung: ${d.hsp.length} analisa. RAB awal ${rp(d.rab.grand_total ?? d.rab.subtotal)}.`);
      const build = d.hsp.map((h) => `${h.code}=${h.tonnage > 0 ? num(h.tonnage, 3) + " ton" : "tanpa angkutan"}`).join(", ");
      log("solver", `Massa angkutan: ${build}.`);
      if (d.rab.items_without_volume.length) {
        log("warn", `Belum ada volume: ${d.rab.items_without_volume.join(", ")} — tidak dihitung, bukan dianggap nol.`);
      }
      const f = d.rab.freshness;
      if (f && !f.ok) log("warn", f.message);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `AHSP gagal dimuat: ${(e as Error).message}`);
    } finally { setBusy(false); }
  };

  const recompute = async () => {
    if (!hsp) return;
    setBusy(true); setErr(null);
    try {
      const vols: Record<string, number> = {};
      for (const [k, v] of Object.entries(volumes)) {
        const n = Number(v);
        if (v.trim() !== "" && Number.isFinite(n)) vols[k] = n;
      }
      const d = await api.priceRabDemo(vols, ppn) as unknown as Rab;
      setRab(d);
      log("ok", `RAB dihitung: ${Object.keys(vols).length} pekerjaan bervolume, subtotal ${rp(d.subtotal)}.`);
      if (d.grand_total !== undefined) {
        log("solver", `PPN ${d.ppn_pct}% = ${rp(d.ppn ?? 0)} · total ${rp(d.grand_total)}.`);
      }
      if (d.items_without_volume.length) {
        log("warn", `Masih tanpa volume: ${d.items_without_volume.join(", ")}.`);
      }
      if (d.freshness && !d.freshness.ok) log("warn", d.freshness.message);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `RAB gagal dihitung: ${(e as Error).message}`);
    } finally { setBusy(false); }
  };

  const totals = useMemo(() => {
    if (!hsp) return null;
    const s = { bahan: 0, upah: 0, alat: 0, angkut: 0 };
    for (const h of hsp) {
      s.bahan += h.subtotal_material; s.upah += h.subtotal_wage;
      s.alat += h.subtotal_tool; s.angkut += h.transport_cost;
    }
    return s;
  }, [hsp]);

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Generator RAB</h3>
        <span className="badge info">AHSP → HSP → volume → RAB</span>
        {rab && !rab.complete && <span className="badge warn">belum lengkap</span>}
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        RAB disusun dari <b>koefisien AHSP</b> × <b>harga milik Anda</b> × <b>volume yang Anda isi</b>.
        Harga satuan (HSP) dihitung server; layar tidak mengarang koefisien maupun harga. Pekerjaan
        tanpa volume tetap ditampilkan sebagai <b>belum diisi</b> dan tidak masuk total.
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 10 }}>
        <button className="btn primary" onClick={load} disabled={busy}>
          {busy ? "Menghitung…" : "Muat AHSP contoh & hitung HSP"}
        </button>
        <div className="field" style={{ margin: 0, width: 120 }}>
          <label>PPN <span className="muted">(%)</span></label>
          <input type="number" min={0} max={99} value={ppn} aria-label="PPN persen"
            onChange={(e) => setPpn(Number(e.target.value))} />
        </div>
        <button className="btn" onClick={recompute} disabled={busy || !hsp}>
          Hitung ulang RAB
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 10 }}>{err}</div>}

      {hsp && (
        <>
          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Harga satuan pekerjaan (HSP) — hasil analisa
          </div>
          <table className="tbl small" style={{ marginBottom: 12 }}>
            <thead>
              <tr><th>Kode</th><th>Pekerjaan</th><th>Sat.</th><th>Bahan</th><th>Upah</th><th>Alat</th><th>Angkut</th><th>OH</th><th>HSP</th><th></th></tr>
            </thead>
            <tbody>
              {hsp.map((h) => (
                <tr key={h.code}>
                  <td className="mono">{h.code}</td>
                  <td>{h.name}</td>
                  <td className="mono">{h.unit}</td>
                  <td className="mono">{rp(h.subtotal_material)}</td>
                  <td className="mono">{rp(h.subtotal_wage)}</td>
                  <td className="mono">{rp(h.subtotal_tool)}</td>
                  <td className="mono" title={h.tonnage ? `${num(h.tonnage, 4)} ton diangkut` : "tanpa angkutan"}>
                    {rp(h.transport_cost)}
                  </td>
                  <td className="mono">{rp(h.overhead)}</td>
                  <td className="mono"><b>{rp(h.total)}</b></td>
                  <td>
                    <button className="btn" style={{ padding: "1px 6px", fontSize: 10 }}
                      onClick={() => setOpen(open === h.code ? null : h.code)}>
                      {open === h.code ? "tutup" : "rincian"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {open && hsp.filter((h) => h.code === open).map((h) => (
            <div key={h.code} className="note small" style={{ marginBottom: 12 }}>
              <b>Rincian {h.code}</b> — {h.name}
              <table className="tbl small" style={{ marginTop: 6 }}>
                <thead><tr><th>Jenis</th><th>Kode</th><th>Nama</th><th>Koef.</th><th>Kuantitas</th><th>Harga</th><th>Biaya</th><th>Sumber</th></tr></thead>
                <tbody>
                  {h.lines.map((l, i) => (
                    <tr key={i}>
                      <td>{l.kind}</td><td className="mono">{l.code}</td><td>{l.name}</td>
                      <td className="mono">{num(l.coefficient, 4)}</td>
                      <td className="mono">{num(l.quantity, 4)} {l.unit}</td>
                      <td className="mono">{rp(l.unit_price)}</td>
                      <td className="mono">{rp(l.cost)}</td>
                      <td className="muted small" title={l.detail || ""}>{l.source}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="muted" style={{ marginTop: 4 }}>
                Sumber AHSP: {h.source} · {h.date}
                {h.tonnage > 0 && <> · massa angkut {num(h.tonnage, 4)} ton</>}
              </div>
            </div>
          ))}

          {totals && (
            <div className="small muted" style={{ marginBottom: 12 }}>
              Porsi HSP contoh (per satuan, bukan dikali volume): bahan {rp(totals.bahan)} · upah {rp(totals.upah)} ·
              alat {rp(totals.alat)} · angkut {rp(totals.angkut)}.
            </div>
          )}
        </>
      )}

      {hsp && (
        <>
          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Volume pekerjaan — isi dengan kuantitas Anda
          </div>
          <table className="tbl small" style={{ marginBottom: 12 }}>
            <thead><tr><th>Pekerjaan</th><th>Sat.</th><th>Volume</th><th>HSP</th><th>Jumlah</th><th>Status</th></tr></thead>
            <tbody>
              {(rab?.rows ?? []).map((r) => (
                <tr key={r.code}>
                  <td>{r.name}</td>
                  <td className="mono">{r.unit}</td>
                  <td style={{ width: 110 }}>
                    <input type="number" step="any" min={0} value={volumes[r.code] ?? ""}
                      aria-label={`Volume ${r.code}`} style={{ width: 90 }}
                      onChange={(e) => setVolumes((v) => ({ ...v, [r.code]: e.target.value }))} />
                  </td>
                  <td className="mono">{rp(r.hsp)}</td>
                  <td className="mono">{r.amount === null ? "—" : rp(r.amount)}</td>
                  <td style={{ color: r.amount === null ? "var(--warn)" : "var(--ok)" }}>{r.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {rab && (
        <>
          <div className="kv-grid" style={{ marginBottom: 10 }}>
            <div className="kv"><div className="k">Subtotal</div><div className="v mono">{rp(rab.subtotal)}</div></div>
            <div className="kv"><div className="k">PPN {rab.ppn_pct ?? 0}%</div><div className="v mono">{rp(rab.ppn ?? 0)}</div></div>
            <div className="kv"><div className="k">Total</div><div className="v mono"><b>{rp(rab.grand_total ?? rab.subtotal)}</b></div></div>
            <div className="kv"><div className="k">Kelengkapan</div>
              <div className="v" style={{ color: rab.complete ? "var(--ok)" : "var(--bad)" }}>
                {rab.complete ? "semua bervolume" : `${rab.items_without_volume.length} tanpa volume`}
              </div>
            </div>
          </div>

          {rab.wbs_groups && rab.wbs_groups.length > 0 && (
            <>
              <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
                Rekapitulasi per WBS
              </div>
              <table className="tbl small" style={{ marginBottom: 10 }}>
                <thead><tr><th>WBS</th><th>Pekerjaan</th><th>Subtotal</th><th>Porsi</th></tr></thead>
                <tbody>
                  {rab.wbs_groups.map((g) => (
                    <tr key={g.wbs}>
                      <td className="mono">{g.wbs}</td>
                      <td className="muted small">{g.items.map((i) => i.name).join("; ") || "—"}</td>
                      <td className="mono">{rp(g.subtotal)}</td>
                      <td className="mono">{rab.subtotal > 0 ? `${((g.subtotal / rab.subtotal) * 100).toFixed(1)}%` : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}

          {rab.tax_note && <div className="small muted" style={{ marginBottom: 10 }}>{rab.tax_note}</div>}
          {rab.freshness && (
            <div className="note small" style={{
              marginBottom: 10,
              borderColor: rab.freshness.ok ? "var(--ok)" : "var(--bad)",
              color: rab.freshness.ok ? "var(--ok)" : "var(--bad)",
            }}>
              {rab.freshness.message}
              {rab.freshness.oldest_age_days !== null && <> Harga tertua {rab.freshness.oldest_age_days} hari.</>}
            </div>
          )}
        </>
      )}

      <div className="note small">
        <b>Batas modul:</b> RAB belum bisa disimpan, diekspor ke Excel/PDF, atau ditandatangani.
        Belum ada AHSP resmi bawaan (koefisien contoh ditandai sintetis), analisa upah berdasarkan
        produktivitas lapangan, harga satuan alat per jam-kerja nyata, eskalasi/indeks harga,
        dan penarikan volume otomatis dari model BIM. Semua total di sini adalah aritmetika
        atas data yang Anda suplai — bukan penawaran resmi.
      </div>
    </div>
  );
}
