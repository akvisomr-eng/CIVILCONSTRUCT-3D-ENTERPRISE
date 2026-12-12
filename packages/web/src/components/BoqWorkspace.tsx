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

export default function BoqWorkspace({ log }: Props) {
  return (
    <DemoDatasetWorkspace
      title="Quantity Surveying & BOQ"
      badge="kuantitas dari geometri"
      log={log}
      loader={loadAll}
      provenance={
        <>
          Volume dan berat dihitung dari <b>geometri nyata</b> elemen, bukan ditebak. Harga
          yang tampil adalah <b>CONTOH SINTETIS</b> dan hanya pelengkap — fokus layar ini
          adalah KUANTITAS, bukan harga.
        </>
      }
      limitation={
        <>Belum ada: pengukuran sesuai metode pengukuran standar (SMM/CESMM), waste factor,
        dan rekonsiliasi kuantitas terhadap shop drawing. Angka BOQ berasal dari model, bukan
        hasil pengukuran lapangan.</>
      }
      describe={(d: Bundle) =>
        `BOQ: ${d.bq.rows.length} baris, total ${d.bq.rows.length} item terukur.`
      }
    >
      {(d: Bundle) => <BoqBody data={d} />}
    </DemoDatasetWorkspace>
  );
}

function BoqBody({ data }: { data: Bundle }) {
  const { bq } = data;
  const totals = bq.rows.reduce(
    (acc, r) => {
      acc.qty += Number(r.quantity ?? 0);
      return acc;
    },
    { qty: 0 },
  );

  return (
    <>
      <div className="kv-grid" style={{ marginBottom: 12 }}>
        <div className="kv"><div className="k">Jumlah baris</div><div className="v mono">{bq.rows.length}</div></div>
        <div className="kv"><div className="k">Total kuantitas</div><div className="v mono">{fmt(totals.qty, 2)}</div></div>
      </div>
      <table className="table">
        <thead><tr><th>Kode</th><th>Uraian</th><th>Satuan</th><th>Kuantitas</th></tr></thead>
        <tbody>
          {bq.rows.map((r, i) => (
            <tr key={`${r.code ?? i}`}>
              <td className="mono small">{r.code ?? "—"}</td>
              <td>{r.description ?? "—"}</td>
              <td className="mono small">{r.unit ?? "—"}</td>
              <td className="mono">{fmt(Number(r.quantity ?? 0), 2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
