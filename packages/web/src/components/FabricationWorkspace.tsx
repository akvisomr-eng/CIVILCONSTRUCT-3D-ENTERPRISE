/**
 * Simulasi Fabrikasi & Perakitan (#18).
 *
 * Dua bagian: (1) Bar Bending Schedule dari server — panjang potong sudah
 * memperhitungkan kait dan bengkokan; (2) pemetaan potong ke batang standar
 * (first-fit decreasing) yang benar-benar dihitung server saat Anda menekan
 * tombol, memakai panjang potong dari BBS itu sendiri.
 */
import { useEffect, useState } from "react";
import DemoDatasetWorkspace, { type LogFn } from "./DemoDatasetWorkspace";
import { api, type Bbs, type CutResult } from "../lib/api";

interface Props { log: LogFn }

const fmt = (v: number, d = 2) =>
  v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });

export default function FabricationWorkspace({ log }: Props) {
  return (
    <DemoDatasetWorkspace
      title="Simulasi Fabrikasi & Perakitan"
      badge="BBS contoh sintetis"
      log={log}
      loader={api.bbsDemo}
      provenance={
        <>
          Daftar batang di bawah adalah <b>contoh sintetis</b>. Mesin BBS-nya nyata: panjang
          potong, massa per meter, dan total massa dihitung server dari diameter, kait, dan
          bengkokan.
        </>
      }
      limitation={
        <>Belum ada: gambar bending per bentuk (hanya data), penomoran batang per zona,
        integrasi langsung ke jadwal pemotongan, dan optimasi potong multi-panjang stok.
        Berat jenis baja memakai nilai standar 7850 kg/m³.</>
      }
      describe={(d: Bbs) =>
        `Fabrikasi: ${d.bars.length} tipe batang, total ${fmt(d.bars.reduce((s, b) => s + b.total_mass_kg, 0))} kg.`
      }
    >
      {(bbs: Bbs) => <FabricationBody bbs={bbs} log={log} />}
    </DemoDatasetWorkspace>
  );
}

function FabricationBody({ bbs, log }: { bbs: Bbs; log: LogFn }) {
  const [stockLength, setStockLength] = useState(12000);
  const [cut, setCut] = useState<CutResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // Panjang potong sebenarnya, dikalikan jumlah batang per tipe.
  const demands: number[] = [];
  for (const bar of bbs.bars) {
    for (let i = 0; i < bar.count; i += 1) demands.push(bar.unit_cut_length);
  }

  const totalMass = bbs.bars.reduce((s, b) => s + b.total_mass_kg, 0);

  const compute = async () => {
    setBusy(true); setErr(null);
    try {
      const res = await api.cutStock(demands, stockLength);
      setCut(res);
      const waste = res.waste_percent ?? 0;
      log("ok", `Potong: ${demands.length} potongan ke stok ${stockLength} mm, sisa ${fmt(waste, 2)}%.`);
      log("solver", `First-fit decreasing atas ${demands.length} permintaan; panjang dari BBS, bukan diketik manual.`);
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Pemetaan potong gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="kv-grid" style={{ marginBottom: 14 }}>
        <div className="kv"><div className="k">Tipe batang</div><div className="v">{bbs.bars.length}</div></div>
        <div className="kv"><div className="k">Jumlah potong</div><div className="v">{demands.length}</div></div>
        <div className="kv"><div className="k">Total massa</div><div className="v mono">{fmt(totalMass)} kg</div></div>
        <div className="kv"><div className="k">Diameter</div>
          <div className="v">{Array.from(new Set(bbs.bars.map((b) => b.diameter))).sort((a, b) => a - b).join(", ")} mm</div></div>
      </div>

      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Bar bending schedule
      </div>
      <table className="table" style={{ marginBottom: 16 }}>
        <thead>
          <tr>
            <th>Mark</th><th>Elemen</th><th>Ø</th><th>Lurus</th><th>Jml</th>
            <th>Kait</th><th>Bentuk</th><th>Potong (mm)</th><th>Total (m)</th><th>Massa (kg)</th>
          </tr>
        </thead>
        <tbody>
          {bbs.bars.map((b) => (
            <tr key={b.mark}>
              <td className="mono">{b.mark}</td>
              <td>{b.element}</td>
              <td className="mono">{b.diameter}</td>
              <td className="mono">{b.straight_length}</td>
              <td className="mono">{b.count}</td>
              <td className="mono small">
                {b.hooks_start}+{b.hooks_end}
                {b.hook_angle !== "0" ? ` @${b.hook_angle}°` : ""}
              </td>
              <td className="small">{b.shape}</td>
              <td className="mono">{fmt(b.unit_cut_length, 0)}</td>
              <td className="mono">{fmt(b.total_length_m, 3)}</td>
              <td className="mono">{fmt(b.total_mass_kg, 2)}</td>
            </tr>
          ))}
          <tr>
            <td colSpan={9}><b>Total massa</b></td>
            <td className="mono"><b>{fmt(totalMass, 2)}</b></td>
          </tr>
        </tbody>
      </table>

      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Pemetaan potong ke batang standar
      </div>
      <div style={{ padding: 12, border: "1px solid var(--line)", borderTop: "none" }}>
        <div className="row wrap" style={{ gap: 10, marginBottom: 10 }}>
          <div className="field" style={{ margin: 0, width: 150 }}>
            <label>Panjang stok (mm)</label>
            <select value={stockLength} onChange={(e) => { setStockLength(Number(e.target.value)); setCut(null); }}>
              {[6000, 9000, 12000].map((v) => <option key={v} value={v}>{v}</option>)}
            </select>
          </div>
          <div className="grow" />
          <button className="btn primary" onClick={compute} disabled={busy}>
            {busy ? "Menghitung…" : "Hitung pemetaan potong"}
          </button>
        </div>

        <div className="small muted" style={{ marginBottom: 10 }}>
          Permintaan diambil langsung dari kolom <span className="mono">Potong (mm)</span> di atas,
          dikalikan jumlah batang — {demands.length} potongan, total{" "}
          {fmt(demands.reduce((a, b) => a + b, 0) / 1000, 2)} m.
        </div>

        {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)" }}>{err}</div>}

        {cut && (
          <>
            <div className="kv-grid" style={{ marginBottom: 10 }}>
              <div className="kv"><div className="k">Batang terpakai</div><div className="v">{cut.bins?.length ?? 0}</div></div>
              <div className="kv"><div className="k">Sisa</div><div className="v mono">{fmt(cut.total_waste ?? 0, 0)} mm</div></div>
              <div className="kv"><div className="k">Persen sisa</div>
                <div className="v" style={{ color: (cut.waste_percent ?? 0) > 10 ? "var(--warn)" : "var(--ok)" }}>
                  {fmt(cut.waste_percent ?? 0, 2)}%
                </div></div>
            </div>

            {cut.bins?.map((b, i) => (
              <div key={i} style={{ marginBottom: 6 }}>
                <div className="small mono">
                  Stok #{i + 1} — {fmt(b.used, 0)} / {cut.stock_length ?? stockLength} mm, sisa {fmt(b.waste, 0)} mm
                </div>
                <div style={{ display: "flex", gap: 1, height: 14, border: "1px solid var(--line)" }}>
                  {b.pieces.map((p, k) => (
                    <div key={k} title={`${p} mm`}
                      style={{
                        width: `${(p / (cut.stock_length ?? stockLength)) * 100}%`,
                        background: "var(--accent)", opacity: 0.6,
                        borderRight: "1px solid var(--bg-0)",
                      }} />
                  ))}
                </div>
              </div>
            ))}
            <div className="small muted" style={{ marginTop: 8 }}>
              Metode: first-fit decreasing. Sisa bukan berarti kerugian — sisa panjang dapat
              dipakai untuk batang lain; optimasi multi-panjang belum ada.
            </div>
          </>
        )}
      </div>
    </>
  );
}
