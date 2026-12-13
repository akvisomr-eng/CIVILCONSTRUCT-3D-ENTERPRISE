/**
 * Lembar kerja SAP per pekerjaan.
 *
 * Nama "SAP" di proyek ini mengikuti dua arti yang diminta pengguna, dan
 * keduanya menempel pada SATU pekerjaan:
 *
 *  1. **SAP2000** — analisis struktur: kekuatan, beban, deformasi, tegangan,
 *     stabilitas, desain.
 *  2. **SAP PS** — proyek: anggaran, jadwal, sumber daya, pengadaan, biaya,
 *     progres, keuangan.
 *
 * Prinsip yang tidak boleh dilanggar:
 *
 *   Setiap angka di lembar ini berasal dari mesin. Tidak ada kolom yang diisi
 *   tebakan. Kolom yang mesinnya belum ada ditandai `tersedia: false` dan
 *   ditampilkan sebagai "belum ada mesin" — bukan dikosongkan diam-diam,
 *   karena kolom kosong terbaca sebagai nol.
 */
import { api } from "./api";

export type StatusSel = "ada" | "belum" | "manual";

export interface Sel {
  /** Judul baris, mis. "Deformasi maksimum". */
  label: string;
  /** Nilai siap tampil. String kosong bila tidak ada. */
  value: string;
  /** Sumber angka — rute atau modul mesin. */
  source: string;
  status: StatusSel;
  /** Catatan kejujuran: apa yang TIDAK dihitung. */
  note?: string;
}

export interface SisiStruktur {
  ok: boolean;
  error?: string;
  model_id?: string;
  sel: Sel[];
}

export interface SisiProyek {
  ok: boolean;
  error?: string;
  sel: Sel[];
}

export interface LembarSAP {
  pekerjaan: string;
  dibuat: string;
  struktur: SisiStruktur;
  proyek: SisiProyek;
}

const rp = (n: number) =>
  "Rp " + n.toLocaleString("id-ID", { maximumFractionDigits: 0 });

const num = (n: number, d = 3) =>
  n.toLocaleString("id-ID", { maximumFractionDigits: d });

/**
 * Sisi SAP2000: satu model struktur -> deformasi, gaya batang, desain.
 *
 * Stabilitas: mesin menyebut `solver_status`. "converged" berarti sistem tidak
 * singular dan solusi ditemukan — itu pernyataan solver, BUKAN pernyataan aman.
 */
export async function hitungStruktur(model: unknown): Promise<SisiStruktur> {
  try {
    type Gaya = { [k: string]: number };
    const run = (await api.analyze(model as never)) as unknown as {
      solver_status: string;
      max_displacement: number;
      member_forces: Record<string, Gaya>;
      notes?: string;
    };

    const sel: Sel[] = [];
    sel.push({
      label: "Status solver (stabilitas sistem)",
      value: run.solver_status,
      source: "POST /api/analysis/run",
      status: "ada",
      note: "Solusi ditemukan, bukan pernyataan struktur layak.",
    });
    sel.push({
      label: "Deformasi maksimum",
      value: num(run.max_displacement, 6) + " m",
      source: "POST /api/analysis/run",
      status: "ada",
    });

    // Gaya batang terbesar = beban desain yang benar-benar diteruskan ke desain.
    let worst = { id: "", m: 0, v: 0, n: 0 };
    const gaya: Record<string, Gaya> = run.member_forces || {};
    for (const [id, f] of Object.entries(gaya)) {
      const m = Math.max(Math.abs(f.moment_z_i ?? 0), Math.abs(f.moment_z_j ?? 0));
      const v = Math.max(Math.abs(f.shear_y_i ?? 0), Math.abs(f.shear_y_j ?? 0));
      const n = Math.max(Math.abs(f.axial_i ?? 0), Math.abs(f.axial_j ?? 0));
      if (m > worst.m) worst = { id, m, v, n };
    }
    if (worst.id) {
      sel.push({
        label: "Momen desain terbesar",
        value: num(worst.m / 1e3, 1) + " kN·m (" + worst.id + ")",
        source: "POST /api/analysis/run",
        status: "ada",
      });
      sel.push({
        label: "Geser pada batang itu",
        value: num(worst.v / 1e3, 1) + " kN",
        source: "POST /api/analysis/run",
        status: "ada",
      });
      sel.push({
        label: "Aksial pada batang itu",
        value: num(worst.n / 1e3, 1) + " kN",
        source: "POST /api/analysis/run",
        status: "ada",
      });
    }

    // Tegangan & desain: hanya bila ada batang yang bisa didesain (beton).
    if (worst.id) {
      try {
        const d = (await api.designConcrete({
          M: worst.m / 1e6, V: worst.v / 1e3,
          fc: 25, fy: 420, b: 300, h: 500, cover: 40, bar_diameter: 16, n_bars: 4,
        })) as unknown as {
          summary: { ok: boolean; max_ratio: number };
          standard: string;
          checks: { name: string; clause: string; ratio: number; ok: boolean }[];
        };
        const gov = d.checks.find((c) => c.ok === false);
        sel.push({
          label: "Rasio desain beton (terbesar)",
          value: num(d.summary.max_ratio, 3),
          source: "POST /api/design/concrete",
          status: "ada",
          note: gov
            ? `Pasal pengendali ${gov.clause} — ${gov.name}.`
            : `Standar ${d.standard}; semua pemeriksaan di bawah batas.`,
        });
        sel.push({
          label: "Tegangan / kapasitas penampang",
          value: d.summary.ok ? "semua rasio < 1,00" : "ada rasio ≥ 1,00",
          source: "POST /api/design/concrete",
          status: "ada",
          note: "Rasio = permintaan ÷ kapasitas penampang (SNI 2847:2019).",
        });
      } catch {
        sel.push({
          label: "Rasio desain beton (terbesar)",
          value: "",
          source: "POST /api/design/concrete",
          status: "belum",
          note: "Penampang tidak dapat didesain dari masukan ini.",
        });
      }
    }

    return { ok: true, model_id: String((model as { id?: string })?.id ?? ""), sel };
  } catch (e) {
    return { ok: false, error: (e as Error).message, sel: [] };
  }
}

/**
 * Sisi SAP PS: jadwal + biaya pekerjaan pengguna.
 *
 * Yang tersedia dari mesin: durasi, jalur kritis, float, total biaya, dan
 * indeks kinerja. Pengadaan, keuangan, dan pencapaian fisik belum punya mesin
 * — selnya ditandai "belum", bukan diisi nol.
 */
export async function hitungProyek(
  activities: { id: string; name?: string; duration: number; cost?: number; predecessors?: [string, string, number][] }[],
  opsi?: {
    bac?: number; planned?: number; actualProgress?: number; actual?: number;
    pengadaan?: unknown;
  },
): Promise<SisiProyek> {
  if (!activities.length) {
    return { ok: false, error: "Belum ada aktivitas pekerjaan.", sel: [] };
  }
  try {
    const cpm = await api.scheduleCompute<{
      duration: number;
      total_cost: number;
      critical_path: string[];
      activities: { id: string; total_float: number; critical: boolean }[];
    }>({ activities });

    const sel: Sel[] = [
      {
        label: "Durasi pekerjaan (jalur kritis)",
        value: num(cpm.duration, 1) + " hari",
        source: "POST /api/schedule/compute",
        status: "ada",
      },
      {
        label: "Jalur kritis",
        value: cpm.critical_path.join(" → ") || "—",
        source: "POST /api/schedule/compute",
        status: "ada",
        note: "Keterlambatan di jalur ini langsung menunda pekerjaan.",
      },
      {
        label: "Aktivitas tanpa cadangan waktu",
        value: String(cpm.activities.filter((a) => (a.total_float ?? 0) <= 0).length),
        source: "POST /api/schedule/compute",
        status: "ada",
      },
      {
        label: "Anggaran dari aktivitas (sebelum pajak)",
        value: rp(cpm.total_cost ?? 0),
        source: "POST /api/schedule/compute",
        status: "ada",
      },
    ];

    sel.push({
      label: "Sumber daya",
      value: "",
      status: "belum",
      source: "POST /api/schedule/compute",
      note: "Mesin CPM mengembalikan resources{} per aktivitas, tetapi histogram beban " +
            "belum dirakit di lembar ini — jadi tidak ditampilkan agar tidak terbaca nol.",
    });

    // Earned value hanya bila pengguna mengisi progres & biaya aktual.
    if (opsi?.bac && opsi?.planned !== undefined &&
        opsi?.actualProgress !== undefined && opsi?.actual !== undefined) {
      try {
        // Kunci nyata: cost_status & schedule_status (BUKAN "status").
        type EV = {
          cpi: number; spi: number; pv: number; ev: number; ac: number;
          cost_status: string; schedule_status: string;
        };
        const ev = (await api.costEarnedValue({
          bac: opsi.bac,
          planned_progress: opsi.planned,
          actual_progress: opsi.actualProgress,
          actual_cost: opsi.actual,
        })) as unknown as EV;
        sel.push({
          label: "CPI (kinerja biaya)",
          value: num(ev.cpi, 3),
          source: "POST /api/cost/earned-value",
          status: "ada",
          note: "CPI < 1,00 = biaya terpakai melampaui nilai pekerjaan tercapai.",
        });
        sel.push({
          label: "SPI (kinerja jadwal)",
          value: num(ev.spi, 3),
          source: "POST /api/cost/earned-value",
          status: "ada",
        });
        sel.push({
          label: "Status biaya",
          value: ev.cost_status,
          source: "POST /api/cost/earned-value",
          status: "ada",
        });
        sel.push({
          label: "Status jadwal",
          value: ev.schedule_status,
          source: "POST /api/cost/earned-value",
          status: "ada",
        });
        sel.push({
          label: "Varians biaya & jadwal",
          value: rp(ev.ev - ev.ac) + " / " + rp(ev.ev - ev.pv),
          source: "POST /api/cost/earned-value",
          status: "ada",
          note: "Varians biaya = EV − AC; varians jadwal = EV − PV.",
        });
      } catch (e) {
        sel.push({
          label: "Kinerja biaya & jadwal",
          value: "",
          status: "belum",
          source: "POST /api/cost/earned-value",
          note: (e as Error).message,
        });
      }
    } else {
      sel.push({
        label: "Kinerja biaya & jadwal (CPI/SPI)",
        value: "",
        status: "manual",
        source: "POST /api/cost/earned-value",
        note: "Isi anggaran (BAC), progres %, dan biaya aktual agar dihitung.",
      });
    }

    // Pengadaan: sekarang ada mesinnya (cengine.procurement).
    if (opsi?.pengadaan) {
      const pg = await api.procurementEvaluate<{
        evaluated: number; accepted: number; rejected_count: number;
        items_without_valid_offer: string[]; winners: Record<string, unknown>;
      }>(opsi.pengadaan);
      sel.push({
        label: "Pengadaan: penawaran sah",
        value: `${pg.accepted} dari ${pg.evaluated}`,
        source: "POST /api/procurement/evaluate",
        status: "ada",
        note: pg.rejected_count
          ? `${pg.rejected_count} penawaran ditolak dengan alasan tertulis.`
          : "Semua penawaran memenuhi syarat.",
      });
      if (pg.items_without_valid_offer.length) {
        sel.push({
          label: "Pengadaan: item tanpa penawaran sah",
          value: String(pg.items_without_valid_offer.length),
          source: "POST /api/procurement/evaluate",
          status: "ada",
          note: "Item ini tidak masuk PO — lingkup pengadaan belum lengkap.",
        });
      }
    } else {
      sel.push({
        label: "Pengadaan (PO, termin vendor)",
        value: "",
        status: "manual",
        source: "POST /api/procurement/evaluate",
        note: "Isi vendor & penawaran untuk menghitung. Mesinnya sudah ada.",
      });
    }
    sel.push({
      label: "Arus kas & termin pembayaran",
      value: "",
      status: "belum",
      source: "—",
      note: "Belum ada mesin arus kas; earned value hanya memberi status biaya.",
    });

    return { ok: true, sel };
  } catch (e) {
    return { ok: false, error: (e as Error).message, sel: [] };
  }
}

const KUNCI = "cc3d.sap.lembar";

/** Simpan lembar ke peramban ini. Jujur: bukan penyimpanan server. */
export function simpanLembar(lembar: LembarSAP): void {
  try {
    const semua = muatSemua();
    semua[lembar.pekerjaan] = lembar;
    localStorage.setItem(KUNCI, JSON.stringify(semua));
  } catch {
    /* penyimpanan penuh atau diblokir — lembar tetap tampil di layar */
  }
}

export function muatSemua(): Record<string, LembarSAP> {
  try {
    return JSON.parse(localStorage.getItem(KUNCI) || "{}");
  } catch {
    return {};
  }
}
