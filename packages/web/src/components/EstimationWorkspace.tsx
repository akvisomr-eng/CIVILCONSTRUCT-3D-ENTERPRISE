/**
 * Quantity Surveying & BOQ (#23) dan Estimasi Biaya (#24).
 *
 * Aturan produk ditegakkan di server dan diperlihatkan di sini: setiap harga
 * WAJIB punya sumber dan tanggal berlaku, dan harga contoh ditandai
 * "CONTOH SINTETIS — bukan harga pasar". Layar tidak menghitung biaya sendiri;
 * seluruh angka adalah hasil POST/GET ke mesin biaya.
 */
import DemoDatasetWorkspace, { type LogFn } from "./DemoDatasetWorkspace";
import { api, type Bq, type PriceBook } from "../lib/api";

interface Props { log: LogFn }

interface Bundle { book: PriceBook; bq: Bq }

const loadAll = async (): Promise<Bundle> => {
  const [book, bq] = await Promise.all([api.priceBook(), api.bqDemo()]);
  return { book, bq };
};

const fmt = (v: number, d = 2) =>
  v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });

const money = (v: number) =>
  "Rp " + v.toLocaleString("id-ID", { maximumFractionDigits: 0 });

const isSynthetic = (source: string) => /sintetis/i.test(source);

export default function EstimationWorkspace({ log }: Props) {
  return (
    <DemoDatasetWorkspace
      title="Estimasi Biaya Konstruksi"
      badge="harga milik Anda"
      log={log}
      loader={loadAll}
      provenance={
        <>
          Aritmetika berjalan di atas harga <b>MILIK ANDA</b>. Setiap item menampilkan
          sumber dan tanggal berlaku; harga contoh ditandai <b>CONTOH SINTETIS</b>.
        </>
      }
      limitation={
        <>Belum ada: AHSP dengan koefisien tenaga/bahan/alat, eskalasi, pajak, dan impor
        harga dari Excel/CSV. Server MENOLAK harga tanpa sumber & tanggal, dan baris tanpa
        harga menggagalkan perhitungan — bukan dianggap nol.</>
      }
      describe={(d: Bundle) =>
        `Estimasi: ${d.book.items ? Object.keys(d.book.items).length : 0} item harga, ` +
        `total BOQ ${money(d.bq.total ?? 0)}.`
      }
    >
      {(d: Bundle) => <EstimationBody data={d} />}
    </DemoDatasetWorkspace>
  );
}

function EstimationBody({ data }: { data: Bundle }) {
  const { book, bq } = data;
  const items = Object.values(book.items ?? {});
  const synthetic = items.filter((it) => isSynthetic(String(it.source ?? ""))).length;

  return (
    <>
      <div className="kv-grid" style={{ marginBottom: 12 }}>
        <div className="kv"><div className="k">Item harga</div><div className="v mono">{items.length}</div></div>
        <div className="kv"><div className="k">Bertanda sintetis</div>
          <div className="v mono" style={{ color: synthetic > 0 ? "var(--warn)" : "var(--ok)" }}>{synthetic}</div></div>
        <div className="kv"><div className="k">Total BOQ</div><div className="v mono">{money(bq.total ?? 0)}</div></div>
      </div>

      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Basis harga — sumber &amp; tanggal wajib
      </div>
      <table className="table" style={{ marginBottom: 12 }}>
        <thead><tr><th>Kode</th><th>Uraian</th><th>Satuan</th><th>Harga satuan</th><th>Sumber</th><th>Berlaku</th></tr></thead>
        <tbody>
          {items.map((it) => (
            <tr key={it.code}>
              <td className="mono small">{it.code}</td>
              <td>{it.description}</td>
              <td className="mono small">{it.unit}</td>
              <td className="mono">{money(Number(it.unit_price ?? 0))}</td>
              <td className="small">
                {isSynthetic(String(it.source ?? ""))
                  ? <span style={{ color: "var(--warn)" }}>{it.source}</span>
                  : it.source}
              </td>
              <td className="small muted mono">{it.effective_date ?? "—"}</td>
            </tr>
          ))}
          {items.length === 0 && <tr><td colSpan={6} className="muted">tidak ada item harga terbaca</td></tr>}
        </tbody>
      </table>

      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Rincian biaya per baris
      </div>
      <table className="table">
        <thead><tr><th>Kode</th><th>Uraian</th><th>Kuantitas</th><th>Harga</th><th>Jumlah</th></tr></thead>
        <tbody>
          {bq.rows.map((r, i) => (
            <tr key={`${r.code ?? i}`}>
              <td className="mono small">{r.code ?? "—"}</td>
              <td className="small">{r.description ?? "—"}</td>
              <td className="mono">{fmt(Number(r.quantity ?? 0), 2)} {r.unit ?? ""}</td>
              <td className="mono">{money(Number(r.unit_price ?? 0))}</td>
              <td className="mono">{money(Number(r.amount ?? 0))}</td>
            </tr>
          ))}
          <tr>
            <td colSpan={4}><b>Total</b></td>
            <td className="mono"><b>{money(bq.total ?? 0)}</b></td>
          </tr>
        </tbody>
      </table>
    </>
  );
}
