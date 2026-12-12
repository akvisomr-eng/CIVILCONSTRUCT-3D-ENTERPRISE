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

export default function CostWorkspace({ log }: Props) {
  return (
    <DemoDatasetWorkspace
      title="Estimasi Biaya & BOQ"
      badge="harga contoh sintetis"
      log={log}
      loader={loadAll}
      provenance={
        <>
          Harga di bawah adalah <b>CONTOH SINTETIS — bukan harga pasar</b>, dan diberi label
          itu pada setiap baris. Ganti dengan basis data harga Anda sendiri; harga tanpa
          sumber & tanggal akan ditolak server.
        </>
      }
      limitation={
        <>Belum ada: impor harga dari Excel/CSV, analisis harga satuan (AHSP) dengan koefisien
        tenaga/bahan/alat, eskalasi, dan pajak. Modul menjumlahkan volume × harga milik Anda —
        ia tidak menebak harga.</>
      }
      describe={(d: Bundle) =>
        `Biaya: ${d.book.items ? Object.keys(d.book.items).length : 0} item harga, ` +
        `${d.bq.rows.length} baris BOQ.`
      }
    >
      {(d: Bundle) => <CostBody data={d} />}
    </DemoDatasetWorkspace>
  );
}

function CostBody({ data }: { data: Bundle }) {
  const { book, bq } = data;
  const items = Object.values(book.items ?? {});
  const synthetic = items.filter((i) => isSynthetic(i.source));
  const total = bq.rows.reduce((s, r) => s + r.amount, 0);

  return (
    <>
      <div className="kv-grid" style={{ marginBottom: 14 }}>
        <div className="kv"><div className="k">Item harga</div><div className="v">{items.length}</div></div>
        <div className="kv"><div className="k">Baris BOQ</div><div className="v">{bq.rows.length}</div></div>
        <div className="kv"><div className="k">Total BOQ</div><div className="v mono" style={{ fontSize: 12 }}>{money(total)}</div></div>
        <div className="kv"><div className="k">Harga sintetis</div>
          <div className="v" style={{ color: synthetic.length ? "var(--warn)" : "var(--ok)" }}>
            {synthetic.length}/{items.length}
          </div></div>
      </div>

      {synthetic.length > 0 && (
        <div className="note small" style={{ marginBottom: 12, borderColor: "var(--warn)", color: "var(--warn)" }}>
          <b>{synthetic.length} dari {items.length} harga</b> bertanda "CONTOH SINTETIS — bukan harga pasar".
          Angka total di layar ini <b>bukan</b> anggaran proyek nyata.
        </div>
      )}

      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Bill of Quantities
      </div>
      <table className="table" style={{ marginBottom: 16 }}>
        <thead>
          <tr>
            <th>Kode</th><th>Uraian</th><th>Sat.</th><th>Volume</th>
            <th>Harga satuan</th><th>Jumlah</th><th>Sumber</th><th>Berlaku</th>
          </tr>
        </thead>
        <tbody>
          {bq.rows.map((r) => (
            <tr key={r.code}>
              <td className="mono">{r.code}</td>
              <td>{r.description}</td>
              <td className="mono">{r.unit}</td>
              <td className="mono">{fmt(r.quantity, 2)}</td>
              <td className="mono">{money(r.unit_price)}</td>
              <td className="mono">{money(r.amount)}</td>
              <td className="small" style={{ color: isSynthetic(r.source) ? "var(--warn)" : "var(--txt)" }}>
                {r.source}
              </td>
              <td className="mono small">{r.effective_date}</td>
            </tr>
          ))}
          <tr>
            <td colSpan={5}><b>Total</b></td>
            <td className="mono"><b>{money(total)}</b></td>
            <td colSpan={2} />
          </tr>
        </tbody>
      </table>

      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Basis data harga
      </div>
      <table className="table">
        <thead>
          <tr><th>Kode</th><th>Uraian</th><th>Sat.</th><th>Harga</th><th>Sumber</th><th>Berlaku</th></tr>
        </thead>
        <tbody>
          {items.map((it) => (
            <tr key={it.code}>
              <td className="mono">{it.code}</td>
              <td>{it.description}</td>
              <td className="mono">{it.unit}</td>
              <td className="mono">{money(it.unit_price)}</td>
              <td className="small" style={{ color: isSynthetic(it.source) ? "var(--warn)" : "var(--txt)" }}>
                {it.source}
              </td>
              <td className="mono small">{it.effective_date}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {book.notes?.length ? (
        <ul className="small muted" style={{ margin: "10px 0 0 16px" }}>
          {book.notes.map((n) => <li key={n}>{n}</li>)}
        </ul>
      ) : null}
    </>
  );
}
