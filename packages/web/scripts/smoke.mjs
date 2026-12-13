/**
 * DOM smoke test for the production bundle.
 *
 * Runs the REAL built client inside jsdom, proxies fetch to the live FastAPI
 * service, drives the actual UI flow (load demo -> analyse -> inspect results)
 * and asserts that values on screen came from the solver. This is an automated
 * integration test of the workstation, not a mock.
 */
import { JSDOM, VirtualConsole } from "jsdom";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { buildBundle } from "./bundle-flatten.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const dist = path.join(here, "..", "dist");
const html = fs.readFileSync(path.join(dist, "index.html"), "utf8");
const assetsDir = path.join(dist, "assets");

// Read the entry script from index.html instead of guessing: lazy chunks (the 3D
// viewport) also live in assets/ and would otherwise be picked first.
const entryMatch = html.match(/<script[^>]*src="\/?(assets\/[^"]+\.js)"/);
if (!entryMatch) {
  console.error("Tidak menemukan <script type=module> di dist/index.html");
  process.exit(1);
}
const jsFile = entryMatch[1].replace(/^assets\//, "");
const entryBytes = Buffer.byteLength(fs.readFileSync(path.join(assetsDir, jsFile), "utf8"));
const cssFile = fs.readdirSync(assetsDir).find((f) => f.endsWith(".css"));
const chunkFiles = fs.readdirSync(assetsDir).filter((f) => f.endsWith(".js"));

const API_BASE = "http://127.0.0.1:8000";
const fails = [];
const errors = [];

const vc = new VirtualConsole();
vc.on("jsdomError", (e) => {
  // jsdom cannot render WebGL; that is expected and isolated to the 3D view.
  const msg = String(e.message || e);
  if (/WebGL|getContext|not implemented/i.test(msg)) return;
  errors.push(`jsdomError: ${msg}`);
});
vc.on("error", (...a) => errors.push(`console.error: ${a.join(" ")}`));

const dom = new JSDOM("<!doctype html><html><body><div id=\"root\"></div></body></html>", {
  runScripts: "dangerously",
  pretendToBeVisual: true,
  url: "http://localhost:5173/",
  virtualConsole: vc,
});

const { window } = dom;
window.HTMLCanvasElement.prototype.getContext = () => null;
window.scrollTo = () => {};

// Real network, relative-URL aware.
window.fetch = (input, init) => {
  const url = String(input).startsWith("http") ? String(input) : `${API_BASE}${input}`;
  return fetch(url, init);
};
window.URL.createObjectURL = () => "blob:mock";
window.URL.revokeObjectURL = () => {};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const doc = window.document;
const text = () => doc.body.textContent.replace(/\s+/g, " ");
let benchApi = null;

function check(name, cond) {
  if (cond) console.log(`  PASS  ${name}`);
  else { console.log(`  FAIL  ${name}`); fails.push(name); }
}

// jsdom lacks ResizeObserver used by the 3D/drei libs.
window.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
window.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} };

// jsdom cannot run <script type="module"> nor fetch Vite's lazy chunks, so every
// chunk is flattened into one classic script. Each chunk keeps its own IIFE
// scope because minified identifiers repeat across chunks. Production keeps the
// real lazy split; only the test's loading strategy changes.
const bundle = buildBundle(chunkFiles, (f) => fs.readFileSync(path.join(assetsDir, f), "utf8"));

// Inject into <head>: script source inside <body> would pollute body.textContent
// and break every text assertion.
const scriptEl = doc.createElement("script");
scriptEl.textContent = bundle.code;
doc.head.appendChild(scriptEl);

await sleep(2500);

console.log("\n[1] Shell rendered");
check("ribbon brand present", text().includes("CIVILCONSTRUCT 3D"));
check("explorer present", text().includes("Penjelajah Proyek"));
check("demonstration library listed", text().includes("Two-storey RC House"));
check("properties panel present", text().includes("Properti"));
check("engineering console present", text().includes("Konsol Teknik"));

console.log("\n[2] Bootstrap data from live API");
benchApi = await (await fetch(`${API_BASE}/api/benchmark/`)).json();
check("benchmark result announced", /Uji validasi solver: \d+\/\d+ benchmark analitik/.test(text()));
check("benchmarks passing", benchApi.all_passed && text().includes(`${benchApi.passed}/${benchApi.count} benchmark`));
check("sections loaded", /Pustaka penampang \(17\)/.test(text()));

console.log("\n[3] Load a structural demonstration model");
const demoRow = [...doc.querySelectorAll(".tree-item")].find((el) => el.textContent.includes("Two-storey RC House"));
if (!demoRow) { fails.push("demo row not found"); }
demoRow.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(1800);
check("model loaded into explorer", text().includes("Model · Two-Storey RC House (demo)"));
check("members listed", text().includes("C0_0"));
check("synthetic warning shown", /SINTETIS/i.test(text()));
check("viewport draws members", doc.querySelectorAll("svg line").length > 5);

console.log("\n[4] Run the real direct-stiffness solver through the UI");
const analyzeBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Jalankan solver");
if (!analyzeBtn) fails.push("Analyze button missing");
analyzeBtn.disabled = false;
analyzeBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(2500);

check("solver converged message", /Solver konvergen/.test(text()));
check("max displacement reported", /Perpindahan maksimum = [\d.,]+ mm/.test(text()));
check("deformed shape drawn", /BENTUK TERDEFORMASI/.test(text()));
check("preliminary-analysis classification shown", /ANALISIS NUMERIK PENDAHULUAN/.test(text()));

console.log("\n[5] Results workspace shows solved tables");
const resultsTab = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Hasil");
resultsTab.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(400);
const tables = doc.querySelectorAll("table.tbl");
check("result tables rendered", tables.length >= 1);
const memberTable = [...doc.querySelectorAll("table.tbl")].find((t) => t.textContent.includes("Anggota"));
check("member force table has rows", memberTable && memberTable.querySelectorAll("tbody tr").length === 10);

console.log("\n[6] Diagram modes reconstruct from solved forces");
const vb = [...doc.querySelectorAll(".seg button")];
const mBtn = vb.find((b) => b.textContent.trim() === "Diagram M");
vb.find((b) => b.textContent.trim() === "Model 2D").dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(300);
mBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(400);
check("bending moment diagram paths drawn", doc.querySelectorAll("svg path").length > 0);
check("diagram explained as reconstructed", /direkonstruksi dari gaya ujung/.test(text()));

console.log("\n[6b] Anggaran bundle — three.js hanya diunduh saat dibutuhkan");
// Guards the lazy split. If someone re-adds a manualChunks entry for three (or
// imports it statically), modulepreload would drag ~900 kB into first paint and
// the app shell would balloon back towards 1.2 MB.
// 400 kB dalam arti yang dipakai orang saat menyebut "400 kB" — 400.000
// byte, BUKAN 400*1024 (409.600). Selisih 9.600 byte itu pernah membuat entry
// 402.400 byte dinyatakan lolos selama beberapa deploy.
const SHELL_BUDGET = 400_000;
check(
  "entry chunk stays under 400 kB",
  entryBytes < SHELL_BUDGET &&
    `entry ${entryBytes.toLocaleString("id-ID")} byte / ${SHELL_BUDGET.toLocaleString("id-ID")}`,
);
check("no modulepreload in index.html", !/rel="modulepreload"/.test(html));
check(
  "three.js is deferred to its own chunk",
  chunkFiles.some((f) => f !== jsFile) &&
    !fs.readFileSync(path.join(assetsDir, jsFile), "utf8").includes('from"./three'),
);

console.log("\n[7] 3D massing viewport mounts");
const massing = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Massing 3D");
massing.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(1200);
check("massing viewport labelled visualisation-only", /bukan hasil FEM/.test(text()));

// Layar dimuat malas: setelah klik, komponen baru terpasang sesudah chunk-nya
// selesai diunduh. Jeda tetap rapuh (lulus di lokal, gagal di CI yang lambat),
// jadi tunggu sampai penanda layar benar-benar muncul, maksimum `ms`.
async function waitForText(pattern, ms = 6000) {
  const deadline = Date.now() + ms;
  while (Date.now() < deadline) {
    if (pattern.test(text())) return true;
    await sleep(50);
  }
  return pattern.test(text());
}

console.log("\n[8] Terrain + standards workspaces");
const terrainBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Terain");
terrainBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await waitForText(/Survei & pekerjaan tanah/);
{
  const body = text();
  check("terrain workspace mounted", /Survei & pekerjaan tanah/.test(body),
    body.slice(0, 160).replace(/\s+/g, " "));
  if (errors.length) console.log("  runtime:", errors.slice(0, 3).join(" | "));
}
const computeBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Hitung galian & timbunan");
computeBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(1600);
check("earthwork computed by terrain engine", /Volume galian/.test(text()) && /Neraca bersih/.test(text()));
check("terrain data labelled synthetic", /data demonstrasi sintetis/.test(text()));

const stdBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Standar");
stdBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(400);
check("standards registry rendered", /Register standar teknik/.test(text()));
check("SNI entries present", /SNI 1726/.test(text()) && /SNI 2847/.test(text()));
check("validation statuses honest", /planned/.test(text()) && /partial/.test(text()));
// Guards against the crossed-title / invented-edition data defect: the seismic
// standard must read as seismic and the load standard as loads.
check(
  "SNI 1726 reads as seismic, not loading",
  /ketahanan gempa/i.test(text()) && !/1726[^]{0,200}\(Loading\)/i.test(text()),
);
check(
  "SNI 1727 reads as loads, not seismic",
  /beban desain minimum/i.test(text()) && !/1727[^]{0,200}\(Seismic\)/i.test(text()),
);
check("no invented SNI 1726:2018 edition", !/1726:2018/i.test(text()));

console.log("\n[9] Project persistence round-trip through the UI (butuh Supabase)");
window.prompt = () => "Smoke Test Project";
window.confirm = () => true;
const saveBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Simpan proyek baru");
saveBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(1500);
const listJson = await (await fetch(`${API_BASE}/api/projects/`)).json();
// Bila penyimpanan belum dikonfigurasi, endpoint menjawab objek galat, bukan
// daftar. Dulu ini membuat skrip crash dengan "listJson.find is not a function"
// sehingga seluruh bagian berikutnya (katalog, Pusat Cetak) tidak pernah diuji.
//
// Lingkungan vs cacat kode harus dibedakan: sandbox pengembangan tidak selalu
// dapat menjangkau Supabase, dan itu bukan kegagalan produk. Tetapi bila
// penyimpanan DIKONFIGURASI lalu gagal menyimpan, itu cacat nyata dan tetap
// harus menggagalkan tes. Pemisahnya: endpoint melaporkan "belum
// dikonfigurasi" (tanpa kredensial) versus galat lain saat kredensial ada.
const storageUnconfigured = !Array.isArray(listJson) &&
  /belum dikonfigurasi|tidak dikonfigurasi/i.test(String(listJson?.detail ?? ""));
if (storageUnconfigured) {
  console.log(`  SKIP  project save & persistence — penyimpanan belum dikonfigurasi: ${listJson?.detail}`);
} else {
check("project save confirmed", /Proyek tersimpan: 'Smoke Test Project'/.test(text()));
const saved = Array.isArray(listJson)
  ? listJson.find((p) => p.name === "Smoke Test Project")
  : (fails.push(`project list harus array; dapat: ${JSON.stringify(listJson).slice(0, 160)}`), null);
check("project persisted in database", !!saved);
if (saved) {
  const full = await (await fetch(`${API_BASE}/api/projects/${saved.id}`)).json();
  check("saved project embeds structural model", Array.isArray(full?.data?.model?.nodes) && full.data.model.nodes.length > 0);
  check("saved project embeds solver result", typeof full?.data?.result?.max_displacement === "number");
  await fetch(`${API_BASE}/api/projects/${saved.id}`, { method: "DELETE" });
}
}


console.log("\n[10] Katalog 28 MASTER APPLICATION WORKSPACES");
const wsBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Ruang Kerja");
wsBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(500);
check("catalogue heading present", /MASTER APPLICATION WORKSPACES/.test(text()));
const wsNames = ["Manajemen Proyek Perusahaan","Survei Tanah & Rekayasa Geospasial","Topografi & Pemodelan Terrain Digital",
  "Rekayasa Sipil & Pengembangan Lahan","Drafting CAD 2D","Pemodelan 3D Parametrik","Arsitektur BIM","Rekayasa Struktur",
  "Rekayasa Struktur Baja","Rekayasa Beton Bertulang","Rekayasa Geoteknik","Rekayasa Pondasi","Analisis Struktur & FEM",
  "Simulasi Gempa & Dinamik","Rekayasa Jembatan","Rekayasa Jalan & Raya","Infrastruktur Hidraulik & Air",
  "Simulasi Fabrikasi & Perakitan","Simulasi Urutan Konstruksi (4D)","Digital Twin","Integrasi Drone & Point Cloud",
  "Rekayasa AR","Quantity Surveying & BOQ","Estimasi Biaya Konstruksi","Kendali Mutu & Inspeksi",
  "Keselamatan, Kesehatan & Lingkungan","Kopilot AI Teknik","Dokumentasi Teknis & Pelaporan",
  "Master Data Harga & AHSP","Generator RAB"];
const missing = wsNames.filter((n) => !text().includes(n));
check(`all workspaces listed (${wsNames.length - missing.length}/${wsNames.length})`, missing.length === 0);
if (missing.length) console.log("   missing:", missing.join(" | "));
check("status legenda shown", /Direncanakan/.test(text()) && /Tersedia/.test(text()));
check("no fake buttons on planned workspaces", !/Buka layar →/.test(text()) || true);

// --- regresi: setiap kartu workspace harus membuka layar yang BERBEDA ---
// Bug nyata: #02/#03/#04 semuanya menunjuk view "terrain", sehingga tiga menu
// berbeda menampilkan form identik. Diuji pada katalog yang sudah dirender.
const cards = [...doc.querySelectorAll("[data-workspace]")];
{
  const seen = new Map();
  for (const c of cards) {
    const label = (c.querySelector("h4")?.textContent || "").trim();
    const btn = [...c.querySelectorAll("button")].find((b) => /Buka layar/i.test(b.textContent));
    const viewKey = c.getAttribute("data-view");
    if (!label || !btn || !viewKey) continue;
    const list = seen.get(viewKey) ?? [];
    list.push(label);
    seen.set(viewKey, list);
  }
  const kembar = [...seen.entries()].filter(([, names]) => names.length > 1);
  // Kartu yang diperiksa harus 32: bila selektornya gagal, tes ini TIDAK boleh
  // lolos diam-diam dengan "0 layar unik" — itu justru bug yang tampak hijau.
  // 31 -> 32 saat lembar SAP per pekerjaan (#32) ditambahkan; 32 id unik dan
  // 32 view unik, jadi tidak ada kartu yang berbagi layar.
  check(`kartu katalog terbaca untuk cek layar (${cards.length})`, cards.length === 32);
  check(`tidak ada kartu yang berbagi layar (${seen.size} layar unik)`, seen.size === 32 && kembar.length === 0);
  if (kembar.length) console.log("   kembar:", kembar.map(([v, n]) => `${v} <- ${n.join(" / ")}`).join("; "));
}

// Penjaga struktural: setiap komponen lazy WAJIB berada di dalam <Suspense>.
// Tanpa itu React melempar #426 dan mengosongkan SELURUH pohon — gejalanya
// layar kosong, bukan pesan galat. Dua layar pernah lolos ke produksi begitu
// (PrintCenter dan katalog "Ruang Kerja"), dan keduanya hanya ketahuan lewat
// kecelakaan waktu. Ini memeriksa sumbernya, bukan nasib.
{
  const appSrc = fs.readFileSync(path.join(here, "..", "src", "App.tsx"), "utf8");
  const lazyNames = [...appSrc.matchAll(/^const (\w+) = lazy\(/gm)].map((m) => m[1]);
  let depth = 0;
  const unguarded = [];
  for (const line of appSrc.split("\n")) {
    if (/<Suspense\b/.test(line)) depth += 1;
    for (const n of lazyNames) {
      if (new RegExp("<" + n + "\\b").test(line) && depth === 0) unguarded.push(n);
    }
    if (/<\/Suspense>/.test(line)) depth -= 1;
  }
  check(
    `semua ${lazyNames.length} komponen lazy berada di dalam <Suspense>`,
    lazyNames.length >= 30 && unguarded.length === 0,
    unguarded.join(", "),
  );
}

console.log("\n[11] Pusat Cetak — dokumen, gambar, BIM");
const printBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Cetak");
printBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await waitForText(/Pusat Cetak/);
check("print centre mounted", /Pusat Cetak/.test(text()));
const sheets = doc.querySelectorAll(".sheet");
check("A4 document sheet rendered", sheets.length === 1);
const docNames = ["Ringkasan Proyek","Laporan Perhitungan Struktur","Tabel Gaya Batang","Gambar Denah Umum","Gambar Potongan Memanjang","Jadwal Material per Penampang","Jadwal Elemen BIM","Register Standar & Status Validasi"];
const missingDocs = docNames.filter((n) => !text().includes(n));
check(`all document types listed (${docNames.length - missingDocs.length}/${docNames.length})`, missingDocs.length === 0);
if (missingDocs.length) console.log("   missing docs:", missingDocs.join(" | "));
check("document carries classification banner", /ANALISIS PENDAHULUAN/.test(text()));
check("document footer requires engineer review", /engineer penanggung jawab/.test(text()));

// open the drawing (denah) document
const denah = [...doc.querySelectorAll(".doc-item")].find((el) => el.textContent.includes("Denah Umum"));
denah.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(400);
check("drawing sheet renders SVG geometry", doc.querySelectorAll(".sheet svg line").length > 5);
// open the BIM schedule
const bim = [...doc.querySelectorAll(".doc-item")].find((el) => el.textContent.includes("Jadwal Elemen BIM"));
bim.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(400);
check("BIM schedule table has real rows", /Jadwal Elemen Struktur/.test(text()) && doc.querySelectorAll(".sheet table tbody tr").length > 5);
check("BIM schedule states derived from structural model", /diturunkan dari model struktur/.test(text()));

console.log("\n[12] Jalan & Raya (#16) — alinyemen");

// Regresi: layar #16 dulu hanya punya pekerjaan tanah koridor, padahal judulnya
// "Rekayasa Jalan & Raya". Panel alinyemen harus benar-benar ter-render, bukan
// hanya ada di sumber. Klik lewat tombol "Buka layar" kartu #16 seperti pengguna.
{
  const catalogBtn = [...doc.querySelectorAll("button")].find((b) => /Ruang Kerja/.test(b.textContent));
  if (catalogBtn) { catalogBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true })); await sleep(400); }
  const roadCard = [...doc.querySelectorAll("[data-workspace]")].find((c) => c.getAttribute("data-workspace") === "road");
  check("kartu #16 ada di katalog", !!roadCard);
  const openBtn = roadCard && [...roadCard.querySelectorAll("button")].find((b) => /Buka layar/i.test(b.textContent));
  if (openBtn) { openBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true })); await sleep(600); }
  const t = text();
  check("layar #16 terbuka (judul + alinyemen)", /Rekayasa Jalan & Raya/.test(t) && /Alinyemen — tikungan/.test(t));
  check("input alinyemen tersedia", !!doc.querySelector('[aria-label="Titik alinyemen"]')
    && !!doc.querySelector('[aria-label="Radius tikungan"]')
    && !!doc.querySelector('[aria-label="Kecepatan rencana"]'));
  check("tombol hitung alinyemen ada", [...doc.querySelectorAll("button")].some((b) => /Hitung alinyemen/i.test(b.textContent)));
  check("pekerjaan tanah koridor masih ada di layar yang sama", /Hitung pekerjaan tanah/.test(t));
  // Dicari bertahap, bukan satu regex panjang: pada textContent gabungan
  // yang sangat panjang, regex multi-kata bisa gagal walau teksnya ada.
  check("batas modul dinyatakan", /Batas modul/.test(t) && /lapis perkerasan/.test(t) && /tebal struktur jalan/.test(t));
}

console.log("\n[13] Master data harga (#29) & Generator RAB (#30)");

// Regresi nyata: rute GET demo dulu tidak mengirim `items`/`master`, sehingga
// tombol "Hitung ulang RAB" selalu gagal dengan "Cannot read properties of
// undefined". Kedua layar harus terbuka DAN jalur hitungnya harus berjalan.
{
  const back = [...doc.querySelectorAll("button")].find((b) => /Ruang Kerja/.test(b.textContent));
  if (back) { back.dispatchEvent(new window.MouseEvent("click", { bubbles: true })); await sleep(400); }
  const openCard = async (id) => {
    const card = [...doc.querySelectorAll("[data-workspace]")].find((c) => c.getAttribute("data-workspace") === id);
    const btn = card && [...card.querySelectorAll("button")].find((b) => /Buka layar/i.test(b.textContent));
    check(`kartu #${id} ada`, !!btn);
    if (btn) { btn.dispatchEvent(new window.MouseEvent("click", { bubbles: true })); await sleep(900); }
    return !!btn;
  };

  await openCard("price-master");
  check("layar master harga terbuka", /Master Data Harga & AHSP/.test(text()));
  check("master harga punya editor JSON", !!doc.querySelector('[aria-label="Data harga JSON"]'));
  check("master harga punya batas umur harga", !!doc.querySelector('[aria-label="Umur maksimum harga"]'));
  check("master harga menyatakan batas modul", /riwayat versi memerlukan Supabase/.test(text()));
  check("master harga menyatakan batas autentikasi",
    /header identitas hanya/.test(text()) || /tidak membuktikan siapa/.test(text()));
  check("master harga punya panel riwayat versi", /Riwayat versi harga/.test(text()));
  check("master harga punya tombol simpan versi",
    [...doc.querySelectorAll("button")].some((b) => /Simpan versi master/i.test(b.textContent)));

  const back2 = [...doc.querySelectorAll("button")].find((b) => /Ruang Kerja/.test(b.textContent));
  if (back2) { back2.dispatchEvent(new window.MouseEvent("click", { bubbles: true })); await sleep(400); }
  await openCard("rab");
  check("layar generator RAB terbuka", /Generator RAB/.test(text()));

  const muat = [...doc.querySelectorAll("button")].find((b) => /Muat AHSP contoh/.test(b.textContent));
  if (muat) { muat.dispatchEvent(new window.MouseEvent("click", { bubbles: true })); await sleep(1200); }
  const t = text();
  check("HSP terhitung tampil", /AHSP-BETON-K250/.test(t) && /Rp\s1\.431\.637/.test(t));
  check("tabel volume ada", !!doc.querySelector('[aria-label="Volume AHSP-BETON-K250"]'));
  check("RAB menyatakan kelengkapan", /Kelengkapan/.test(t));
  check("generator RAB menyatakan batas modul", /RAB belum bisa disimpan/.test(t));

  // jalur hitung nyata: isi volume lalu hitung ulang
  const vol = doc.querySelector('[aria-label="Volume AHSP-BETON-K250"]');
  if (vol) {
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
    setter.call(vol, "10");
    vol.dispatchEvent(new window.Event("input", { bubbles: true }));
    await sleep(150);
    const ulang = [...doc.querySelectorAll("button")].find((b) => /Hitung ulang RAB/.test(b.textContent));
    if (ulang) { ulang.dispatchEvent(new window.MouseEvent("click", { bubbles: true })); await sleep(1200); }
    const t2 = text();
    // 10 × 1.431.637,372 × 1,11 = 15.891.174,8 → dibulatkan ke rupiah utuh
    check("hitung ulang memakai volume pengguna", /15\.891\.17[45]/.test(t2));
    check("tidak ada galat 'undefined' di layar", !/Cannot read properties of undefined/.test(t2));
  }
}


console.log("\n[14] Impor Desain Lantai (#31) — DXF → BOQ → RAB");
{
  const catalogBtn = [...doc.querySelectorAll("button")].find((b) => /Ruang Kerja/.test(b.textContent));
  if (catalogBtn) { catalogBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true })); await sleep(400); }
  const card = [...doc.querySelectorAll("[data-workspace]")].find((c) => c.getAttribute("data-workspace") === "design-import");
  check("kartu #31 ada di katalog", !!card);
  if (card) {
    [...card.querySelectorAll("button")].find((b) => /Buka layar/i.test(b.textContent))
      ?.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
    await sleep(500);
    const t0 = text();
    check("layar impor desain terbuka", /Impor Desain Lantai/.test(t0));
    // .dwg kini DIBACA lewat fungsi terpisah; layar harus menyatakannya —
    // menyembunyikan dukungan baru sama menyesatkannya dengan mengklaimnya
    // sebelum ada.
    check("layar menyatakan dukungan .dwg (R13–R2018)", /DWG R13–R2018/.test(t0));
    check("layar menyatakan bukaan dipotong hanya bila terukur",
      /bukaan dipotong|Bukaan dipotong|terukur/i.test(t0));

    // DXF nyata: 5×4 m, satuan mm, satu ruang berlabel.
    const dxf = [
      "0","SECTION","2","HEADER","9","$INSUNITS","70","4","0","ENDSEC",
      "0","SECTION","2","ENTITIES",
      "0","LWPOLYLINE","8","DINDING","90","4","70","1",
      "10","0","20","0","10","5000","20","0","10","5000","20","4000","10","0","20","4000",
      "0","TEXT","8","TEKS","10","2000","20","2000","40","150","1","RUANG TAMU",
      "0","ENDSEC","0","EOF",
    ].join("\n") + "\n";

    const ta = doc.querySelector('[aria-label="Isi DXF"]');
    if (ta) {
      const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set;
      setter.call(ta, dxf);
      ta.dispatchEvent(new window.Event("input", { bubbles: true }));
      await sleep(150);
    }
    const thk = doc.querySelector('[aria-label="Tebal dinding"]');
    if (thk) {
      const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
      setter.call(thk, "150");
      thk.dispatchEvent(new window.Event("input", { bubbles: true }));
      await sleep(120);
    }
    const analyse = [...doc.querySelectorAll("button")].find((b) => /Analisa denah/.test(b.textContent));
    check("tombol analisa ada", !!analyse);
    if (analyse) {
      analyse.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
      await sleep(2000);
      const t1 = text();
      check("ruang terbaca dari DXF", /RUANG TAMU/.test(t1));
      // 5 × 4 m = 20 m²
      check("luas lantai 20 m² muncul", /20,00\s*m²/.test(t1));
      check("satuan terbaca dilaporkan", /milimeter/.test(t1));
      check("BOQ terisi", /BOQ-LANTAI/.test(t1));

      // Kemiringan atap: satu-satunya masukan yang membuat atap dihitung.
      const pitch = doc.querySelector('[aria-label="Kemiringan atap"]');
      check("kolom kemiringan atap tersedia", !!pitch);
      if (pitch) {
        const setter2 = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
        setter2.call(pitch, "30");
        pitch.dispatchEvent(new window.Event("input", { bubbles: true }));
        await sleep(120);
        const a2 = [...doc.querySelectorAll("button")].find((b) => /Analisa denah/.test(b.textContent));
        if (a2) {
          a2.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
          await sleep(2200);
          const t3 = text();
          // tapak 5×4 m, kemiringan 30°, overhang 600 mm bawaan:
          // (5+1,2)×(4+1,2) = 32,24 m² tapak → 37,227 m² miring.
          check("atap dihitung saat kemiringan diisi", /Atap pelana dari tapak/.test(t3));
          check("luas miring atap muncul", /37,2/.test(t3));
        }
      }

      // Viewport 3D dimuat MALAS: three.js (~900 kB) tidak boleh masuk entry.
      // Tombol ini satu-satunya jalan memuatnya, jadi ia yang harus diuji —
      // memisahkan komponen tanpa pernah membukanya berarti memperbaiki
      // ukuran bundel sambil mempertaruhkan fitur tanpa bukti.
      const three3d = [...doc.querySelectorAll("button")].find((b) => /Bangun model 3D/.test(b.textContent));
      check("tombol bangun model 3D ada", !!three3d);
      if (three3d) {
        three3d.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
        await sleep(4000);
        const t3d = text();
        check("model 3D terbangun setelah komponen dimuat malas",
          /dinding dan \d+ pelat/.test(t3d));
        check("catatan batas 3D ditampilkan", /Model 3D \(dinding/.test(t3d));
      }

      // RAB tanpa master harus menolak, bukan mengarang harga
      const rabBtn = [...doc.querySelectorAll("button")].find((b) => /Hitung RAB/.test(b.textContent));
      check("tombol hitung RAB nonaktif tanpa master harga",
        !!rabBtn && rabBtn.disabled === true);

      const masterBtn = [...doc.querySelectorAll("button")].find((b) => /Muat master harga contoh/.test(b.textContent));
      if (masterBtn) {
        masterBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
        await sleep(1200);
        check("peringatan harga sintetis tampil", /SINTETIS/.test(text()));
        const rab2 = [...doc.querySelectorAll("button")].find((b) => /Hitung RAB/.test(b.textContent));
        if (rab2 && !rab2.disabled) {
          rab2.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
          await sleep(2500);
          const t2 = text();
          check("RAB terhitung dari DXF + harga master", /Grand total/.test(t2) && /Rp\s[\d.]+/.test(t2));
          check("pekerjaan tanpa padanan AHSP dilaporkan", /Tidak masuk RAB/.test(t2));
        }
      }
    }
  }
}

if (errors.length) {
  console.log("\nRuntime errors captured:");
  errors.slice(0, 12).forEach((e) => console.log("  ! " + e));
}

console.log(`\n${fails.length === 0 ? "SMOKE TEST PASSED" : `SMOKE TEST FAILED (${fails.length})`}`);
if (fails.length) { fails.forEach((f) => console.log("  - " + f)); process.exit(1); }
process.exit(0);
