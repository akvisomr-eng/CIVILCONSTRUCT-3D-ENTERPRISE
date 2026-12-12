/**
 * BIM — impor berkas IFC (#7 celah impor).
 *
 * Pengguna memilih berkas .ifc dari disk, isinya dikirim sebagai teks STEP ke
 * `/api/bim/import/ifc`, dan SEMUA angka di layar berasal dari respons server
 * (parser `cengine.ifc`) — tidak ada yang dihitung di peramban.
 *
 * Satuan ditampilkan terang-terangan: berkas IFC nyata umumnya milimeter
 * sementara elevasi lantai sering ditulis meter. Tanpa satuan yang dinyatakan,
 * dinding 6 m yang terbaca 6 km tampak wajar saja.
 */
import { useRef, useState } from "react";
import { api, type IfcImportResult, type IfcSummary } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

const UNIT_LABEL: Record<string, string> = {
  mm: "milimeter",
  cm: "sentimeter",
  m: "meter",
  km: "kilometer",
};

const fmt = (v: number, d = 2) =>
  v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });

export default function BimImportWorkspace({ log }: Props) {
  const [summary, setSummary] = useState<IfcSummary | null>(null);
  const [result, setResult] = useState<IfcImportResult | null>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const takeDemo = async () => {
    setBusy(true); setError(null);
    try {
      const res = await api.ifcDemoSummary();
      setSummary(res);
      setResult(null);
      setFileName("rumah-contoh.ifc (bawaan)");
      log("ok", `IFC contoh dibaca: ${res.walls} dinding, ${res.slabs} pelat, satuan ${res.length_unit}.`);
      log("solver", `Skala panjang ${res.length_scale} m per satuan; ${res.entity_count} entitas STEP.`);
    } catch (e) {
      setError((e as Error).message);
      log("err", `Ringkasan IFC contoh gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const onFile = async (file: File) => {
    setBusy(true); setError(null); setResult(null); setSummary(null);
    try {
      const text = await file.text();
      const res = await api.ifcImport(text, ["summary", "takeoff"]);
      setResult(res);
      setSummary(res.import ?? null);
      setFileName(file.name);
      const s = res.import;
      log("ok", `IFC ${file.name} diimpor: ${s?.walls ?? 0} dinding, ${s?.slabs ?? 0} pelat, ${s?.storeys.length ?? 0} lantai.`);
      const skipped = Object.entries(s?.skipped ?? {});
      if (skipped.length) {
        log("warn", `Elemen dilewati: ${skipped.map(([k, v]) => `${k}×${v}`).join(", ")}.`);
      }
    } catch (e) {
      setError((e as Error).message);
      log("err", `Impor IFC gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const levels = result?.takeoff?.by_level ?? {};
  const totals = Object.values(levels).reduce(
    (acc, l) => ({
      wall: acc.wall + l.wall_volume_m3,
      slab: acc.slab + l.slab_volume_m3,
      doors: acc.doors + l.doors,
      windows: acc.windows + l.windows,
    }),
    { wall: 0, slab: 0, doors: 0, windows: 0 },
  );

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Impor IFC — Arsitektur BIM</h3>
        <span className="badge info">parser STEP nyata</span>
        <span className="badge warn">ekspor .ifc belum</span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Berkas <b>.ifc</b> dibaca oleh parser STEP di server: profil swept solid, satuan
        panjang dari <span className="mono">IfcUnitAssignment</span>, elevasi lantai, dan bukaan
        dari <span className="mono">IfcOpeningElement</span>. Semua angka di bawah berasal dari
        respons server. <b>Ekspor balik ke .ifc belum tersedia</b> — itu celah yang dinyatakan terbuka.
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 14 }}>
        <input
          ref={inputRef}
          type="file"
          accept=".ifc,text/plain"
          style={{ display: "none" }}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) void onFile(f);
            e.target.value = "";
          }}
        />
        <button className="btn primary" onClick={() => inputRef.current?.click()} disabled={busy}>
          {busy ? "Membaca…" : "Pilih berkas .ifc"}
        </button>
        <button className="btn" onClick={takeDemo} disabled={busy}>
          Muat contoh bawaan
        </button>
        <div className="grow" />
        {fileName && <span className="small muted mono">{fileName}</span>}
      </div>

      {error && (
        <div className="note small" style={{ marginBottom: 12, borderColor: "var(--bad)", color: "var(--bad)" }}>
          {error}
        </div>
      )}

      {summary && (
        <>
          <div className="kv-grid" style={{ marginBottom: 14 }}>
            <div className="kv"><div className="k">Skema</div><div className="v">{summary.schema}</div></div>
            <div className="kv"><div className="k">Satuan berkas</div>
              <div className="v">{UNIT_LABEL[summary.length_unit] ?? summary.length_unit} ({summary.length_unit})</div></div>
            <div className="kv"><div className="k">Skala</div><div className="v mono">{summary.length_scale}</div></div>
            <div className="kv"><div className="k">Entitas STEP</div><div className="v">{summary.entity_count}</div></div>
            <div className="kv"><div className="k">Lantai</div><div className="v">{summary.storeys.length}</div></div>
            <div className="kv"><div className="k">Dinding</div><div className="v">{summary.walls}</div></div>
            <div className="kv"><div className="k">Pelat</div><div className="v">{summary.slabs}</div></div>
            <div className="kv"><div className="k">Bukaan</div><div className="v">{summary.openings}</div></div>
          </div>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Lantai &amp; elevasi
          </div>
          <table className="table" style={{ marginBottom: 14 }}>
            <thead>
              <tr><th>Lantai</th><th>Elevasi (m)</th></tr>
            </thead>
            <tbody>
              {summary.storeys.map((s) => (
                <tr key={s.name}>
                  <td>{s.name}</td>
                  <td className="mono">{fmt(s.elevation_m, 3)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          {Object.keys(summary.skipped).length > 0 && (
            <div className="note small" style={{ marginBottom: 14 }}>
              <b>Elemen dilewati</b> (dihitung, bukan disembunyikan):{" "}
              {Object.entries(summary.skipped).map(([k, v]) => `${k} × ${v}`).join(", ")}.
              Elemen ini tidak dapat dibaca sebagai swept solid — volumenya TIDAK termasuk pada rekap di bawah.
            </div>
          )}
        </>
      )}

      {Object.keys(levels).length > 0 && (
        <>
          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Rekap kuantitas dari geometri impor
          </div>
          <table className="table" style={{ marginBottom: 10 }}>
            <thead>
              <tr>
                <th>Lantai</th><th>Volume dinding (m³)</th><th>Luas bersih dinding (m²)</th>
                <th>Volume pelat (m³)</th><th>Luas pelat (m²)</th><th>Pintu</th><th>Jendela</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(levels).map(([name, l]) => (
                <tr key={name}>
                  <td>{name}</td>
                  <td className="mono">{fmt(l.wall_volume_m3, 3)}</td>
                  <td className="mono">{fmt(l.wall_net_area_m2, 2)}</td>
                  <td className="mono">{fmt(l.slab_volume_m3, 3)}</td>
                  <td className="mono">{fmt(l.slab_area_m2, 2)}</td>
                  <td className="mono">{l.doors}</td>
                  <td className="mono">{l.windows}</td>
                </tr>
              ))}
              <tr>
                <td><b>Total</b></td>
                <td className="mono"><b>{fmt(totals.wall, 3)}</b></td>
                <td />
                <td className="mono"><b>{fmt(totals.slab, 3)}</b></td>
                <td />
                <td className="mono"><b>{totals.doors}</b></td>
                <td className="mono"><b>{totals.windows}</b></td>
              </tr>
            </tbody>
          </table>
          <div className="small muted" style={{ marginBottom: 10 }}>
            Angka dihitung server dari geometri swept solid — bukan dari atribut kuantitas yang
            mungkin ditulis penulis berkas. {summary?.unit_note}
          </div>
        </>
      )}

      {result?.note && (
        <div className="note small">Metode: {result.note}</div>
      )}
    </div>
  );
}
