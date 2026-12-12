/**
 * Master Data Harga & AHSP (#29).
 *
 * Layar ini adalah TEMPAT PENGISIAN harga, bukan sumber harga. Setiap baris
 * wajib punya sumber (kontrak/AHSP/vendor) dan tanggal — server menolak yang
 * tidak. Harga contoh ditandai SINTETIS dan bisa dihapus seluruhnya.
 *
 * Alasan layar ini terpisah dari #24: RAB yang baik butuh ribuan harga bahan,
 * upah, alat, dan angkutan yang bisa disunting, diperiksa kesegarannya, dan
 * diaudit asalnya. Form satu-baris di #24 tidak cukup untuk itu.
 */
import { useMemo, useState } from "react";
import type { LogFn } from "./DemoDatasetWorkspace";
import { api } from "../lib/api";

interface Material { code: string; name: string; unit: string; unit_price: number; source: string; date: string; density_kg_m3?: number | null; loss_pct?: number }
interface Wage { code: string; name: string; daily_rate: number; source: string; date: string }
interface Tool { code: string; name: string; hourly_rate: number; source: string; date: string }
interface Transport { code: string; name: string; rate_ton_km: number; load_unload_per_ton: number; source: string; date: string }
interface Freshness {
  ok: boolean; stale_count: number; total_entries: number;
  message: string; oldest_age_days: number | null;
  stale: { kind: string; code: string; name: string; age_days: number }[];
}
interface MasterData {
  materials: Material[]; wages: Wage[]; tools: Tool[]; transports: Transport[];
  counts: Record<string, number>; missing_sources: string[]; rule: string;
  freshness?: Freshness;
}

type Tab = "materials" | "wages" | "tools" | "transports";

interface VersionRow {
  version: number; created_at: string; created_by: string; note: string;
  change_count?: number; changes?: { kind: string; entity: string; code: string; field: string; before?: unknown; after?: unknown }[];
  counts?: Record<string, number>;
}

const rp = (v: number) => "Rp " + v.toLocaleString("id-ID", { maximumFractionDigits: 0 });
const isSynthetic = (s: string) => /sintetis/i.test(s || "");

export default function PriceMasterWorkspace({ log }: { log: LogFn }) {
  const [data, setData] = useState<MasterData | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("materials");
  const [asOf, setAsOf] = useState("2026-12-12");
  const [maxAge, setMaxAge] = useState(90);
  const [raw, setRaw] = useState<string>("");
  // Identitas organisasi untuk riwayat versi. Ini BUKAN login — lihat catatan
  // di layar: header identitas mengidentifikasi tenant, bukan mengautentikasi.
  const [userId, setUserId] = useState("u-001");
  const [orgId, setOrgId] = useState("org-contoh");
  const [role, setRole] = useState("admin");
  const [versions, setVersions] = useState<VersionRow[] | null>(null);
  const [verErr, setVerErr] = useState<string | null>(null);
  const [verNote, setVerNote] = useState("");

  const loadDemo = async () => {
    setBusy(true); setErr(null);
    try {
      const d = (await api.priceMasterDemo()) as unknown as MasterData;
      setData(d); setRaw(JSON.stringify(d, null, 2));
      log("ok", `Master data contoh dimuat: ${d.counts.materials} bahan, ${d.counts.wages} upah, ${d.counts.tools} alat, ${d.counts.transports} angkutan.`);
      log("warn", "Semua harga contoh bertanda SINTETIS — bukan harga pasar. Ganti dengan harga Anda sendiri sebelum dipakai.");
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Master data gagal dimuat: ${(e as Error).message}`);
    } finally { setBusy(false); }
  };

  const validate = async () => {
    setBusy(true); setErr(null);
    try {
      let parsed: Record<string, unknown>;
      try { parsed = JSON.parse(raw); } catch {
        throw new Error("JSON tidak sah — perbaiki tanda kurung/koma sebelum validasi");
      }
      const d = (await api.priceMasterValidate({
        ...(parsed as object), as_of: asOf, max_age_days: maxAge,
      })) as unknown as MasterData;
      setData(d);
      const f = d.freshness;
      if (f) {
        log(f.ok ? "ok" : "warn", f.message);
        if (!f.ok) {
          const worst = f.stale.slice(0, 3).map((s) => `${s.kind}:${s.code} (${s.age_days} hr)`).join(", ");
          log("warn", `Harga tertua: ${worst}${f.stale.length > 3 ? ", …" : ""}`);
        }
      }
      if (d.missing_sources.length) {
        log("err", `${d.missing_sources.length} entri tanpa sumber — ini tidak boleh lolos ke RAB.`);
      }
    } catch (e) {
      setErr((e as Error).message);
      log("err", `Validasi master data gagal: ${(e as Error).message}`);
    } finally { setBusy(false); }
  };

  const identity = { "X-User-Id": userId, "X-Organization-Id": orgId, "X-Role": role };

  const loadVersions = async () => {
    setVerErr(null);
    try {
      const d = await api.priceVersions(identity) as unknown as { versions: VersionRow[]; count: number };
      setVersions(d.versions ?? []);
      log("ok", `Riwayat harga ${orgId}: ${d.count} versi tersimpan.`);
      if (!d.count) log("info", "Belum ada versi tersimpan — simpan versi pertama untuk memulai riwayat.");
    } catch (e) {
      setVersions(null);
      setVerErr((e as Error).message);
      log("warn", `Riwayat harga tidak dapat dibaca: ${(e as Error).message}`);
    }
  };

  const saveVersion = async () => {
    setVerErr(null);
    try {
      let parsed: unknown;
      try { parsed = JSON.parse(raw); } catch {
        throw new Error("JSON tidak sah — validasi dulu sebelum menyimpan");
      }
      const d = await api.priceVersionSave(identity, parsed, verNote) as unknown as VersionRow;
      log("ok", `Versi ${d.version} tersimpan: ${d.change_count ?? (d.changes?.length ?? 0)} perubahan oleh ${d.created_by}.`);
      setVerNote("");
      await loadVersions();
    } catch (e) {
      setVerErr((e as Error).message);
      log("err", `Simpan versi gagal: ${(e as Error).message}`);
    }
  };

  const syntheticCount = useMemo(() => {
    if (!data) return 0;
    const all = [...data.materials, ...data.wages, ...data.tools, ...data.transports];
    return all.filter((x) => isSynthetic(x.source)).length;
  }, [data]);

  const totalEntries = data ? data.materials.length + data.wages.length + data.tools.length + data.transports.length : 0;

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Master Data Harga &amp; AHSP</h3>
        <span className="badge info">harga milik Anda</span>
        {syntheticCount > 0 && <span className="badge warn">contoh sintetis: {syntheticCount}</span>}
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        Tempat menampung <b>bahan, upah, alat, dan angkutan</b> yang dipakai generator RAB (#30).
        Setiap harga <b>wajib</b> menyebut sumber (kontrak/AHSP daerah/penawaran vendor) dan
        tanggal berlaku — server menolak yang tidak. Modul tidak punya harga bawaan dan tidak
        pernah mengarang harga pasar.
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 10 }}>
        <div className="field" style={{ margin: 0, width: 150 }}>
          <label>Tanggal acuan</label>
          <input type="date" value={asOf} aria-label="Tanggal acuan harga"
            onChange={(e) => setAsOf(e.target.value)} />
        </div>
        <div className="field" style={{ margin: 0, width: 150 }}>
          <label>Umur maks <span className="muted">(hari)</span></label>
          <input type="number" min={1} value={maxAge} aria-label="Umur maksimum harga"
            onChange={(e) => setMaxAge(Number(e.target.value))} />
        </div>
        <button className="btn" onClick={loadDemo} disabled={busy}>Muat contoh</button>
        <button className="btn primary" onClick={validate} disabled={busy || !raw.trim()}>
          {busy ? "Memeriksa…" : "Validasi & cek kesegaran"}
        </button>
      </div>

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 10 }}>{err}</div>}

      <div className="field" style={{ marginBottom: 12 }}>
        <label>Data harga (JSON) — sunting lalu validasi</label>
        <textarea value={raw} aria-label="Data harga JSON" rows={8} spellCheck={false}
          className="mono" style={{ width: "100%", fontSize: 11 }}
          placeholder={'{"materials":[{"code":"SMN","name":"Semen","unit":"kg","unit_price":1450,"source":"kontrak 2026","date":"2026-01-15"}],"wages":[],"tools":[],"transports":[]}'}
          onChange={(e) => setRaw(e.target.value)} />
      </div>

      {data && data.freshness && (
        <div className="note small" style={{
          marginBottom: 12,
          borderColor: data.freshness.ok ? "var(--ok)" : "var(--bad)",
          color: data.freshness.ok ? "var(--ok)" : "var(--bad)",
        }}>
          <b>Kesegaran harga:</b> {data.freshness.message}
          {data.freshness.oldest_age_days !== null && (
            <> Harga tertua {data.freshness.oldest_age_days} hari (batas {maxAge} hari).</>
          )}
        </div>
      )}

      {data && (
        <>
          <div className="kv-grid" style={{ marginBottom: 10 }}>
            <div className="kv"><div className="k">Total entri</div><div className="v mono">{totalEntries}</div></div>
            <div className="kv"><div className="k">Bahan</div><div className="v mono">{data.materials.length}</div></div>
            <div className="kv"><div className="k">Upah</div><div className="v mono">{data.wages.length}</div></div>
            <div className="kv"><div className="k">Alat</div><div className="v mono">{data.tools.length}</div></div>
            <div className="kv"><div className="k">Angkutan</div><div className="v mono">{data.transports.length}</div></div>
            <div className="kv"><div className="k">Tanpa sumber</div>
              <div className="v mono" style={{ color: data.missing_sources.length ? "var(--bad)" : "var(--ok)" }}>
                {data.missing_sources.length}
              </div>
            </div>
          </div>

          <div className="row wrap" style={{ gap: 6, marginBottom: 8 }}>
            {([["materials", "Bahan"], ["wages", "Upah"], ["tools", "Alat"], ["transports", "Angkutan"]] as [Tab, string][])
              .map(([k, label]) => (
                <button key={k} className={`btn ${tab === k ? "primary" : ""}`} onClick={() => setTab(k)}>
                  {label} ({data[k].length})
                </button>
              ))}
          </div>

          <div style={{ border: "1px solid var(--line)" }}>
            {tab === "materials" && (
              <table className="tbl small">
                <thead><tr><th>Kode</th><th>Nama</th><th>Satuan</th><th>Harga</th><th>Massa jenis</th><th>Susut</th><th>Sumber</th><th>Tanggal</th></tr></thead>
                <tbody>
                  {data.materials.map((m) => (
                    <tr key={m.code}>
                      <td className="mono">{m.code}</td><td>{m.name}</td><td className="mono">{m.unit}</td>
                      <td className="mono">{rp(m.unit_price)}</td>
                      <td className="mono muted">{m.density_kg_m3 ? `${m.density_kg_m3} kg/m³` : "—"}</td>
                      <td className="mono muted">{m.loss_pct ? `${m.loss_pct}%` : "—"}</td>
                      <td className={isSynthetic(m.source) ? "muted" : ""}>{m.source}</td>
                      <td className="mono">{m.date}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {tab === "wages" && (
              <table className="tbl small">
                <thead><tr><th>Kode</th><th>Nama</th><th>Upah/hari</th><th>Sumber</th><th>Tanggal</th></tr></thead>
                <tbody>
                  {data.wages.map((w) => (
                    <tr key={w.code}>
                      <td className="mono">{w.code}</td><td>{w.name}</td>
                      <td className="mono">{rp(w.daily_rate)}</td>
                      <td className={isSynthetic(w.source) ? "muted" : ""}>{w.source}</td>
                      <td className="mono">{w.date}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {tab === "tools" && (
              <table className="tbl small">
                <thead><tr><th>Kode</th><th>Nama</th><th>Sewa/jam</th><th>Sumber</th><th>Tanggal</th></tr></thead>
                <tbody>
                  {data.tools.map((t) => (
                    <tr key={t.code}>
                      <td className="mono">{t.code}</td><td>{t.name}</td>
                      <td className="mono">{rp(t.hourly_rate)}</td>
                      <td className={isSynthetic(t.source) ? "muted" : ""}>{t.source}</td>
                      <td className="mono">{t.date}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {tab === "transports" && (
              <table className="tbl small">
                <thead><tr><th>Kode</th><th>Nama</th><th>Tarif /ton-km</th><th>Bongkar-muat /ton</th><th>Sumber</th><th>Tanggal</th></tr></thead>
                <tbody>
                  {data.transports.map((t) => (
                    <tr key={t.code}>
                      <td className="mono">{t.code}</td><td>{t.name}</td>
                      <td className="mono">{rp(t.rate_ton_km)}</td>
                      <td className="mono">{rp(t.load_unload_per_ton)}</td>
                      <td className={isSynthetic(t.source) ? "muted" : ""}>{t.source}</td>
                      <td className="mono">{t.date}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </>
      )}

      {/* ---- riwayat versi ---- */}
      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Riwayat versi harga — append-only per organisasi
      </div>
      <div style={{ border: "1px solid var(--line)", borderTop: "none", padding: 10, marginBottom: 12 }}>
        <div className="row wrap" style={{ gap: 10, marginBottom: 8 }}>
          <div className="field" style={{ margin: 0, width: 140 }}>
            <label>User</label>
            <input value={userId} aria-label="User id" onChange={(e) => setUserId(e.target.value)} />
          </div>
          <div className="field" style={{ margin: 0, width: 160 }}>
            <label>Organisasi</label>
            <input value={orgId} aria-label="Organisasi id" onChange={(e) => setOrgId(e.target.value)} />
          </div>
          <div className="field" style={{ margin: 0, width: 120 }}>
            <label>Peran</label>
            <select value={role} aria-label="Peran" onChange={(e) => setRole(e.target.value)}>
              <option value="viewer">viewer</option>
              <option value="engineer">engineer</option>
              <option value="admin">admin</option>
              <option value="owner">owner</option>
            </select>
          </div>
          <button className="btn" onClick={loadVersions}>Muat riwayat</button>
        </div>

        <div className="note small" style={{ marginBottom: 8 }}>
          Header identitas di atas mengidentifikasi <b>tenant</b>, bukan mengautentikasi orang.
          Tanpa Supabase Auth, siapa pun yang mengetik organisasi lain dan mengaku admin akan
          dilayani — batas ini <b>belum</b> menjadi kontrol keamanan nyata.
          Hanya peran <b>admin/owner</b> yang boleh menyimpan versi; engineer hanya membaca.
        </div>

        {verErr && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 8 }}>{verErr}</div>}

        {versions !== null && (
          <>
            <div className="kv-grid" style={{ marginBottom: 8 }}>
              <div className="kv"><div className="k">Versi tersimpan</div><div className="v mono">{versions.length}</div></div>
              <div className="kv"><div className="k">Terbaru</div><div className="v mono">{versions[0]?.version ?? "—"}</div></div>
              <div className="kv"><div className="k">Total perubahan</div>
                <div className="v mono">{versions.reduce((a, v) => a + (v.change_count ?? v.changes?.length ?? 0), 0)}</div>
              </div>
            </div>

            {versions.length > 0 && (
              <table className="tbl small" style={{ marginBottom: 8 }}>
                <thead><tr><th>Versi</th><th>Waktu</th><th>Oleh</th><th>Perubahan</th><th>Catatan</th></tr></thead>
                <tbody>
                  {versions.map((v) => (
                    <tr key={v.version}>
                      <td className="mono">{v.version}</td>
                      <td className="mono muted">{String(v.created_at).slice(0, 19).replace("T", " ")}</td>
                      <td className="mono">{v.created_by}</td>
                      <td className="mono">{v.change_count ?? v.changes?.length ?? 0}</td>
                      <td className="muted">{v.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </>
        )}

        <div className="row wrap" style={{ gap: 10 }}>
          <div className="field grow" style={{ margin: 0, minWidth: 220 }}>
            <label>Catatan versi</label>
            <input value={verNote} aria-label="Catatan versi"
              placeholder="mis. harga semen naik per Maret"
              onChange={(e) => setVerNote(e.target.value)} />
          </div>
          <button className="btn primary" onClick={saveVersion} disabled={!raw.trim()}>
            Simpan versi master
          </button>
        </div>
      </div>

      <div className="note small" style={{ marginTop: 12 }}>
        <b>Batas modul:</b> riwayat versi memerlukan Supabase yang sudah dimigrasi
        (<code>0003_price_masters.sql</code>); tanpa itu layar menyatakan 503, bukan berpura-pura
        menyimpan. Impor CSV/Excel AHSP, indeks harga wilayah, persetujuan berjenjang, dan
        autentikasi sungguhan (Supabase Auth) <b>belum ada</b> — header identitas hanya
        menandai tenant, tidak membuktikan siapa pelakunya. AHSP disusun di layar #30.
      </div>
    </div>
  );
}
