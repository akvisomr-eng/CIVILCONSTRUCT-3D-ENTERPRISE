/**
 * Impor Desain Lantai — DXF → 3D → BOQ → RAB (#31).
 *
 * Alur yang dijanjikan layar ini, dan yang benar-benar terjadi:
 *   1. pengguna memilih/menempel berkas DXF ASCII;
 *   2. server (cengine.design_import) membaca satuan, blok/INSERT, dinding, dan
 *      merangkai ruang tertutup;
 *   3. geometri yang sama dipakai untuk pratinjau 2D (SVG), 3D (three.js), BOQ,
 *      dan RAB — tidak ada angka yang dihitung ulang di peramban.
 *
 * Yang sengaja TIDAK dilakukan, dan dinyatakan di layar:
 *   * .dwg tidak dibaca — berkas biner ditolak dengan pesan yang menyebutkan
 *     jalan keluarnya (simpan ulang sebagai DXF ASCII);
 *   * dinding tanpa ketebalan tidak menghasilkan volume; jumlahnya dilaporkan
 *     agar pengguna tahu berapa banyak yang belum terhitung;
 *   * harga tidak pernah dikarang: tanpa master harga milik pengguna, tombol
 *     RAB memberi 400 yang menjelaskan apa yang kurang.
 */
import { useMemo, useRef, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { Grid, OrbitControls, Environment } from "@react-three/drei";
import {
  api,
  HttpError,
  type DesignAnalyseResult,
  type DesignModel3D,
  type DesignRabResult,
} from "../lib/api";

/** Bentuk master harga yang dikirim balik ke server; server yang memvalidasi. */
type PriceMasterPayload = {
  materials: unknown[]; wages: unknown[]; tools: unknown[]; transports: unknown[];
};

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

const fmt = (v: number, d = 2) =>
  v.toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
const rp = (v: number) =>
  "Rp " + v.toLocaleString("id-ID", { maximumFractionDigits: 0 });

// ---------------------------------------------------------------------------
// Pratinjau 2D: digambar dari geometri server, bukan gambar karangan.
// ---------------------------------------------------------------------------
function PlanPreview({ data }: { data: DesignAnalyseResult & { walls2d?: { start: [number, number]; end: [number, number] }[] } }) {
  const pts = data.spaces.flatMap((s) => [[s.centroid_m[0], s.centroid_m[1]] as [number, number]]);
  const wallPts = (data as unknown as { wall_segments?: { start: [number, number]; end: [number, number] }[] }).wall_segments ?? [];
  const all = [...pts, ...wallPts.flatMap((w) => [w.start, w.end])];
  if (!all.length) return <div className="muted small">Tidak ada geometri untuk digambar.</div>;

  const xs = all.map((p) => p[0]);
  const ys = all.map((p) => p[1]);
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const minY = Math.min(...ys), maxY = Math.max(...ys);
  const spanX = Math.max(maxX - minX, 0.5), spanY = Math.max(maxY - minY, 0.5);
  const W = 720, H = 460, PAD = 30;
  const scale = Math.min((W - 2 * PAD) / spanX, (H - 2 * PAD) / spanY);
  const toX = (x: number) => PAD + (x - minX) * scale;
  const toY = (y: number) => H - PAD - (y - minY) * scale;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto", background: "#0d1319", border: "1px solid var(--line)" }}>
      {wallPts.map((w, i) => (
        <line key={i} x1={toX(w.start[0])} y1={toY(w.start[1])}
          x2={toX(w.end[0])} y2={toY(w.end[1])}
          stroke="#5b7fa6" strokeWidth={3} strokeLinecap="round" />
      ))}
      {data.spaces.map((s) => (
        <circle key={s.name} cx={toX(s.centroid_m[0])} cy={toY(s.centroid_m[1])} r={4}
          fill={s.named ? "#38bdf8" : "#f59e0b"} />
      ))}
      {data.spaces.map((s) => (
        <text key={"t-" + s.name} x={toX(s.centroid_m[0]) + 8} y={toY(s.centroid_m[1]) - 6}
          fill="#cbd5e1" fontSize={11} fontFamily="monospace">
          {s.name} · {fmt(s.area_m2, 1)} m²
        </text>
      ))}
    </svg>
  );
}

// ---------------------------------------------------------------------------
// 3D: dinding + pelat dari respons server.
// ---------------------------------------------------------------------------
function Building3D({ model }: { model: DesignModel3D }) {
  const b = model.bounds_mm;
  const cx = (b.min_x + b.max_x) / 2000, cz = (b.min_y + b.max_y) / 2000;
  const sizeX = (b.max_x - b.min_x) / 1000, sizeZ = (b.max_y - b.min_y) / 1000;
  const size = Math.max(sizeX, sizeZ, 3);
  const h = b.height / 1000;

  return (
    <div style={{ height: 420, background: "#0a0e13", border: "1px solid var(--line)" }}>
      <Canvas shadows camera={{ position: [cx + size * 1.1, h * 2.2, cz + size * 1.4], fov: 45 }} dpr={[1, 1.6]}>
        <color attach="background" args={["#0a0e13"]} />
        <ambientLight intensity={0.6} />
        <directionalLight position={[20, 30, 15]} intensity={1.2} castShadow />
        <Grid args={[80, 80]} cellSize={1} cellColor="#1b2530" sectionColor="#26384a"
          fadeDistance={70} infiniteGrid />
        <Environment preset="city" />
        <OrbitControls target={[cx, h * 0.4, cz]} makeDefault />

        {model.walls.map((w) => {
          const x1 = w.start[0] / 1000, y1 = w.start[1] / 1000;
          const x2 = w.end[0] / 1000, y2 = w.end[1] / 1000;
          const len = Math.hypot(x2 - x1, y2 - y1);
          const ang = Math.atan2(y2 - y1, x2 - x1);
          return (
            <mesh key={w.name} position={[(x1 + x2) / 2, w.height_mm / 2000, (y1 + y2) / 2]}
              rotation={[0, -ang, 0]} castShadow receiveShadow>
              <boxGeometry args={[len, w.height_mm / 1000, w.thickness_mm / 1000]} />
              <meshStandardMaterial color="#7c8a9a" metalness={0.2} roughness={0.6} />
            </mesh>
          );
        })}

        {model.slabs.map((s) => (
          <mesh key={s.name} position={[0, -0.06, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
            <planeGeometry args={[sizeX || 1, sizeZ || 1]} />
            <meshStandardMaterial color="#2f3d4c" roughness={0.95} />
          </mesh>
        ))}
      </Canvas>
    </div>
  );
}

export default function DesignImportWorkspace({ log }: Props) {
  const [text, setText] = useState("");
  const [fileName, setFileName] = useState<string | null>(null);
  // "dxf" | "dwg" — menentukan rute server mana yang dipanggil. Berkas DWG
  // dikirim base64; berkas besar diunggah ke Storage lalu dikirim sebagai path.
  const [format, setFormat] = useState<"dxf" | "dwg">("dxf");
  const [dwgBase64, setDwgBase64] = useState<string>("");
  const [dwgHint, setDwgHint] = useState<Record<string, unknown> | null>(null);
  const [thickness, setThickness] = useState<string>("");
  const [height, setHeight] = useState<string>("3000");
  const [units, setUnits] = useState<string>("");
  const [pitch, setPitch] = useState<string>("");
  const [overhang, setOverhang] = useState<string>("600");
  const [roofKind, setRoofKind] = useState<string>("gable");

  const [analysis, setAnalysis] = useState<DesignAnalyseResult | null>(null);
  const [model3d, setModel3d] = useState<DesignModel3D | null>(null);
  const [rab, setRab] = useState<DesignRabResult | null>(null);
  const [master, setMaster] = useState<PriceMasterPayload | null>(null);
  const [demoItems, setDemoItems] = useState<Record<string, unknown>[] | null>(null);
  const [masterNote, setMasterNote] = useState<string>("");
  const [ppn, setPpn] = useState("11");
  const [overhead, setOverhead] = useState("10");
  const [slabThk, setSlabThk] = useState("0.12");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  // Parameter yang SAMA untuk DXF dan DWG: perilaku kedua format harus
  // identik, kalau tidak hasilnya berbeda hanya karena format berkasnya.
  const params = useMemo(() => {
    const p: Record<string, unknown> = {};
    if (thickness.trim()) p.wall_thickness_mm = Number(thickness);
    if (height.trim()) p.wall_height_mm = Number(height);
    if (units.trim()) p.units = units.trim();
    if (pitch.trim()) p.roof_pitch_deg = Number(pitch);
    if (overhang.trim()) p.roof_overhang_mm = Number(overhang);
    return p;
  }, [thickness, height, units, pitch, overhang, roofKind]);

  /**
   * Badan permintaan sesuai format berkas yang sedang dimuat.
   *
   * `path` (objek di Storage) sengaja TIDAK dipakai layar ini: jalur unggah
   * belum aktif, jadi mengirimnya hanya akan menghasilkan 400. API tetap
   * menerimanya untuk pemanggil yang menyediakan Storage sendiri.
   */
  const payload = useMemo(() => {
    if (format === "dwg") return { ...params, content_base64: dwgBase64 };
    return { ...params, dxf: text };
  }, [format, params, text, dwgBase64]);

  // Batas base64: satu perjalanan untuk berkas yang muat. Di atas ini
  // jalur Storage BELUM dapat dipakai — bucket `desain` privat dengan RLS
  // aktif dan NOL kebijakan pada storage.objects, sedangkan server memakai
  // kunci anon. Menawarkan "unggah" yang pasti 403 hanya memindahkan
  // kebuntuan ke tempat yang lebih membingungkan; lebih baik ditolak di sini
  // dengan kalimat yang menyebutkan jalan keluarnya.
  const DWG_INLINE_MAX = 4 * 1024 * 1024;

  const onFile = async (f: File) => {
    setError(null); setDwgHint(null);
    if (/\.dwg$/i.test(f.name)) {
      setFormat("dwg");
      const buf = await f.arrayBuffer();
      const bytes = new Uint8Array(buf);
      if (bytes.length > DWG_INLINE_MAX) {
        setDwgBase64(""); setFileName(null);
        const mb = (bytes.length / 1024 / 1024).toFixed(1);
        const msg = `Berkas ${mb} MB melebihi batas kirim langsung 4 MB. ` +
          "Jalur unggah ke penyimpanan belum aktif (bucket privat, tanpa kebijakan " +
          "akses untuk kunci server). Untuk sekarang: pangkas/bersihkan gambar di CAD, " +
          "atau ekspor denah sebagai DXF ASCII.";
        setError(msg);
        log("err", msg);
        return;
      }
      // base64 bertahap: spread argumen pada array besar melempar RangeError
      // (stack), jadi dikonversi per potongan.
      let bin = "";
      const CHUNK = 0x8000;
      for (let i = 0; i < bytes.length; i += CHUNK) {
        bin += String.fromCharCode(...bytes.subarray(i, i + CHUNK));
      }
      setDwgBase64(btoa(bin)); setText("");
      setFileName(f.name);
      log("info", `DWG dimuat: ${f.name} (${(bytes.length / 1024).toFixed(0)} kB, base64).`);
      return;
    }
    setFormat("dxf"); setDwgBase64("");
    const raw = await f.text();
    setText(raw); setFileName(f.name);
    log("info", `Berkas dimuat: ${f.name} (${(raw.length / 1024).toFixed(0)} kB).`);
  };

  const runAnalyse = async () => {
    setBusy("analyse"); setError(null); setRab(null);
    try {
      const call = format === "dwg" ? api.dwgAnalyse : api.designAnalyse;
      const res = await call(payload);
      setAnalysis(res);
      log("ok", `Denah terbaca: ${res.spaces.length} ruang, satuan ${res.units.name}.`);
      if (res.walls_without_thickness.length) {
        log("warn", `${res.walls_without_thickness.length} dinding tanpa ketebalan — volumenya belum dihitung.`);
      }
      if (res.open_chains.length) {
        log("warn", `${res.open_chains.length} rangkaian garis tidak menutup (celah terbesar ${fmt(Math.max(...res.open_chains.map(c => c.gap)) / 1000, 2)} m).`);
      }
    } catch (e) {
      setAnalysis(null);
      // 400 karena satuan tidak dinyatakan membawa `hint` berisi usulan.
      // Usulan itu DITAMPILKAN, tidak diterapkan diam-diam — pengguna yang
      // memilih, karena berkas yang sama bisa sah dalam beberapa satuan.
      if (e instanceof HttpError && e.hint) setDwgHint(e.hint);
      setError((e as Error).message);
      log("err", `Analisa gagal: ${(e as Error).message}`);
    } finally { setBusy(null); }
  };

  const run3d = async () => {
    setBusy("3d"); setError(null);
    try {
      const call = format === "dwg" ? api.dwgModel3d : api.designModel3d;
      const res = await call(payload);
      setModel3d(res);
      log("ok", `Model 3D: ${res.walls.length} dinding, ${res.slabs.length} pelat.`);
    } catch (e) {
      setModel3d(null); setError((e as Error).message);
      log("err", `Model 3D gagal: ${(e as Error).message}`);
    } finally { setBusy(null); }
  };

  // Satu panggilan demo mengembalikan master DAN daftar AHSP-nya. Dulu layar
  // ini membaca kunci "ahsp" yang tidak ada (bentuk responsnya {hsp, rab,
  // items, master}), sehingga tombol RAB selalu berakhir 400 "items wajib".
  // Membaca kunci yang salah bukan kesalahan server — tetapi diam-diam
  // menghasilkan tombol yang tidak pernah bekerja.
  const loadMaster = async () => {
    setBusy("master"); setError(null);
    try {
      const res = await api.priceAhspDemo() as unknown as {
        master: PriceMasterPayload;
        items: Record<string, unknown>[];
      };
      if (!res?.master || !Array.isArray(res?.items) || !res.items.length) {
        throw new Error("respons demo tidak memuat master/items — periksa /api/price/ahsp/demo");
      }
      setMaster(res.master);
      setDemoItems(res.items);
      setMasterNote(
        `Master CONTOH SINTETIS (${res.items.length} AHSP) — bukan harga pasar. ` +
        "Ganti dengan harga Anda di layar #29 sebelum angka ini dipakai.");
      log("warn", `Master harga contoh dimuat: ${res.items.length} AHSP. Angka RAB memakai harga SINTETIS.`);
    } catch (e) {
      setMaster(null); setDemoItems(null);
      setError((e as Error).message);
      log("err", `Master harga gagal dimuat: ${(e as Error).message}`);
    } finally { setBusy(null); }
  };

  const runRab = async () => {
    setBusy("rab"); setError(null);
    try {
      if (!master || !demoItems) throw new Error("Muat master harga lebih dulu — server tidak mengarang harga.");
      const call = format === "dwg" ? api.dwgRab : api.designRab;
      const res = await call({
        ...payload,
        master: master as unknown as Record<string, unknown>,
        items: demoItems,
        overhead_pct: Number(overhead) || 0,
        ppn_pct: Number(ppn) || 0,
        slab_thickness_m: Number(slabThk) || 0.12,
      });
      setRab(res);
      log("ok", `RAB tersusun: ${rp(res.grand_total)} (${res.rows.length} baris dihitung).`);
      if (res.unmapped.length) {
        log("warn", `${res.unmapped.length} pekerjaan BOQ belum punya padanan AHSP dan DILEWATI — lihat daftar di layar.`);
      }
    } catch (e) {
      setRab(null); setError((e as Error).message);
      log("err", `RAB gagal: ${(e as Error).message}`);
    } finally { setBusy(null); }
  };

  return (
    <div>
      <div className="ws-head">
        <h2>Impor Desain Lantai — DXF/DWG → 3D → BOQ → RAB</h2>
        <span className="badge ok">DXF ASCII</span>
        <span className="badge ok">DWG R13–R2018</span>
        <div className="grow" />
        {fileName && <span className="small muted mono">{fileName}</span>}
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        <b>DXF ASCII</b> dan <b>DWG (R13–R2018)</b> dibaca di server dengan satu mesin yang sama:
        satuan dari header, blok dan INSERT (termasuk larik), garis dinding, lalu ruang tertutup
        dirangkai dan diberi nama dari teks di dalamnya. Semua angka di layar berasal dari
        respons server. DWG dibaca oleh fungsi terpisah (<code>api/dwg.py</code>) supaya rute lain
        tidak menanggung waktu muat pembaca biner.
        <br />
        <b>Yang dipotong dan yang tidak:</b> bukaan pintu/jendela dipotong dari luas dinding
        <i>hanya bila ukurannya terukur dari geometri blok</i>; atap dihitung hanya bila Anda
        mengisi kemiringannya; besi hanya bila denah menulis notasi seperti <code>D13-150</code>.
        Yang tidak terbaca dilaporkan, tidak dikarang.
      </div>

      <div className="row wrap" style={{ gap: 10, marginBottom: 10 }}>
        <button className="btn" onClick={() => fileRef.current?.click()}>
          {busy === "upload" ? "Mengunggah…" : "Pilih berkas .dxf / .dwg"}
        </button>
        <input ref={fileRef} type="file" accept=".dxf,.dwg,text/plain"
          style={{ display: "none" }}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) void onFile(f);
            // nilainya direset agar berkas yang sama dapat dipilih ulang
            e.target.value = "";
          }} />
        <a className="btn" href={api.designSampleUrl()} download="contoh-denah-3-ruang.dxf">
          Unduh contoh .dxf
        </a>
        <div className="field" style={{ margin: 0, width: 130 }}>
          <label>Tebal dinding (mm)</label>
          <input value={thickness} placeholder="dari teks" aria-label="Tebal dinding"
            onChange={(e) => setThickness(e.target.value)} />
        </div>
        <div className="field" style={{ margin: 0, width: 120 }}>
          <label>Tinggi dinding (mm)</label>
          <input value={height} aria-label="Tinggi dinding"
            onChange={(e) => setHeight(e.target.value)} />
        </div>
        <div className="field" style={{ margin: 0, width: 130 }}>
          <label>Kemiringan atap (°)</label>
          <input value={pitch} placeholder="tanpa atap" aria-label="Kemiringan atap"
            onChange={(e) => setPitch(e.target.value)} />
        </div>
        <div className="field" style={{ margin: 0, width: 110 }}>
          <label>Bentuk atap</label>
          <select value={roofKind} aria-label="Bentuk atap"
            onChange={(e) => setRoofKind(e.target.value)}>
            <option value="gable">pelana</option>
            <option value="flat">datar</option>
          </select>
        </div>
        <div className="field" style={{ margin: 0, width: 110 }}>
          <label>Satuan</label>
          <select value={units} aria-label="Satuan" onChange={(e) => setUnits(e.target.value)}>
            <option value="">dari berkas</option>
            <option value="mm">mm</option>
            <option value="cm">cm</option>
            <option value="m">m</option>
            <option value="in">inci</option>
            <option value="ft">kaki</option>
          </select>
        </div>
        <button className="btn primary" disabled={!text || busy !== null} onClick={runAnalyse}>
          {busy === "analyse" ? "Membaca denah…" : "Analisa denah"}
        </button>
      </div>

      <div className="field" style={{ marginBottom: 10 }}>
        <label>Isi berkas DXF (dapat ditempel langsung)</label>
        <textarea value={text} onChange={(e) => { setText(e.target.value); setFileName(null); }}
          rows={4} spellCheck={false} aria-label="Isi DXF"
          placeholder="0&#10;SECTION&#10;2&#10;HEADER…" />
      </div>

      {dwgHint?.usulan ? (
        <div className="note small" style={{ marginBottom: 12 }}>
          <b>Berkas ini tidak menyatakan satuannya.</b>{" "}
          {String(dwgHint.alasan ?? "")}{" "}
          {Array.isArray(dwgHint.kandidat) && (
            <>
              Pilih yang benar:{" "}
              {(dwgHint.kandidat as { satuan: string; bentang_m: number }[]).map((k) => (
                <button key={k.satuan} className="btn sm" style={{ marginRight: 6 }}
                  onClick={() => {
                    setUnits(k.satuan);
                    setDwgHint(null);
                    log("info", `Satuan ${k.satuan} dipilih untuk berkas ini — jalankan analisa lagi.`);
                  }}>
                  {k.satuan} ({fmt(k.bentang_m, 2)} m)
                </button>
              ))}
            </>
          )}
          Satuan tidak pernah diterapkan otomatis: denah 8 m terbaca 8000 dalam mm dan 8 dalam
          meter, dan keduanya sah.
        </div>
      ) : null}

      {error && (
        <div className="note small" style={{ marginBottom: 12, borderColor: "var(--bad)", color: "var(--bad)" }}>
          {error}
        </div>
      )}

      {analysis && (
        <>
          <div className="kv-grid" style={{ marginBottom: 12 }}>
            <div className="kv"><div className="k">Satuan terbaca</div>
              <div className="v">{analysis.units.name} <span className="muted small">({analysis.units.source})</span></div></div>
            <div className="kv"><div className="k">Ruang tertutup</div>
              <div className="v mono">{analysis.spaces.length}</div></div>
            <div className="kv"><div className="k">Luas lantai</div>
              <div className="v mono">{fmt(analysis.boq.slab_area_m2)} m²</div></div>
            <div className="kv"><div className="k">Dinding terhitung</div>
              <div className="v mono">{analysis.walls}</div></div>
            <div className="kv"><div className="k">Dinding tanpa tebal</div>
              <div className="v mono" style={{ color: analysis.walls_without_thickness.length ? "var(--warn)" : undefined }}>
                {analysis.walls_without_thickness.length}</div></div>
            <div className="kv"><div className="k">Volume dinding</div>
              <div className="v mono">{fmt(analysis.boq.wall_volume_m3, 3)} m³</div></div>
            <div className="kv"><div className="k">Entitas terbaca</div>
              <div className="v mono">{String(analysis.stats.entities_after_insert_expansion ?? "—")}</div></div>
            <div className="kv"><div className="k">Rangkaian terbuka</div>
              <div className="v mono" style={{ color: analysis.open_chains.length ? "var(--warn)" : undefined }}>
                {analysis.open_chains.length}</div></div>
            <div className="kv"><div className="k">Bukaan dipotong</div>
              <div className="v mono">{analysis.openings?.length ?? 0}</div></div>
            <div className="kv"><div className="k">Atap</div>
              <div className="v mono">{analysis.roof ? `${fmt(analysis.roof.slope_area_m2)} m²` : "—"}</div></div>
            <div className="kv"><div className="k">Pembesian</div>
              <div className="v mono">{analysis.rebar ? `${fmt(analysis.rebar.total_kg, 1)} kg` : "—"}</div></div>
          </div>

          {(analysis.openings?.length || analysis.openings_unplaced?.length ||
            analysis.roof || analysis.stair || analysis.rebar) && (
            <div className="note small" style={{ marginBottom: 12 }}>
              <b>Yang ikut dihitung.</b>{" "}
              {analysis.openings?.length ? (
                <>
                  {analysis.openings.length} bukaan dipotong dari luas dinding
                  {analysis.boq.wall_volume_gross_m3 !== undefined && (
                    <> — volume bruto {fmt(analysis.boq.wall_volume_gross_m3, 3)} m³, bersih{" "}
                      {fmt(analysis.boq.wall_volume_m3, 3)} m³, selisih bukaan{" "}
                      {fmt(analysis.boq.opening_area_m2 ?? 0)} m² × tebal</>
                  )}
                  {": "}{analysis.openings.slice(0, 4).map((o) => (
                    <span key={`${o.block}-${o.offset_mm}`} className="mono">
                      {o.kind === "door" ? "pintu" : "jendela"} {fmt(o.width_mm, 0)}×
                      {fmt(o.height_mm, 0)} mm;{" "}
                    </span>
                  ))}.
                </>
              ) : null}{" "}
              {analysis.openings_unplaced?.length ? (
                <span style={{ color: "var(--warn)" }}>
                  {analysis.openings_unplaced.length} blok bukaan TIDAK dipotong karena ukurannya
                  tidak terukur atau tidak menempel dinding ({analysis.openings_unplaced[0]?.reason}
                  {analysis.openings_unplaced.length > 1 ? "; …" : ""}). Luas dinding tetap utuh
                  untuk bagian itu — lebih baik kelebihan yang terlihat daripada kekurangan yang tersembunyi.
                </span>
              ) : null}{" "}
              {analysis.roof ? (
                <>
                  Atap {analysis.roof.kind === "gable" ? "pelana" : "datar"} dari tapak{" "}
                  {fmt(analysis.roof.width_mm / 1000, 2)}×{fmt(analysis.roof.length_mm / 1000, 2)} m,
                  kemiringan {analysis.roof.pitch_deg}°, luas miring{" "}
                  {fmt(analysis.roof.slope_area_m2)} m².
                </>
              ) : null}{" "}
              {analysis.stair ? (
                <>
                  Tangga {analysis.stair.risers} riser ({fmt(analysis.stair.riser_height_mm)} mm),
                  tanjakan {fmt(analysis.stair.tread_depth_mm)} mm —{" "}
                  {analysis.stair.comfortable ? "dalam rentang nyaman" : (
                    <span style={{ color: "var(--warn)" }}>DI LUAR rentang nyaman 150–190/250–320 mm</span>
                  )}, volume {fmt(analysis.stair.volume_m3, 3)} m³.
                </>
              ) : null}{" "}
              {analysis.rebar ? (
                <>
                  Besi D{analysis.rebar.diameter_mm}-{analysis.rebar.spacing_mm} dua arah:{" "}
                  {fmt(analysis.rebar.kg_per_m2, 2)} kg/m² × {fmt(analysis.rebar.area_m2)} m² ={" "}
                  {fmt(analysis.rebar.total_kg, 1)} kg (lewatan tidak dihitung).
                </>
              ) : null}
            </div>
          )}

          {analysis.spaces.length > 0 && (
            <table className="table" style={{ marginBottom: 12 }}>
              <thead><tr><th>Ruang</th><th>Nama dari gambar?</th><th>Luas (m²)</th><th>Keliling (m)</th></tr></thead>
              <tbody>
                {analysis.spaces.map((s) => (
                  <tr key={s.name}>
                    <td>{s.name}</td>
                    <td className="muted">{s.named ? "ya" : <span style={{ color: "var(--warn)" }}>tidak — diberi nomor</span>}</td>
                    <td className="mono">{fmt(s.area_m2)}</td>
                    <td className="mono">{fmt(s.perimeter_m)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          <div className="row wrap" style={{ gap: 10, marginBottom: 12 }}>
            <button className="btn" onClick={run3d} disabled={busy !== null}>
              {busy === "3d" ? "Menyusun…" : "Bangun model 3D"}
            </button>
            <button className="btn" onClick={loadMaster}>Muat master harga contoh</button>
            <button className="btn primary" onClick={runRab} disabled={busy !== null || !master}>
              {busy === "rab" ? "Menghitung…" : "Hitung RAB"}
            </button>
            <div className="field" style={{ margin: 0, width: 100 }}>
              <label>Overhead %</label>
              <input value={overhead} aria-label="Overhead persen" onChange={(e) => setOverhead(e.target.value)} />
            </div>
            <div className="field" style={{ margin: 0, width: 90 }}>
              <label>PPN %</label>
              <input value={ppn} aria-label="PPN persen" onChange={(e) => setPpn(e.target.value)} />
            </div>
            <div className="field" style={{ margin: 0, width: 120 }}>
              <label>Tebal pelat (m)</label>
              <input value={slabThk} aria-label="Tebal pelat meter" onChange={(e) => setSlabThk(e.target.value)} />
            </div>
          </div>

          {analysis.walls_without_thickness.length > 0 && (
            <div className="note small" style={{ marginBottom: 12 }}>
              <b>{analysis.walls_without_thickness.length} dinding tanpa ketebalan</b> tidak menghasilkan volume.
              {analysis.thickness_hint_mm
                ? ` Berkas menyebut ketebalan ${analysis.thickness_hint_mm} mm untuk sebagian dinding — isi kolom "Tebal dinding" dengan ${analysis.thickness_hint_mm} lalu analisa ulang bila dinding lain memang setebal itu.`
                : " Isi kolom \"Tebal dinding\" dengan ketebalan yang benar lalu analisa ulang."}
              {" "}Menebak ketebalan akan mengarang volume, dan volume karangan langsung menjadi uang di RAB.
            </div>
          )}

          {analysis.open_chains.length > 0 && (
            <div className="note small" style={{ marginBottom: 12 }}>
              <b>{analysis.open_chains.length} rangkaian garis tidak menutup.</b> Celahnya bukan ruang:
              {analysis.open_chains.slice(0, 3).map((c, i) => (
                <span key={i}> celah {fmt(c.gap / 1000, 2)} m ({fmt(c.start[0] / 1000, 2)},{fmt(c.start[1] / 1000, 2)})
                  {" → "}({fmt(c.end[0] / 1000, 2)},{fmt(c.end[1] / 1000, 2)}){i < Math.min(3, analysis.open_chains.length) - 1 ? ";" : "."}</span>
              ))}
              {" "}Perbaiki di CAD atau naikkan toleransi snap.
            </div>
          )}

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Pratinjau denah (dari geometri server)
          </div>
          <div style={{ border: "1px solid var(--line)", borderTop: "none", padding: 8, marginBottom: 12 }}>
            <PlanPreview data={analysis as DesignAnalyseResult} />
          </div>

          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            BOQ dari geometri
          </div>
          <table className="table" style={{ marginBottom: 10 }}>
            <thead><tr><th>Kode</th><th>Uraian</th><th>Satuan</th><th>Kuantitas</th><th>Dasar hitung</th></tr></thead>
            <tbody>
              {analysis.boq.lines.map((l) => (
                <tr key={l.code}>
                  <td className="mono">{l.code}</td><td>{l.description}</td>
                  <td>{l.unit}</td><td className="mono">{fmt(l.quantity, 3)}</td>
                  <td className="muted small">{l.basis}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="note small" style={{ marginBottom: 12 }}>{analysis.boq.rule}</div>
        </>
      )}

      {model3d && (
        <>
          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            Model 3D (dinding &amp; pelat dari DXF)
          </div>
          <div style={{ border: "1px solid var(--line)", borderTop: "none", padding: 8, marginBottom: 12 }}>
            <Building3D model={model3d} />
            <div className="note small" style={{ marginTop: 8 }}>
              {model3d.walls.length} dinding dan {model3d.slabs.length} pelat, tinggi {fmt(model3d.bounds_mm.height / 1000, 2)} m.
              {" "}{model3d.note}
            </div>
          </div>
        </>
      )}

      {masterNote && (
        <div className="note small" style={{ marginBottom: 10, borderColor: "var(--warn)" }}>{masterNote}</div>
      )}

      {rab && (
        <>
          <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
            RAB — volume dari DXF, harga dari master Anda
          </div>
          <table className="table" style={{ marginBottom: 10 }}>
            <thead><tr><th>AHSP</th><th>Uraian</th><th>Volume</th><th>Sat</th><th>HSP</th><th>Jumlah</th></tr></thead>
            <tbody>
              {rab.rows.map((r) => (
                <tr key={r.code}>
                  <td className="mono">{r.code}</td><td>{r.name}</td>
                  <td className="mono">{fmt(r.volume, 3)}</td><td>{r.unit}</td>
                  <td className="mono">{rp(r.hsp)}</td>
                  <td className="mono">{rp(r.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="kv-grid" style={{ marginBottom: 10 }}>
            <div className="kv"><div className="k">Subtotal</div><div className="v mono">{rp(rab.subtotal)}</div></div>
            <div className="kv"><div className="k">Overhead ({rab.overhead_pct}%)</div><div className="v mono">{rp(rab.overhead)}</div></div>
            <div className="kv"><div className="k">PPN ({rab.ppn_pct}%)</div><div className="v mono">{rp(rab.ppn)}</div></div>
            <div className="kv"><div className="k">Grand total</div><div className="v mono"><b>{rp(rab.grand_total)}</b></div></div>
          </div>

          {rab.unmapped.length > 0 && (
            <div className="note small" style={{ marginBottom: 10, borderColor: "var(--warn)" }}>
              <b>Tidak masuk RAB</b> (tidak ada AHSP padanan):
              <ul style={{ margin: "4px 0 0 18px" }}>
                {rab.unmapped.map((u) => (
                  <li key={u.boq_code}><span className="mono">{u.boq_code}</span> — {fmt(u.quantity, 3)} {u.unit}: {u.reason}</li>
                ))}
              </ul>
              Pekerjaan ini <b>belum</b> ada harganya. Menambahkannya ke total tanpa AHSP berarti mengarang harga.
            </div>
          )}

          {rab.warnings.length > 0 && (
            <div className="note small" style={{ marginBottom: 10 }}>
              {rab.warnings.map((w, i) => <div key={i}>• {w}</div>)}
            </div>
          )}

          <div className="note small">{rab.rule}</div>
        </>
      )}

      <div className="note small" style={{ marginTop: 12 }}>
        <b>Batas yang masih ada, dinyatakan apa adanya:</b> DXF biner dan DWG di luar R13–R2018
        tetap ditolak dengan pesan, bukan ditebak. Bukaan dipotong <b>hanya</b> bila geometri
        bloknya terukur — blok tanpa geometri (atau yang jauh dari dinding) dilaporkan dan tidak
        memotong apa pun. Atap memakai kotak pembatas ruang, jadi bentuk atap yang tidak persegi
        (L, U, pelana bersusun) belum diikuti konturnya. Tangga hanya dibaca dari teks yang
        menyebut jumlah riser; tangga yang hanya digambar sebagai garis tidak dikenali. Pembesian
        hanya dari notasi <code>D13-150</code>; lewatan, bekisting, dan rusuk tangga tidak
        dihitung. Tulangan balok/kolom belum diambil karena denah tidak memuatnya. Volume pelat
        memakai tebal yang Anda isi. Berkas DWG di atas <b>4 MB</b> belum dapat
        dikirim: jalur unggah ke penyimpanan belum aktif (bucket privat tanpa
        kebijakan akses untuk kunci server), dan itu dinyatakan di layar —
        bukan dibiarkan gagal dengan pesan samar.
      </div>
    </div>
  );
}
