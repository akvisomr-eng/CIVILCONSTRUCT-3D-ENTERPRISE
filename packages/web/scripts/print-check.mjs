/**
 * Verifikasi Pusat Cetak: memastikan lembar A4 berisi dokumen nyata,
 * gambar SVG terbentuk, dan tidak ada tombol UI yang ikut tercetak.
 */
import { JSDOM } from "jsdom";
import fs from "node:fs";
import path from "node:path";
import { buildBundle } from "./bundle-flatten.mjs";
const assetsDir = "dist/assets";
const chunkFiles = fs.readdirSync(assetsDir).filter(f => f.endsWith(".js"));
const dom = new JSDOM('<!doctype html><html><body><div id="root"></div></body></html>', {
  runScripts:"dangerously", pretendToBeVisual:true, url:"http://localhost:5173/",
});
const { window } = dom;
window.HTMLCanvasElement.prototype.getContext = () => null;
window.ResizeObserver = class {observe(){}unobserve(){}disconnect(){}};
window.IntersectionObserver = class {observe(){}unobserve(){}disconnect(){}};
window.fetch = (i,init)=>fetch(String(i).startsWith("http")?String(i):`http://127.0.0.1:8000${i}`,init);
window.scrollTo=()=>{};
const doc = window.document;
const bundle = buildBundle(chunkFiles, (f) => fs.readFileSync(path.join(assetsDir, f), "utf8"));
const s = doc.createElement("script"); s.textContent = bundle.code; doc.head.appendChild(s);
const sleep=(ms)=>new Promise(r=>setTimeout(r,ms));
const text=()=>doc.body.textContent.replace(/\s+/g," ");

await sleep(1600);
// muat model + analisis
[...doc.querySelectorAll(".tree-item")].find(e=>e.textContent.includes("Two-storey RC House")).click();
await sleep(1200);
[...doc.querySelectorAll("button")].find(b=>b.textContent.trim()==="Jalankan solver").click();
await sleep(2200);
// buka pusat cetak
[...doc.querySelectorAll("button")].find(b=>b.textContent.trim()==="Cetak").click();
await sleep(700);

const fails=[];
const check=(n,c)=>{ console.log(`  ${c?"PASS":"FAIL"}  ${n}`); if(!c) fails.push(n); };

console.log("\n[Pemeriksaan lembar cetak]");
const sheet = doc.querySelector(".sheet");
check("lembar A4 ada", !!sheet);
const styles = doc.querySelector("style")?.textContent ?? "";
// ukuran kertas didefinisikan di CSS bundle, bukan di style inline
const css = fs.readFileSync(path.join("dist/assets", fs.readdirSync("dist/assets").find(f=>f.endsWith(".css"))), "utf8");
check("gaya @page A4 terdefinisi", /@page\s*\{[^}]*A4/.test(css));
check("aturan @media print menyembunyikan UI", /@media print/.test(css) && /\.ribbon[^{]*\{[^}]*display:\s*none/.test(css));

console.log("\n[Isi dokumen: Ringkasan Proyek]");
check("judul dokumen", /Ringkasan Proyek/.test(text()));
check("nomor dokumen D-01", /D-01-/.test(text()));
check("identitas model", /Two-Storey RC House/.test(text()));
check("jumlah anggota nyata", /Jumlah anggota/.test(text()));
check("klasifikasi tercantum", /ANALISIS PENDAHULUAN/.test(text()));
check("kewajiban engineer", /engineer penanggung jawab/.test(text()));

console.log("\n[Gambar denah]");
[...doc.querySelectorAll(".doc-item")].find(e=>e.textContent.includes("Denah Umum")).click();
await sleep(500);
const svg = doc.querySelector(".sheet svg");
check("SVG denah dibuat", !!svg);
check("garis anggota tergambar", svg && svg.querySelectorAll("line").length > 5);
check("teks dimensi ada", svg && [...svg.querySelectorAll("text")].some(t=>/ m$/.test(t.textContent)));
check("skala bar ada", svg && /2 m/.test(svg.textContent));

console.log("\n[Jadwal BIM]");
[...doc.querySelectorAll(".doc-item")].find(e=>e.textContent.includes("Jadwal Elemen BIM")).click();
await sleep(500);
const rows = doc.querySelectorAll(".sheet table tbody tr");
check("tabel jadwal berisi baris", rows.length >= 10);
const bodyText = doc.querySelector(".sheet")?.textContent ?? "";
check("kolom massa/volume ada", /Massa|Volume/.test(bodyText));
check("menyatakan diturunkan dari model struktur", /diturunkan dari model struktur/.test(text()));

console.log("\n[Laporan perhitungan]");
[...doc.querySelectorAll(".doc-item")].find(e=>e.textContent.includes("Laporan Perhitungan")).click();
await sleep(500);
check("dasar perhitungan", /Dasar Perhitungan/.test(text()));
check("status konvergensi", /konvergen/i.test(text()));
check("standar desain TIDAK diterapkan", /TIDAK DITERAPKAN/.test(text()));
check("peringatan bukan desain", /BUKAN PEMERIKSAAN DESAIN/.test(text()));

console.log("\n[Register Standar S-01]");
[...doc.querySelectorAll(".doc-item")].find(e=>e.textContent.includes("Register Standar")).click();
await sleep(500);
const stdText = doc.querySelector(".sheet")?.textContent ?? "";
const stdHead = [...doc.querySelectorAll(".sheet table thead th")].map(t=>t.textContent.trim());
check("kolom Judul ada pada register", stdHead.includes("Judul"));
check("SNI 1726 tercatat sebagai standar gempa",
  /Tata cara perencanaan ketahanan gempa/.test(stdText) && !/\(Loading\)/.test(stdText));
check("SNI 1727 tercatat sebagai standar beban",
  /Beban desain minimum/.test(stdText) && !/\(Seismic\)/.test(stdText));
check("SNI 8460 tercatat sebagai geoteknik",
  /Persyaratan perancangan geoteknik/.test(stdText) && !/kuat tekan beton/.test(stdText));
check("tidak ada edisi rekaan 1726:2018", !/1726:2018/.test(stdText));

console.log(fails.length ? `\nPEMERIKSAAN CETAK GAGAL (${fails.length})` : "\nPEMERIKSAAN CETAK LULUS");
process.exit(fails.length ? 1 : 0);
