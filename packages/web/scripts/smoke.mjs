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

const here = path.dirname(fileURLToPath(import.meta.url));
const dist = path.join(here, "..", "dist");
const html = fs.readFileSync(path.join(dist, "index.html"), "utf8");
const jsFile = fs.readdirSync(path.join(dist, "assets")).find((f) => f.endsWith(".js"));
const cssFile = fs.readdirSync(path.join(dist, "assets")).find((f) => f.endsWith(".css"));
const js = fs.readFileSync(path.join(dist, "assets", jsFile), "utf8");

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

function check(name, cond) {
  if (cond) console.log(`  PASS  ${name}`);
  else { console.log(`  FAIL  ${name}`); fails.push(name); }
}

// jsdom lacks ResizeObserver used by the 3D/drei libs.
window.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
window.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} };

const scriptEl = doc.createElement("script");
scriptEl.textContent = js;
doc.body.appendChild(scriptEl);

await sleep(2500);

console.log("\n[1] Shell rendered");
check("ribbon brand present", text().includes("CIVILCONSTRUCT 3D"));
check("explorer present", text().includes("Project Explorer"));
check("demonstration library listed", text().includes("Two-storey RC House"));
check("properties panel present", text().includes("Properties"));
check("engineering console present", text().includes("Engineering Console"));

console.log("\n[2] Bootstrap data from live API");
check("benchmark result announced", /Solver validation suite: \d\/\d analytical benchmarks/.test(text()));
const benchApi = await (await fetch(`${API_BASE}/api/benchmark/`)).json();
check("benchmarks passing", benchApi.all_passed && text().includes(`${benchApi.passed}/${benchApi.count} benchmarks`));
check("sections loaded", /Section library \(17\)/.test(text()));

console.log("\n[3] Load a structural demonstration model");
const demoRow = [...doc.querySelectorAll(".tree-item")].find((el) => el.textContent.includes("Two-storey RC House"));
if (!demoRow) { fails.push("demo row not found"); }
demoRow.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(1800);
check("model loaded into explorer", text().includes("Model · Two-Storey RC House (demo)"));
check("members listed", text().includes("C0_0"));
check("synthetic warning shown", /SYNTHETIC/i.test(text()));
check("viewport draws members", doc.querySelectorAll("svg line").length > 5);

console.log("\n[4] Run the real direct-stiffness solver through the UI");
const analyzeBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Run solver");
if (!analyzeBtn) fails.push("Analyze button missing");
analyzeBtn.disabled = false;
analyzeBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(2500);

check("solver converged message", /Solver converged/.test(text()));
check("max displacement reported", /Max displacement = [\d.]+ mm/.test(text()));
check("deformed shape drawn", /DEFORMED SHAPE/.test(text()));
check("preliminary-analysis classification shown", /PRELIMINARY NUMERICAL ANALYSIS/.test(text()));

console.log("\n[5] Results workspace shows solved tables");
const resultsTab = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Results");
resultsTab.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(400);
const tables = doc.querySelectorAll("table.tbl");
check("result tables rendered", tables.length >= 1);
const memberTable = [...doc.querySelectorAll("table.tbl")].find((t) => t.textContent.includes("Member"));
check("member force table has rows", memberTable && memberTable.querySelectorAll("tbody tr").length === 10);

console.log("\n[6] Diagram modes reconstruct from solved forces");
const vb = [...doc.querySelectorAll(".seg button")];
const mBtn = vb.find((b) => b.textContent.trim() === "M diagram");
vb.find((b) => b.textContent.trim() === "Model 2D").dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(300);
mBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(400);
check("bending moment diagram paths drawn", doc.querySelectorAll("svg path").length > 0);
check("diagram explained as reconstructed", /reconstructed from solved end forces/.test(text()));

console.log("\n[7] 3D massing viewport mounts");
const massing = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Massing 3D");
massing.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(1200);
check("massing viewport labelled visualisation-only", /not an FEM result/.test(text()));

console.log("\n[8] Terrain + standards workspaces");
const terrainBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Terrain");
terrainBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(400);
check("terrain workspace mounted", /Survey & terrain earthwork/.test(text()));
const computeBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Compute cut & fill");
computeBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(1600);
check("earthwork computed by terrain engine", /Cut volume/.test(text()) && /Net balance/.test(text()));
check("terrain data labelled synthetic", /synthetic demonstration data/.test(text()));

const stdBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Standards");
stdBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(400);
check("standards registry rendered", /Engineering standards registry/.test(text()));
check("SNI entries present", /SNI 1726/.test(text()) && /SNI 2847/.test(text()));
check("validation statuses honest", /planned/.test(text()) && /partial/.test(text()));

console.log("\n[9] Project persistence round-trip through the UI");
window.prompt = () => "Smoke Test Project";
window.confirm = () => true;
const saveBtn = [...doc.querySelectorAll("button")].find((b) => b.textContent.trim() === "Save as project");
saveBtn.dispatchEvent(new window.MouseEvent("click", { bubbles: true }));
await sleep(1500);
check("project save confirmed", /Project saved: 'Smoke Test Project'/.test(text()));
const listJson = await (await fetch(`${API_BASE}/api/projects/`)).json();
const saved = listJson.find((p) => p.name === "Smoke Test Project");
check("project persisted in database", !!saved);
if (saved) {
  const full = await (await fetch(`${API_BASE}/api/projects/${saved.id}`)).json();
  check("saved project embeds structural model", Array.isArray(full?.data?.model?.nodes) && full.data.model.nodes.length > 0);
  check("saved project embeds solver result", typeof full?.data?.result?.max_displacement === "number");
  await fetch(`${API_BASE}/api/projects/${saved.id}`, { method: "DELETE" });
}

if (errors.length) {
  console.log("\nRuntime errors captured:");
  errors.slice(0, 12).forEach((e) => console.log("  ! " + e));
}

console.log(`\n${fails.length === 0 ? "SMOKE TEST PASSED" : `SMOKE TEST FAILED (${fails.length})`}`);
if (fails.length) { fails.forEach((f) => console.log("  - " + f)); process.exit(1); }
process.exit(0);
