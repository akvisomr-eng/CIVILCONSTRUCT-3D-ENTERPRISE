/**
 * Lembar Kerja SAP per Pekerjaan (#30).
 *
 * Satu pekerjaan, dua sisi:
 *
 *   SAP2000  — struktur: stabilitas solver, deformasi, gaya batang, rasio desain.
 *   SAP PS   — proyek: durasi, jalur kritis, anggaran, CPI/SPI.
 *
 * Yang tidak punya mesin (pengadaan, arus kas, histogram sumber daya) ditandai
 * "belum ada mesin", bukan dikosongkan. Kolom kosong terbaca sebagai nol oleh
 * pembaca laporan — itu lebih berbahaya daripada mengaku belum ada.
 */
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import {
  hitungProyek, hitungStruktur, muatSemua, simpanLembar,
  type LembarSAP, type Sel, type SisiProyek, type SisiStruktur,
} from "../lib/sap";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
  model?: unknown;
}

interface Baris {
  id: string;
  duration: number;
  cost: number;
}

const CONTOH: Baris[] = [
  { id: "A", duration: 10, cost: 450_000_000 },
  { id: "B", duration: 20, cost: 1_250_000_000 },
  { id: "C", duration: 8, cost: 300_000_000 },
];

function Tabel({ sisi, judul, warna }: { sisi: Sel[]; judul: string; warna: string }) {
  return (
    <div className="card" style={{ padding: 12, borderTop: `3px solid ${warna}` }}>
      <h4 style={{ margin: "0 0 8px", fontSize: 13 }}>{judul}</h4>
      <table className="table small" style={{ width: "100%" }}>
        <tbody>
          {sisi.map((s, i) => (
            <tr key={i}>
              <td style={{ width: "34%" }}>{s.label}</td>
              <td className="mono" style={{ width: "26%" }}>
                {s.status === "ada" ? <b>{s.value}</b>
                  : s.status === "manual" ? <span className="muted">perlu isian</span>
                  : <span style={{ color: "var(--warn)" }}>belum ada mesin</span>}
              </td>
              <td className="small muted">
                {s.note || s.source}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function SapWorkspace({ log, model }: Props) {
  const [pekerjaan, setPekerjaan] = useState("Pekerjaan Struktur Lantai 1");
  const [baris, setBaris] = useState<Baris[]>(CONTOH);
  const [bac, setBac] = useState(2_000_000_000);
  const [planned, setPlanned] = useState(50);
  const [actualProgress, setActualProgress] = useState(45);
  const [actual, setActual] = useState(1_050_000_000);
  const [struktur, setStruktur] = useState<SisiStruktur | null>(null);
  const [proyek, setProyek] = useState<SisiProyek | null>(null);
  const [busy, setBusy] = useState(false);
  const [arsip, setArsip] = useState<Record<string, LembarSAP>>({});

  useEffect(() => { setArsip(muatSemua()); }, []);

  const ubah = (i: number, k: keyof Baris, v: string) => {
    setBaris((b) => b.map((r, j) =>
      j === i ? { ...r, [k]: k === "id" ? v : Number(v) } : r));
  };

  const jalankan = async () => {
    setBusy(true);
    try {
      const m = model ?? await api.demo("two_story_rc_house");
      if (!model) log("warn", "Belum ada model terbuka — sisi struktur memakai model contoh rumah 2 lantai.");
      const [s, p] = await Promise.all([
        hitungStruktur(m),
        hitungProyek(
          baris.map((b) => ({ id: b.id, name: b.id, duration: b.duration, cost: b.cost })),
          { bac, planned, actualProgress, actual },
        ),
      ]);
      setStruktur(s); setProyek(p);
      const lembar: LembarSAP = {
        pekerjaan, dibuat: new Date().toISOString(),
        struktur: s, proyek: p,
      };
      simpanLembar(lembar);
      setArsip(muatSemua());
      if (s.ok && p.ok) log("ok", `Lembar SAP "${pekerjaan}" tersusun dari kedua sisi mesin.`);
      else log("warn", "Lembar tersusun sebagian — lihat sel yang ditandai.");
    } catch (e) {
      log("err", `Lembar SAP gagal: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const totalBiaya = baris.reduce((s, b) => s + (b.cost || 0), 0);

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Lembar Kerja SAP per Pekerjaan</h3>
        <span className="badge info">SAP2000 · SAP PS</span>
        <span className={`badge ${model ? "ok" : "warn"}`}>
          {model ? "model aktif" : "belum ada model"}
        </span>
      </div>

      <div className="note small" style={{ marginBottom: 12 }}>
        <b>Dua sisi, satu pekerjaan.</b> Sisi kiri menganalisis struktur
        (kekuatan, beban, deformasi, tegangan, stabilitas, desain). Sisi kanan
        mengelola anggaran, jadwal, biaya, dan progres. Setiap angka berasal dari
        mesin; yang belum ada mesinnya ditandai <i>belum ada mesin</i>.
      </div>

      <label className="field" style={{ marginBottom: 10 }}>
        <span>Nama pekerjaan</span>
        <input value={pekerjaan} aria-label="nama pekerjaan"
          onChange={(e) => setPekerjaan(e.target.value)} />
      </label>

      <h4 style={{ fontSize: 12, margin: "10px 0 6px" }}>Aktivitas pekerjaan (dasar SAP PS)</h4>
      <table className="table small" style={{ marginBottom: 6 }}>
        <thead><tr><th>ID</th><th>Durasi (hari)</th><th>Biaya (Rp)</th></tr></thead>
        <tbody>
          {baris.map((b, i) => (
            <tr key={i}>
              <td><input value={b.id} aria-label={`id ${i}`} style={{ width: 60 }}
                onChange={(e) => ubah(i, "id", e.target.value)} /></td>
              <td><input type="number" value={b.duration} aria-label={`durasi ${i}`} style={{ width: 80 }}
                onChange={(e) => ubah(i, "duration", e.target.value)} /></td>
              <td><input type="number" value={b.cost} aria-label={`biaya ${i}`} style={{ width: 150 }}
                onChange={(e) => ubah(i, "cost", e.target.value)} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="small muted" style={{ marginBottom: 10 }}>
        Jumlah biaya aktivitas: <b>Rp {totalBiaya.toLocaleString("id-ID")}</b>
        {" "}· <button className="btn small" onClick={() => setBaris([...baris, { id: `D`, duration: 5, cost: 100_000_000 }])}>Tambah baris</button>
        <div style={{ marginTop: 4 }}>
          {totalBiaya !== bac && (
            <span style={{ color: "var(--warn)" }}>
              Jumlah biaya aktivitas berbeda Rp{" "}
              {Math.abs(totalBiaya - bac).toLocaleString("id-ID")} dari anggaran (BAC).
              {" "}Keduanya boleh berbeda — anggaran memuat cadangan & pekerjaan di luar daftar ini.
            </span>
          )}
        </div>
      </div>

      <h4 style={{ fontSize: 12, margin: "10px 0 6px" }}>Kinerja biaya (SAP PS)</h4>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: 8, marginBottom: 12 }}>
        <label className="field" style={{ margin: 0 }}><span>Anggaran (BAC, Rp)</span>
          <input type="number" value={bac} aria-label="bac" onChange={(e) => setBac(Number(e.target.value))} /></label>
        <label className="field" style={{ margin: 0 }}><span>Rencana progres (%)</span>
          <input type="number" value={planned} aria-label="rencana progres" onChange={(e) => setPlanned(Number(e.target.value))} /></label>
        <label className="field" style={{ margin: 0 }}><span>Capaian progres (%)</span>
          <input type="number" value={actualProgress} aria-label="capaian progres" onChange={(e) => setActualProgress(Number(e.target.value))} /></label>
        <label className="field" style={{ margin: 0 }}><span>Biaya aktual (Rp)</span>
          <input type="number" value={actual} aria-label="biaya aktual" onChange={(e) => setActual(Number(e.target.value))} /></label>
      </div>

      <div className="row wrap" style={{ gap: 8, marginBottom: 14 }}>
        <button className="btn primary" onClick={jalankan} disabled={busy}>
          {busy ? "Menyusun…" : "Susun lembar SAP"}
        </button>
        <button className="btn" onClick={() => window.print()}>Cetak lembar</button>
      </div>

      {struktur && proyek && (
        <div className="print-area">
          <div className="print-only" style={{ marginBottom: 12 }}>
            <h2 style={{ fontSize: 16, margin: "0 0 4px" }}>Lembar Kerja SAP — {pekerjaan}</h2>
            <div className="small muted">Disusun {new Date().toISOString().slice(0, 10)} · angka berasal dari mesin deterministik</div>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 12 }}>
            <div>
              <Tabel sisi={struktur.sel} judul="SAP2000 — Struktur" warna="var(--accent)" />
              {!struktur.ok && <div className="note small" style={{ color: "var(--bad)" }}>{struktur.error}</div>}
            </div>
            <div>
              <Tabel sisi={proyek.sel} judul="SAP PS — Proyek" warna="var(--ok)" />
              {!proyek.ok && <div className="note small" style={{ color: "var(--bad)" }}>{proyek.error}</div>}
            </div>
          </div>

          <p className="small muted" style={{ marginTop: 10 }}>
            Lembar ini menyusun angka, bukan menyimpulkan kelayakan. Kesimpulan
            akhir tetap pada insinyur penanggung jawab.
          </p>
        </div>
      )}

      {Object.keys(arsip).length > 0 && (
        <div style={{ marginTop: 16 }}>
          <h4 style={{ fontSize: 12, margin: "0 0 6px" }}>Lembar tersimpan di peramban ini</h4>
          <div className="small muted" style={{ marginBottom: 6 }}>
            Disimpan lokal (bukan server). Berguna untuk menyusun ulang cepat.
          </div>
          <div className="row wrap" style={{ gap: 6 }}>
            {Object.values(arsip).map((l) => (
              <button key={l.pekerjaan} className="btn small"
                onClick={() => { setPekerjaan(l.pekerjaan); setStruktur(l.struktur); setProyek(l.proyek); }}>
                {l.pekerjaan} · {l.dibuat.slice(0, 10)}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
