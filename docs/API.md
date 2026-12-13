# API reference

Base URL: `http://localhost:8000` · interactive docs: `/docs` (OpenAPI).
The built web client is served from `/` by the same process.

All responses are JSON. Errors use FastAPI's `{"detail": "..."}` shape.
Units throughout: **m, N, Pa, kg/m³**.

---

## Analysis

### `POST /api/analysis/run`
Run the direct stiffness solver on a structural model.

```json
{
  "model": { "id": "...", "dimension": "2D", "nodes": [...], "members": [...],
             "materials": [...], "sections": [...],
             "nodal_loads": [], "member_loads": [] },
  "case": "default",
  "include_self_weight": false,
  "modal": false,
  "num_modes": 4
}
```

Response adds `traceability` to the normal result payload:

```json
{
  "method": "direct stiffness (2D frame/truss, consistent mass)",
  "dimension": "2D", "solver_status": "converged", "dof_count": 18,
  "displacements": { "N1_0": [ux, uy, rz] },
  "reactions":     { "N0_0": [rx, ry, mz] },
  "member_forces": { "C0_0": { "axial_i":..., "shear_y_i":..., "moment_z_i":..., "length": 3.0 } },
  "max_displacement": 0.000325,
  "frequencies_hz": [], "mode_shapes": {},
  "modal": { ... same shape ... },          // only when modal=true
  "traceability": { "method": "...", "solver_status": "converged",
                    "warning": null, "note": "...not a code design check..." }
}
```

### Demo models
| Endpoint | Purpose |
|---|---|
| `GET /api/demo/` | list demos (`id, title, domain, runnable, dimension, synthetic`) |
| `GET /api/demo/{id}` | full model **or** terrain/geotech result dict |
| `POST /api/demo/{id}/analyze` | build + solve a structural demo, returns `model` and `meta` |

---

## Sections

- `GET /api/sections/library` → 17 steel profiles with `A, Iz, Iy, J, Sz, Sy, rz, ry, weight`.
- `POST /api/sections/compute` → properties from dimensions:
  `{"shape":"I","d":400,"bf":200,"tw":10,"tf":15}` → same fields (mm units).

All computed profiles are returned with `verified: false` until checked against a
licensed standard table.

---

## Terrain

### `POST /api/terrain/earthwork`
```json
{ "existing": {"x0":0,"y0":0,"dx":10,"dy":10,"z":[[...]]},
  "design":   {"x0":0,"y0":0,"dx":10,"dy":10,"z":[[...]]} }
```
→ `{ earthwork: {cut, fill, net, cell_area}, existing_stats, design_stats, note }`
(averaging method; grids must align).

### `POST /api/terrain/contour`
`{"grid": {...}, "level": 12.5}` → `{ level, segments: [[x1,y1,x2,y2], ...], count }`

---

## Standards

- `GET /api/standards/` → registry entries with `code, edition, effective_date,
  domain, modules[], reference_clauses, validation_status, notes`.
- `GET /api/standards/active?codes=SNI 1726,SNI 2847` → selected entries.
  **Nothing is active unless explicitly requested.**

---

## Validation

`GET /api/benchmark/` → `{ all_passed, count, passed, results:[{name, computed,
expected, rel_error, tolerance, passed, detail}] }`. Runs the live analytical
benchmark suite against the current engine.

---

## Projects

| Method | Path | Body / notes |
|---|---|---|
| `GET` | `/api/projects/?owner=demo` | latest version per project name |
| `POST` | `/api/projects/` | `{name, dimension, data}` → summary |
| `GET` | `/api/projects/{id}` | summary + `data` |
| `PUT` | `/api/projects/{id}` | `{name?, data}` — overwrite |
| `POST` | `/api/projects/{id}/version` | `{name, dimension, data}` → new row, `version+1`, `parent_id` set |
| `DELETE` | `/api/projects/{id}` | `{deleted: id}` |

A saved project's `data` is `{ "model": <structural model>, "demoId": <id|null>,
"result": <analysis result|null> }`, so a model can be reopened and re-analysed
without re-entering geometry.

---

## Health

`GET /api/health` → `{"status":"ok"}`.

---

## Desain sesuai standar

Semua rute desain menerima JSON dan mengembalikan objek dengan `checks[]`
(tiap entri: `name`, `clause`, `demand`, `capacity`, `unit`, `ratio`, `ok`),
`summary` (`ok`, `governing`, `max_ratio`), dan `notes[]` yang menyatakan
batasan. Field yang tidak dikenal **ditolak 400**, bukan diabaikan — salah
ketik tidak boleh lolos diam-diam.

Satuan: baja N dan N·mm; beton N dan N·mm; geoteknik kN, m, kPa.

### `POST /api/design/steel`
SNI 1729:2020 D2 (tarik), E3 (tekan), F2 (lentur), G2 (geser).

```json
{"Fy":250,"Fu":400,"Ag":5000,"Sx":1e6,"Zx":1.2e6,"Iy":2e7,
 "ry":50,"r":60,"Lc":3000,"Lb":2000,"Aw":4000,"h":400,"tw":10,
 "P":200000,"M":50000000,"V":100000}
```

### `POST /api/design/concrete`
SNI 2847:2019 22.2 (lentur) dan 22.5 (geser).

**Satuan:** kirim `M` dalam **kN·m** dan `V` dalam **kN**; rute mengonversi ke
N·mm/N yang dipakai mesin, dan mengembalikan `input_units`/`engine_units` supaya
pemanggil tidak perlu menebak. Dulu konversi ini tidak ada: `M=120` dibaca
mesin sebagai 120 N·mm, rasio lentur tampak 0,00000069 alih-alih 0,694, dan
penampang yang sebenarnya tidak memadai dilaporkan lolos. Selisihnya 10^6.
Layar **tidak** boleh mengalikan sendiri — satu tempat, satu kebenaran.

```json
{"fc":30,"fy":420,"b":300,"h":500,"cover":40,"bar_diameter":19,
 "n_bars":3,"M":100000000,"V":80000,"stirrup_area":157,"stirrup_spacing":150}
```

Penampang over-reinforced atau transisi mengembalikan `warnings[]` — hasilnya
tidak disajikan seolah aman.

### Pengadaan (`/api/procurement/*`)

| Rute | Guna |
|---|---|
| `POST /api/procurement/evaluate` | saring penawaran, pilih pemenang per item |
| `POST /api/procurement/po` | susun PO dari baris pemenang |
| `POST /api/procurement/reconcile` | penerimaan vs pesanan |
| `POST /api/procurement/payment` | termin pembayaran (wajib 100%) |
| `POST /api/procurement/cashflow` | komitmen vs realisasi per bulan |

**Aturan yang menentukan uang perusahaan.** Pemenang adalah harga terendah
**di antara penawaran yang memenuhi syarat** — bukan harga terendah
keseluruhan. Penawaran ditolak, dengan alasan tertulis, bila: vendor tidak
terdaftar atau belum diverifikasi (`registered` kosong), `valid_until` kosong
atau lebih awal dari `as_of`, atau qty penawaran kurang dari `required`.
Karena itu penawaran yang paling murah bisa kalah, dan alasannya harus bisa
ditunjukkan ke auditor.

**Tanggal wajib `YYYY-MM-DD`.** `12-12-2026` ditolak sebagai ambigu: tanpa
pemeriksaan tahun 4 digit, urutan tanggal bisa dibaca terbalik dan membuat
penawaran yang masih berlaku dianggap kedaluwarsa. Bulan/hari juga diperiksa
rentangnya.

**Termin wajib berjumlah tepat 100%.** Selisih pembulatan rupiah dilaporkan
sebagai `rounding_residual`, tidak dihapus diam-diam. Penerimaan yang kurang
menghasilkan `complete: false` dan `outstanding` — PO tidak dianggap selesai.

### `POST /api/design/punching`
SNI 2847:2019 22.6. `{"fc":30,"d":200,"b1":400,"b2":400,"demand":500000}`

### `POST /api/geotech/bearing`
Daya dukung Terzaghi. `{"c":10,"phi_deg":30,"gamma":18,"B":2,"Df":1.5,
"shape":"strip","factor_of_safety":3}`

### `POST /api/geotech/settlement`
Penurunan elastis. `{"q":200,"B":2,"Es":20000,"nu":0.3,"shape":"square"}`

### `POST /api/geotech/slope`
Stabilitas lereng tak hingga. `{"beta_deg":30,"phi_deg":35,"c":0,"gamma":18}`

### `POST /api/geotech/lateral`
Tekanan tanah Rankine. `{"phi_deg":30,"gamma":18,"H":4,"surcharge":10}`

### `POST /api/geotech/pile`
Kapasitas tiang tunggal. `{"diameter":0.4,"length":10,"skin_friction":30,
"end_bearing":500}`

Tahanan satuan adalah **input pengguna**, bukan hasil korelasi SPT/CPT.

---

## Hidraulika

Satuan: m, m³/s, m/s. `shape` ∈ `rect`, `trap`, `tri`, `circle`.

- `POST /api/hydraulics/capacity` — `{shape,n,slope,depth,b|z|diameter}`
- `POST /api/hydraulics/normal-depth` — `{shape,Q,n,slope,...}`
- `POST /api/hydraulics/critical-depth` — `{shape,Q,...}`
- `POST /api/hydraulics/culvert` — `{diameter,length,inlet_invert,outlet_invert,headwater}`
  mengembalikan `Q_inlet`, `Q_outlet`, dan `governing`
- `POST /api/hydraulics/runoff` — `{C,intensity_mm_h,area_ha}`
- `POST /api/hydraulics/detention` — `{inflow_peak,outflow_peak,duration_h,shape}`
- `POST /api/hydraulics/tc` — `{length_km,slope}` → `tc_hours`, `tc_minutes`

---

## BIM

Satuan: mm. Semua rute di bawah melayani model demonstrasi **SINTETIS**
(`demo_house`, 3 level, 10 dinding, 4 pintu, 10 jendela).

- `GET /api/bim/demo` — entitas ber-atribut (`ifc_class`, `net_area`, `volume`, `openings`)
- `GET /api/bim/demo/takeoff` — jadwal material per level & per material
- `GET /api/bim/demo/plan?level=Lantai%201&cut_height=1000` — denah potong
- `GET /api/bim/demo/section?axis=y&position=4000` — potongan vertikal
- `GET /api/bim/demo/clash?tolerance=20` — `tembus` vs `berdekatan`; sambungan tidak dilaporkan
- `GET /api/bim/demo/ifc` — pemetaan kelas IFC4. **Bukan** berkas `.ifc`.

---

## CAD 2D

Satuan: mm, sudut derajat.

- `GET /api/cad2d/demo` — entitas, layer, `bbox`, `total_length`
- `GET /api/cad2d/demo/plan` — denah contoh + dimensi terukur
- `POST /api/cad2d/offset` — `{"start":[x,y],"end":[x,y],"distance":20,"side":"left"}`
- `POST /api/cad2d/fillet` — `{"a1":[...],"a2":[...],"b1":[...],"b2":[...],"radius":20}`
  mengembalikan `centre`, `tangent_a`, `tangent_b`, `arc`. Garis sejajar
  mengembalikan `{"ok": false, "reason": ...}`, bukan galat 500.
- `POST /api/cad2d/trim` — `{"start":[...],"end":[...],"cut_a":[...],"cut_b":null}`

---

## Manajemen proyek perusahaan (EPM)

Identitas dikirim lewat header:

```
X-User-Id: rina
X-Organization-Id: org-A
X-Role: engineer
```

Peran: `viewer`, `engineer`, `admin`, `owner`. **Deny by default** — izin di
luar daftar selalu ditolak, dan peran tak dikenal tidak diperlakukan sebagai
viewer.

- `GET /api/epm/roles` — register peran & izin
- `GET /api/epm/whoami` — identitas efektif + izin (401 tanpa header sah)
- `GET /api/epm/audit?limit=100` — jejak audit organisasi (403 tanpa `audit:read`)

Operasi proyek menegakkan izin **sebelum** memeriksa ketersediaan
penyimpanan: `403`/`401` tidak pernah tertutup `503`. Jejak audit bersifat
append-only dan **penolakan akses pun dicatat**.

---

## Penjadwalan 4D (CPM/PDM)

Metode jalur kritis dengan empat jenis preseden dan lag/lead. Satuan waktu:
**hari** (bilangan pecahan diperbolehkan).

| Jenis | Arti | Rumus ES penerus |
|-------|------|------------------|
| `FS` | finish→start | `EF_pred + lag` |
| `SS` | start→start | `ES_pred + lag` |
| `FF` | finish→finish | `EF_pred + lag − durasi_penerus` |
| `SF` | start→finish | `ES_pred + lag − durasi_penerus` |

`lag` negatif berarti **lead**. Jaringan bersiklus atau preseden yang tidak
ada **ditolak** dengan `400` dan pesan yang menyebut aktivitas bermasalah —
tidak pernah menggantung.

### `GET /api/schedule/demo`
Jadwal contoh sintetis (8 aktivitas). Mengembalikan `duration`,
`critical_path`, dan per aktivitas: `es`, `ef`, `ls`, `lf`,
`total_float`, `free_float`, `critical`.

### `POST /api/schedule/compute`
```json
{
  "project_start": 0,
  "activities": [
    { "id": "A", "name": "Pondasi", "duration": 2, "cost": 80000000 },
    { "id": "B", "name": "Kolom", "duration": 3,
      "predecessors": [["A", "FS", 0]], "resources": { "pekerja": 4 } }
  ]
}
```

### `GET /api/schedule/demo/s-curve`
Progres dan biaya kumulatif per periode, berakhir tepat di `100%`.

### `GET /api/schedule/demo/resources`
Histogram beban per sumber daya + nilai puncak (`peak`).

---

## Fabrikasi (bar bending schedule)

Panjang potong **bukan** panjang lurus: kait menambah panjang, bengkokan
mengurangi (deduction `2d` per tekukan). Kait `90° = +2d`, `135° = +3d`,
`180° = +6d`. Massa baja dihitung dari `0.006165·d²` kg/m.

### `GET /api/fabrication/demo/bbs`
Daftar potong contoh: per diameter (`bars`, `length_m`, `mass_kg`) dan total
`total_mass_kg`.

### `POST /api/fabrication/cut`
```json
{ "demands": [6076, 6076, 4038], "stock_length": 12000, "kerf": 0 }
```
Pemetaan *first-fit decreasing* ke batang standar. Mengembalikan
`stock_count`, pola potong per batang, `total_waste_length`, dan
`waste_percent`. Potongan yang lebih panjang dari batang standar ditolak
`400`.

---

## Kendali mutu (QC)

Status penerimaan **dihitung**, bukan diklaim.

### `GET /api/quality/inspection`
Ringkasan checklist: `passed`, `failed`, `open`, `completion_percent`,
`closed`, `verdict`. Aturan keras: butir berstatus `belum` **tidak** dihitung
lulus, dan checklist tidak dapat ditutup selama ada butir `gagal` atau belum.

### `POST /api/quality/strength`
```json
{ "design_strength": 30, "results": [33.2, 31.5, 29.8], "min_ratio": 0.85 }
```
Menerima bila **rata-rata ≥ fc′** dan **nilai minimum ≥ min_ratio·fc′**
(`min_ratio` bawaan `0.85`). Kriteria ini **disederhanakan** dan dinyatakan
terbuka di `notes`; bukan pengganti ketentuan SNI/ACI lengkap.

---

## Keselamatan, kesehatan & lingkungan (HSE)

Matriks risiko **5×5** (kemungkinan × keparahan):

| Skor | Tingkat | Tindakan |
|------|---------|----------|
| 1–4 | rendah | pantau berkala |
| 5–9 | sedang | kendali tambahan |
| 10–15 | tinggi | kendali wajib sebelum kerja |
| 16–25 | ekstrem | **hentikan pekerjaan** (`stop_work_required`) |

### `GET /api/hse/hazards`
Register bahaya terurut menurun + rekap `by_level` + bahaya tertinggi.

### `POST /api/hse/risk`
```json
{ "likelihood": 3, "severity": 5 }
```
Mengembalikan `score`, `level`, dan `required_action`. Di luar `1..5` → `400`.

> **Aturan produk:** modul HSE dan QC hanya **menyarankan**. Tidak ada
> respons yang menyatakan pekerjaan atau struktur "aman" — keputusan akhir
> tetap pada pengawas/ahli K3. Aturan ini diuji otomatis di
> `tests/test_quality.py` dan `tests/test_api_schedule_quality.py`.

---

## Manajemen biaya (#24)

> **Aturan produk:** modul ini **tidak pernah mengarang harga pasar**. Setiap
> item harga wajib membawa `source` (AHSP/kontrak/penawaran) dan
> `effective_date`; tanpanya permintaan ditolak `400`.

### `GET /api/cost/demo/price-book`
Basis data harga **contoh sintetis** (sumber berbunyi `CONTOH SINTETIS — bukan
harga pasar`). Hanya untuk mencoba alur.

### `GET /api/cost/demo/bq`
BOQ contoh: subtotal, overhead 10%, pajak 11%.

### `POST /api/cost/bq`
```json
{
  "prices": [
    { "code": "A.02", "description": "Beton fc' 25", "unit": "m3",
      "unit_price": 1150000, "source": "AHSP Kab. X 2026",
      "effective_date": "2026-01-01" }
  ],
  "lines": [
    { "code": "1.2", "description": "Beton struktur", "unit": "m3",
      "quantity": 62.5, "price_code": "A.02" }
  ],
  "overhead_percent": 10,
  "tax_percent": 11
}
```
Baris dengan `price_code` yang tidak ada **menggagalkan** perhitungan —
bukan diisi nol.

### `POST /api/cost/earned-value`
```json
{ "bac": 1000000, "planned_progress": 50, "actual_progress": 40, "actual_cost": 380000 }
```
Mengembalikan `pv`, `ev`, `ac`, `cv`, `sv`, `cpi`, `spi`. CPI/SPI bernilai
`null` bila pembagi nol (bukan dianggap 1).

---

## Digital twin (#20)

Tidak ada sensor yang terhubung. Semua masukan adalah data yang dikirim
pengguna.

### `GET /api/twin/demo/as-built` · `POST /api/twin/as-built`
```json
{
  "points": [
    { "element_id": "K1", "design": [0, 0, 0], "as_built": [3, 4, 12],
      "point_label": "as kolom K1" }
  ],
  "tolerance": 10,
  "warning_factor": 0.5
}
```
Klasifikasi: `sesuai` (≤ 5 mm), `perhatian` (≤ 10 mm), `menyimpang` (> 10 mm)
untuk nilai bawaan. `sesuai` berarti **cocok dengan toleransi**, bukan
pernyataan aman.

### `POST /api/twin/thresholds`
```json
{ "readings": { "settlement": [1.2, 3.4, 9.9] },
  "rules": [ { "channel": "settlement", "unit": "mm",
               "warning": 5, "alarm": 10, "direction": "above" } ] }
```
`direction` `above`/`below`. Ambang terbalik ditolak `400`. Kanal yang tidak
punya aturan dilaporkan pada `unmonitored_channels`.

---

## Drone & point cloud (#21)

Modul **tidak** men-decode LAS/LAZ biner dan **tidak** mengendalikan drone;
titik dikirim sebagai data.

### `GET /api/pointcloud/demo/quality` · `POST /api/pointcloud/quality`
```json
{ "points": [[0,0,0],[10,0,0],[0,10,0],[10,10,0]],
  "classification": [2,2,2,2], "min_density": 50 }
```
Kepadatan = jumlah titik / luas tapak bounding box. Cakupan nol → kepadatan
`null`, bukan `0`.

### `POST /api/pointcloud/dtm`
```json
{ "points": [[0,0,90],[10,0,90]], "cell_size": 5,
  "power": 2, "neighbours": 4, "reference_z": 100 }
```
Grid IDW deterministik + `cut_volume_m3` / `fill_volume_m3` relatif terhadap
`reference_z`. Grid > 250.000 sel ditolak `400`.

### `POST /api/design/punching`

Geser pons pelat dua arah, SNI 2847:2019 22.6.5.2.

Body: `{"demand": 450, "fc": 25, "d": 440, "b1": 400, "b2": 400}`
dengan `demand` (alias `Vu`/`N`) dalam **kN**, `fc` MPa, `d/b1/b2` mm.

**Jebakan yang sudah diperbaiki.** Mesin memakai nama `demand`, bukan `Vu`.
Selama rute hanya mengenal `Vu`, gaya pons dalam kN diteruskan apa adanya dan
dibaca mesin sebagai N: 450 kN menjadi 450 N, `bo = 3360 mm`, `vc = 1,650 MPa`,
`φVc = 1829,5 kN`, sehingga rasio tampak **0,0002** (lolos) padahal **0,246**.
Selisih 10³ — bukan pembulatan, dan lolosnya palsu. Konversi kini dilakukan
rute untuk `demand`/`Vu`/`N` di satu tempat. Mengirim `Vu` tetap ditolak mesin
dengan 400 karena `punching_shear()` tidak menerima kunci itu; rute tidak
menambahkan alias ke signature mesin. Dikunci oleh
`test_punching_route_converts_demand_from_kN_to_N`.

### `POST /api/pointcloud/flight-plan`
```json
{ "area_width_m": 200, "area_length_m": 300, "altitude_m": 80,
  "camera_hfov_deg": 84, "overlap_percent": 70, "sidelap_percent": 60 }
```
Model kamera pinhole tegak lurus arah terbang. Batere, transit, dan angin
belum diperhitungkan (dinyatakan di `notes`).

---

## Kopilot teknik (#27)

> **Aturan produk:** kopilot **hanya menyarankan**. Setiap keluaran diperiksa
> oleh `assert_no_safety_claim`; frasa `aman`, `selamat`, `layak pakai`,
> `boleh dipakai`, `terjamin` ditolak kecuali berada dalam kalimat
> penyangkalan. Pelanggaran melempar galat, bukan sekadar peringatan.

Ini **bukan** model bahasa. Repo tidak memuat LLM; analisisnya deterministik
berbasis aturan.

### `GET /api/copilot/demo`
Pemeriksaan + tinjauan pada model demo.

### `POST /api/copilot/review`
```json
{ "model": { ...model sesuai /api/analysis/run... }, "drift_limit": 0.005 }
```
Kode temuan utama:

| Kode | Arti |
|------|------|
| `M-010` | tidak ada tumpuan → **kritis** |
| `M-003`/`M-004` | batang menunjuk simpul yang tidak ada |
| `M-005`/`M-006` | material/penampang tidak ada |
| `M-007` | batang panjang nol |
| `S-001` | matriks singular (mekanisme) → **kritis** |
| `S-010` | perpindahan melampaui `drift_limit` pengguna |
| `S-020`/`S-021` | batang aksial/momen terbesar |
| `A-001`/`A-002` | asumsi yang wajib dibaca |

> **Perbaikan solver:** model tanpa tumpuan sebelumnya dilaporkan
> `converged` dengan perpindahan ~3.2×10¹¹ m. Kini `solve_static` menandai
> `singular-matrix` bila tidak ada DOF tertahan atau `cond(Kff) > 1e12`, dengan
> catatan `MODEL TIDAK STABIL` pada `notes`.

---

## Rekayasa AR — registrasi & penempatan (#22)

Modul **tidak** merender kamera dan **tidak** menjalankan pelacakan visual.
Yang dikerjakan adalah georeferensi: memetakan koordinat denah (lokal) ke
koordinat lapangan (global E, N) lewat homografi dari titik kontrol.

| Titik kontrol | Solusi |
|---|---|
| 4 | eksak (residu ~0 bila data bersih) |
| > 4 | kuasa-sedikit-kuadrat |

Titik yang **segaris atau berimpit ditolak `400`** — homografinya tidak unik.

### `GET /api/ar/demo/registration`
Registrasi contoh sintetis: denah 8000×6000 mm → lapangan skala 1:1.

### `POST /api/ar/register`
```json
{
  "control_points": [
    { "name": "CP-1", "local": [0, 0],       "global": [100.0, 200.0] },
    { "name": "CP-2", "local": [8000, 0],    "global": [108.0, 200.0] },
    { "name": "CP-3", "local": [8000, 6000], "global": [108.0, 206.0] },
    { "name": "CP-4", "local": [0, 6000],    "global": [100.0, 206.0] }
  ]
}
```
Mengembalikan `matrix` (3×3), `residual_rms_m`, `residual_max_m`,
`worst_point`, `scale_m_per_unit`, dan `exact`.

### `POST /api/ar/to-global` · `POST /api/ar/to-local`
```json
{ "registration": { ... }, "points": [[4000, 3000]] }
```

### `POST /api/ar/stakeout`
```json
{
  "registration": { ... },
  "points": [ { "label": "K2", "local": [4000, 0] } ],
  "station": [100.0, 200.0]
}
```
`station` opsional (posisi alat ukur). Bila diisi, tiap titik mendapat
`distance_m` dan `azimuth_deg` — azimut dari **utara, searah jarum jam**
(konvensi survei).

### `POST /api/ar/check`
```json
{ "planned": { ...hasil stakeout... },
  "measured": [[104.0, 200.0], [104.0, 203.05]],
  "tolerance_m": 0.02 }
```

> **Aturan produk:** `all_within: true` berarti **cocok dengan toleransi**,
> bukan pernyataan aman. Keputusan tetap pada surveyor/pengawas.

## Gambar CAD 2D → DXF (#5)

Ekspor gambar 2D menjadi **berkas DXF R12 (AC1009)** yang dapat dibuka di
AutoCAD, BricsCAD, LibreCAD, dan QCAD. Nilai minimal (R12) dipilih karena
dibaca hampir semua perangkat lunak, termasuk versi lama.

### `GET /api/cad2d/demo/dxf`
Mengunduh gambar contoh sebagai berkas, bukan JSON:

* `Content-Type: application/dxf`
* `Content-Disposition: attachment; filename="gambar-contoh.dxf"`

Isi: polyline dinding, garis pintu, busur, dan teks. Satuan gambar
dinyatakan lewat `$INSUNITS = 4` (milimeter).

### `GET /api/cad2d/demo/dxf/summary`
Rekap isi DXF tanpa mengunduh — berguna untuk memeriksa hasil tanpa membuka CAD:

```json
{
  "entity_count": 11,
  "by_type": { "polyline": 1, "line": 7, "arc": 1, "text": 2 },
  "by_layer": { "DINDING": 2, "PINTU": 1, "DIM": 8 },
  "bytes": 1012,
  "format": "DXF R12 (AC1009)",
  "notes": [
    "Dimensi ditulis sebagai LINE+TEXT, bukan DIMENSION asosiatif.",
    "Hanya entitas 2D; blok/hatch/xref tidak ditulis."
  ]
}
```

> **Celah terbuka:** DWG (format biner Autodesk) **tidak** didukung. DWG
> memerlukan pustaka berpemilik; menulisnya sendiri berisiko menghasilkan
> berkas yang ditolak CAD. Gunakan DXF.

## Impor IFC (#7 BIM)

Parser STEP `cengine.ifc` membaca berkas IFC4 dan mengubah geometri
*swept solid* menjadi model bangunan yang dapat dihitung. IFC adalah teks
ASCII, sehingga berkas dikirim sebagai string di dalam JSON — bukan unggahan
biner.

### `GET /api/bim/demo/ifc/summary`
Rekap berkas contoh bawaan (IFC4 sah, dihasilkan IfcOpenShell):

```json
{
  "schema": "IFC4",
  "entity_count": 67,
  "length_unit": "mm",
  "length_scale": 0.001,
  "storeys": [ { "name": "Lantai 1", "elevation_m": 0.0 },
               { "name": "Lantai 2", "elevation_m": 3.2 } ],
  "walls": 2, "slabs": 1, "roofs": 0, "openings": 0,
  "skipped": {},
  "unit_note": "Geometri IFC dibaca dalam satuan berkas lalu dikonversi ke milimeter — satuan internal cengine.bim."
}
```

### `POST /api/bim/import/ifc`
```json
{ "ifc": "<isi berkas .ifc sebagai teks>",
  "include": ["summary", "takeoff", "plan", "clash"],
  "level": "Lantai 1",
  "name": "Gedung A" }
```

`include` opsional (bawaan `["summary"]`): `summary`, `takeoff` (rekap volume
per level), `plan` (denah potong), `clash` (deteksi benturan). `level` dipakai
untuk `plan`. Batas ukuran 8 MB.

Balasan memuat `import` (ringkasan), `takeoff`, `plan`, atau `clash` sesuai
permintaan, plus `note` yang menyatakan metode.

**Cara kerja satuan** — bagian paling rawan:

1. `IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.)` → `length_scale = 0.001`.
2. Koordinat profil di berkas dikalikan skala **tepat satu kali**, di
   `_extruded_footprint`.
3. `IfcBuildingStorey.Elevation` diperlakukan terpisah: nilai < 100 dianggap
   meter, ≥ 100 dianggap satuan berkas. Penulis berbeda (termasuk
   IfcOpenShell) menyimpan elevasi dalam meter meski geometri dalam mm.
4. Model hasil impor dikonversi ke **milimeter** agar cocok dengan
   `cengine.bim`; `takeoff` lalu melaporkan volume dalam m³.

> **Celah terbuka:** ekspor balik ke `.ifc` belum ada. Bukaan dibaca dari
> `IfcOpeningElement` (void) atau dari filler pintu/jendela, dan sumbernya
> ditandai. Elemen yang tidak dapat dibaca sebagai swept solid dihitung di
> `skipped` — volumenya **tidak** ikut pada `takeoff`, dan UI menyatakannya.

## Jalan & raya — alinyemen (#16)

### `POST /api/road/alignment`

Alinyemen horizontal dari koordinat titik + kelayakan tikungan.

```json
{ "points": "0,0; 200,0; 200,150", "radius": 300, "speed_kmh": 60,
  "e_max": 0.08, "g1_pct": 2, "g2_pct": -1 }
```

Response memuat `horizontal` (azimut, jarak, defleksi kiri/kanan), `design_curve`,
`superelevation`, `min_radius`, `sight_distance`, `vertical`, `checks`, `summary`.

### `POST /api/road/horizontal` · `POST /api/road/vertical`

`horizontal` menerima `curve_type: "simple" | "scs"`; `vertical` menghitung
lengkung cembung/cekung dari jarak pandang henti.

### `GET /api/road/demo/alignment`

Padanan GET (parameter query sama) agar rute dapat diverifikasi di produksi.

**Dua tabel gesek AASHTO yang tidak boleh tertukar.** `f` untuk superelevasi
adalah gesek **samping** (0,09–0,28); `f` untuk jarak pandang henti adalah gesek
**pengereman** (0,28–0,40). Tertukar membuat SSD 80 km/jam menjadi 235,6 m
(seharusnya ±137 m) dan K lengkung vertikal 84 m/% (tabel AASHTO ±26 m/%).

**Jarak pandang henti memakai tabel sebagai lantai.** Pada 40 km/jam rumus
memberi 44,4 m sedangkan tabel AASHTO 50 m; jarak yang lebih pendek dari standar
berarti tidak aman, jadi yang dipakai selalu nilai terbesar. Response menyatakan
`governed_by` dan kedua nilai mentahnya.

`K` bernilai `null` bila panjang lengkung nol karena kelandaian sudah memenuhi
jarak pandang — `K = 0` akan terbaca sebagai lengkung yang sangat tajam.

**Lengkung vertikal tidak pernah negatif.** Rumus `L = 2S − 658/A` pada `S > L`
dapat menghasilkan angka negatif; artinya kelandaian itu sendiri sudah memenuhi
jarak pandang. Panjang dilaporkan `0` dengan `satisfied_by_grades: true` — bukan
angka negatif yang menyesatkan.

---

## Master data harga & generator RAB (#29, #30)

### `GET /api/price/master/demo`

Master data contoh: `materials`, `wages`, `tools`, `transports`, `counts`,
`missing_sources`. Semua entri bertanda **CONTOH SINTETIS** — bukan harga pasar.

### `POST /api/price/master/validate`

Validasi master kiriman pengguna + pemeriksaan kesegaran. Body = master data
(`materials`/`wages`/`tools`/`transports`) ditambah `as_of` dan `max_age_days`.

### `POST /api/price/ahsp` · `POST /api/price/rab`

`ahsp` menghitung HSP per analisa. `rab` menyusun RAB: volume × HSP,
dikelompokkan per WBS, lalu PPN.

### `GET /api/price/ahsp/demo`

Demo GET yang mengirim `hsp`, `rab`, **`items`** (definisi AHSP), dan **`master`**.
`items` dan `master` wajib ada: klien memakainya untuk menghitung ulang dengan
volume pengguna tanpa menyalin koefisien ke bundel JS. Tanpa keduanya, tombol
"hitung ulang" gagal dengan `Cannot read properties of undefined`.

**Aturan yang ditegakkan mesin, bukan sekadar didokumentasikan:**

| Aturan | Akibat bila dilanggar |
|---|---|
| Harga wajib punya `source` + `date` | ditolak (`PriceError`) |
| Kode ganda dalam satu jenis | ditolak |
| Komponen AHSP tanpa harga di master | seluruh analisa ditolak, kode disebut |
| Angkutan tanpa jarak (0 km) | ditolak |
| Berat angkutan tak dapat dihitung (m²/unit tanpa massa jenis) | ditolak, tidak ditebak |
| Volume negatif | ditolak |
| Pekerjaan tanpa volume | dilaporkan `amount: null`, **tidak** dianggap nol |

**Angkutan dihitung dari massa, bukan persentase.** `biaya = ton × km × tarif +
ton × bongkar/muat`. Satuan dikonversi dengan benar: 1 liter = 0,001 m³. Tanpa
faktor itu, 215 liter air pada 1 m³ beton terhitung 215 ton (bukan 0,215) dan
biaya angkutan melonjak 30× — sempat terjadi dan tertangkap karena porsi
angkutan terhadap HSP diperiksa (78 % vs 5,9 % setelah diperbaiki).

**Harga basi diperingatkan, tidak disembunyikan.** `price_freshness`
melaporkan `stale_count`, umur tiap entri, dan pesan yang menyebut berapa dari
berapa. Harga bertanggal masa depan **ditolak** — belum berlaku.

**`K` dan nilai null.** Lengkung/biaya yang tidak ada dilaporkan `null` dengan
alasan, bukan `0`, karena nol terbaca sebagai nilai nyata.

---

## Impor desain lantai dari DXF (#31)

Empat rute, semuanya `POST` dengan body JSON berisi teks berkas:

| Rute | Hasil |
|---|---|
| `/api/design/dxf/analyse` | satuan, ruang, dinding, garis yang tidak menutup, BOQ |
| `/api/design/dxf/model3d` | dinding + pelat untuk viewport 3D |
| `/api/design/dxf/boq` | kuantitas saja |
| `/api/design/dxf/rab` | BOQ × AHSP × **master harga pengguna** |

Body: `{"dxf": "<teks DXF ASCII>", "wall_thickness_mm": 150,
"wall_height_mm": 3000, "units": "mm"|null, "slab_thickness_m": 0.12,
"roof_pitch_deg": 30, "roof_overhang_mm": 600, "roof_kind": "gable"|"flat",
"space_names": ["Gudang"]}`.
Untuk `rab` tambah `master`, `items`, `overhead_pct`, `ppn_pct`, `mapping`.

### DWG — fungsi terpisah

DWG biner dibaca oleh pustaka `ezdwg` (R13–R2018). Pustaka itu berisi wheel
biner besar, sehingga **tidak** diimpor `api/index.py`: ia hidup di fungsi
serverless sendiri, `api/dwg.py`, agar rute lain tidak menanggung waktu
muatnya.

| Rute | Isi |
|---|---|
| `/api/design/dwg/status` | kesiapan pembaca (`available`, `reader`) |
| `/api/design/dwg/analyse` | sama dengan DXF: satuan, ruang, dinding, bukaan, BOQ |
| `/api/design/dwg/model3d` | dinding + pelat untuk viewport 3D |
| `/api/design/dwg/boq` | kuantitas saja |
| `/api/design/dwg/rab` | BOQ × AHSP × master harga pengguna |

Body: `{"content_base64": "..."}` untuk berkas kecil (batas layar: 4 MB), atau
`{"path": "..."}` untuk berkas yang sudah diunggah lewat
`POST /api/design/upload` (bucket privat `desain`, tautan bertanda tangan
600 detik). Parameter perhitungan sama persis dengan rute DXF — **hasilnya harus identik**, dan itu
dibuktikan tes: DXF dan DWG dengan denah yang sama memberi 9,9 m³ bruto →
9,6165 m³ bersih, atap 51,5458 m², besi 416,779 kg, tangga 18 riser.

Satuan DWG diambil dari `INSUNITS` header. `INSUNITS = 0` → **400** yang
membawa `hint` berisi usulan satuan:

```json
{"detail": "DWG tidak dapat dibaca: satuan gambar tidak dinyatakan …",
 "hint": {"usulan": "mm",
          "kandidat": [{"satuan": "mm", "bentang_m": 8.0},
                        {"satuan": "cm", "bentang_m": 80.0}],
          "alasan": "beberapa satuan menghasilkan bentang wajar …",
          "yakin": false}}
```

Usulan itu **tidak** diterapkan otomatis. Denah 8 m terbaca 8000 dalam
milimeter dan 8 dalam meter; keduanya sah, jadi pengguna yang memilih lewat
`units`.

### Yang dibaca

`LINE`, `LWPOLYLINE`, `POLYLINE`+`VERTEX`, `ARC`, `CIRCLE`, `ELLIPSE`,
`TEXT`/`MTEXT`, **`BLOCK`/`INSERT` (dengan skala, rotasi) dan larik
`MINSERT`**. Entitas yang tidak dikenal **dilaporkan** di `skipped_entities`;
INSERT tanpa definisi blok dilaporkan sebagai
`INSERT:<nama> (blok tidak ditemukan)`.

Definisi blok dibaca dari section `BLOCKS` **maupun** dari dalam `ENTITIES`,
karena sebagian ekspor CAD menaruhnya di sana.

### Satuan

Dari `$INSUNITS` (1=inci, 2=kaki, 4=mm, 5=cm, 6=m, 14=dm) atau parameter
`units`. `$INSUNITS` kosong/0 → **400**. Koordinat DXF tidak punya satuan
bawaan; berkas meter yang dibaca sebagai milimeter menghasilkan luas
1.000.000× terlalu besar tanpa satu pun galat, jadi menebak bukan pilihan.

### Ruang dan dinding — batas yang dipegang

* Ruang = loop **tertutup** dari garis/polyline, diurutkan dari terbesar; loop
  yang termuat di loop lain dibuang. Toleransi snap (`snap_tolerance_mm`,
  bawaan 0,5 mm) menyatukan ujung yang meleset karena snap CAD.
* Rantai yang tidak menutup dilaporkan di `open_chains` **beserta besar
  celahnya** — bukti garis putus, bukan bukti ruang tidak ada.
* Nama ruang hanya dari teks di dalamnya. Tanpa teks: `RUANG-01` dan
  `named=false`, dengan posisi lengkap di `stats.unnamed_spaces`
  (`area_m2`, `centroid_m`) agar dapat ditunjuk di layar. Pengguna boleh
  menamainya lewat `space_names` — nama dari gambar tidak pernah ditimpa.
* Ketebalan dinding dari `wall_thickness_mm` atau teks seperti
  `DINDING 150`/`200` di dekat garis. Tanpa ketebalan: dinding **tidak
  menghasilkan volume** dan muncul di `walls_without_thickness` dengan
  panjangnya. `thickness_hint_mm` menawarkan nilai yang terbaca agar pengguna
  dapat menerapkannya.

### Bukaan pintu/jendela

Blok yang jenisnya dikenali dari namanya (`PINTU`, `DOOR`, `JENDELA`,
`WINDOW`) **diukur dari geometrinya**, bukan dari namanya: blok bernama
`PINTU-600` yang geometrinya 900 mm menghasilkan lebar 900 mm. Lebar = rentang
X lokal blok, tinggi = rentang Y.

Bukaan dipotong dari luas dinding **hanya bila**:

* geometri bloknya terukur, dan
* titik sisipnya menempel pada dinding (jarak ≤ 400 mm), dan
* lebarnya tidak melebihi panjang dinding itu.

Selain itu bukaan masuk `openings_unplaced` beserta alasannya, dan luas
dinding **tidak** dikurangi. Memotong dengan ukuran karangan membuat volume
lebih kecil dari kenyataan — dan volume yang kurang langsung tampak "hemat"
di RAB. `boq` memuat `wall_volume_gross_m3`, `wall_volume_m3`,
`opening_area_m2`, `openings_counted`, dan `openings_uncounted` agar
selisihnya dapat diperiksa.

### Atap

Hanya dihitung bila `roof_pitch_deg` dikirim (0–80°) **dan** ada ruang
terbaca. Tapak diambil dari kotak pembatas gabungan ruang, lalu luas miring
memakai `bim.Roof` (pelana/datar, termasuk overhang). Tanpa ruang: tidak ada
atap — mengarang atap di denah kosong berarti menambah luas genteng yang
tidak pernah diminta.

Batas: atap mengikuti **kotak pembatas**, jadi denah berbentuk L/U belum
diikuti konturnya.

### Tangga

Dibaca dari teks yang menyebut jumlah riser (`TANGGA 18R`, `18 RISER`).
Tinggi riser = tinggi lantai ÷ jumlah riser; tanjakan = panjang datar ÷
(riser − 1). Status `comfortable` dihitung terhadap rentang 150–190 mm
(riser) dan 250–320 mm (tanjakan). Tangga yang hanya digambar sebagai garis
tanpa teks **tidak** dikenali, dan jumlah riser tidak pernah ditebak dari
tinggi lantai.

### Pembesian

Dibaca dari notasi gambar (`D13-150`, `Ø10 @200`, `TULANGAN D10-200`).
Massa besi memakai rumus baja 7850 kg/m³: **massa/m = 7850·π·d²/4**
(D10 = 0,617 kg/m; D13 = 1,042 kg/m). Berat pelat = luas × (massa/m ÷ jarak)
× jumlah arah. **Lewatan tidak dihitung** (`lap_factor` = 0), dinyatakan
terbuka di `formula`; menambahkannya tanpa detail sambungan akan membuat
berat terlihat lebih lengkap daripada kenyataannya.

Batas: tulangan balok/kolom, bekisting, dan rusuk tangga tidak diambil karena
denah tidak memuatnya.

### RAB

`rab_from_import` menghitung kuantitas BOQ → volume AHSP → HSP → overhead →
PPN. Pemetaan default memakai kata kunci (`BETON`, `DINDING`, `PLESTER`, `ATAP`,
`TANGGA`, `BESI`);
`mapping` eksplisit (`{"BOQ-LANTAI": "AHSP-BESI"}`) menang atas kata kunci.
Pekerjaan tanpa padanan **dilewati** dan dilaporkan di `unmapped` — menambah
baris tanpa AHSP berarti mengarang harga.

Tanpa `master`/`items` jawabannya **400** yang menyebut apa yang kurang.

### Bukti numerik

Dari DXF 5×4 m (mm), tebal dinding 150 mm: luas **20,0 m²** → beton
20 × 0,12 = **2,4 m³** → HSP 1.431.637,372 × 2,4 × 1,10 (overhead) × 1,11
(PPN) = **Rp 4.195.270,15**, cocok dengan hitungan manual.

### Status jalur unggah Storage — BELUM AKTIF

Diperiksa 2026-12-13 pada proyek `wvncqscywrhjznxbrxdj`:

```sql
select c.relname, c.relrowsecurity as rls_on,
       (select count(*) from pg_policies p
         where p.schemaname='storage' and p.tablename=c.relname) as policies
  from pg_class c join pg_namespace n on n.oid = c.relnamespace
 where n.nspname='storage' and c.relname in ('objects','buckets');
```

| relname | rls_on | policies |
|---|---|---|
| buckets | true | 0 |
| objects | true | 0 |

Bucket `desain`: privat, batas 50 MB. Server memakai kunci `anon`
(`docs/DEPLOYMENT.md`), yaitu peran tanpa hak apa pun ketika RLS aktif dan
tidak ada kebijakan. Maka `POST /api/design/upload` dan `GET
/api/design/storage` **akan gagal 403** di produksi (`new row violates
row-level security policy`).

Konsekuensi yang sudah disesuaikan: layar impor menolak berkas DWG > 4 MB
dengan kalimat yang menyebut jalan keluarnya (pangkas gambar atau ekspor DXF),
bukan mengirim permintaan yang pasti gagal. Rute DWG tetap menerima `path`
untuk pemanggil yang menyiapkan Storage sendiri.

Diperlukan untuk menutup ini: kebijakan Storage yang dicakup tenant, atau
kunci server (service role) yang tidak pernah dikirim ke peramban. Keduanya
perubahan kredensial/kebijakan — tidak dilakukan tanpa keputusan pemilik
proyek.

### Bukti bukaan

Dinding keliling 5×4 m, tebal 150 mm, tinggi 3,0 m, satu pintu 900×2100:

```
bruto : 18 m × 3,0 m × 0,15 m           = 8,1000 m³
pintu : 0,9 × 2,1 = 1,89 m² × 0,15 m    = 0,2835 m³
bersih:                                   7,8165 m³   ← cocok hitungan manual
```

### Yang belum

* DXF **biner** dan DWG di luar R13–R2018 tetap ditolak dengan pesan.
* Blok bukaan tanpa geometri terukur, atau yang tidak menempel dinding, tidak
  memotong apa pun — dilaporkan di `openings_unplaced`.
* Atap dari kotak pembatas: bentuk L/U dan pelana bersusun belum diikuti.
* Tangga hanya dari teks jumlah riser; tangga bergambar garis belum dikenali.
* Tulangan balok/kolom, bekisting, lewatan besi, dan rusuk tangga belum.
* Pelat masih memakai tebal dari `slab_thickness_m` (dikirim pengguna), bukan
  dari gambar.

---

## Riwayat versi master harga (#29)

Butuh identitas (`X-User-Id`, `X-Organization-Id`, `X-Role`) dan Supabase
dengan migrasi `0003_price_masters.sql` — **sudah diterapkan** pada proyek
produksi (`price_masters_versions`, 9 kolom, RLS aktif).

Jaminan yang dibuktikan pada database produksi, bukan hanya diklaim di kode:

| Aturan | Bukti |
|---|---|
| Baris tidak bisa diubah | `UPDATE` → `P0001: price_masters bersifat append-only` |
| Nomor versi unik per tenant | insert versi 1 kedua → `23505 duplicate key` |
| Dua tenant boleh punya "versi 1" | `org-prod-uji` dan `org-lain` sama-sama v1 |
| Isolasi tenant | query `organization_id=eq.<org>` hanya mengembalikan baris org itu |

### `GET /api/price/versions` · `GET /api/price/versions/{version}`

Riwayat versi satu organisasi. **Penyaringan tenant di query server**, bukan
di klien — menyaring di klien berarti data tenant lain tetap terkirim.

### `POST /api/price/versions`

```json
{ "master": { "materials": [...], "wages": [], "tools": [], "transports": [] },
  "note": "harga semen naik per Maret" }
```

Membalas **201** dengan nomor versi dan jumlah perubahan. Menolak:

| Kondisi | Status |
|---|---|
| tanpa identitas / identitas tidak sah | 401 |
| peran tanpa `harga:write` | **403** (bukan 500) |
| master tidak sah (tanpa sumber/tanggal) | 400 |
| **tidak ada perubahan** dibanding versi terakhir | 400 |

### `GET /api/price/versions/diff?from=1&to=2` · `GET /api/price/versions/summary`

Diff antar dua versi tersimpan; ringkasan riwayat (jumlah versi, perubahan
harga terbesar menurut **selisih absolut** — penurunan tajam sama pentingnya
dengan kenaikan).

**Urutan rute adalah bagian dari kontrak.** `api/price/versions/{version}`
cocok untuk segmen apa pun, termasuk `diff` dan `summary`. Rute statis
didaftarkan lebih dulu; bila urutannya terbalik, `/versions/diff` dibalas
"nomor versi harus bilangan bulat" — pesan yang menyesatkan karena rutenya
tidak pernah tercapai. Tes `test_static_routes_win_over_parameterised`
mengunci ini.

**Penanda build.** `GET /api/health` melaporkan `build.commit`,
`build.routes`, dan `build.has_price_versions`. Tanpa ini, memastikan
deployment memuat kode terbaru hanya bisa ditebak — rute ber-identitas tidak
dapat diperiksa dengan GET biasa.

**Urutan validasi juga bagian dari kontrak.** Parameter yang salah adalah
kesalahan pengguna (400), bukan konfigurasi server (503). Karena itu masukan
divalidasi *sebelum* memeriksa ketersediaan penyimpanan.

**Pemisahan tugas.** `harga:read` diberikan ke semua peran; `harga:write`
hanya `admin`/`owner`; penolakan dibalas **403** (lihat `_authorize`, bukan
`rbac.require` langsung yang membuat `Forbidden` lolos sebagai 500). Engineer menyusun RAB dari harga dasar — bila ia juga
boleh mengubahnya, ia dapat menaikkan harga lalu menyetujui RAB-nya sendiri.

**Append-only ditegakkan basis data.** Trigger `price_masters_forbid_update`
dan `..._forbid_delete` menolak UPDATE/DELETE. Riwayat yang bisa ditimpa
bukan riwayat; aturan yang hanya hidup di kode dapat dilanggar skrip manual.

---

## Lapisan layar (UI) atas API ini

Seluruh 28 workspace kini punya layar. Prinsip yang dipakai konsisten:

1. **Angka berasal dari server.** Layar tidak menghitung rumus teknik sendiri; ia
   mengirim masukan dan menampilkan balasan.
2. **Asal data dinyatakan.** Data contoh diberi label "contoh sintetis" pada layar,
   bukan hanya di dokumentasi.
3. **Batas modul tertulis.** Tiap layar punya blok "Batas modul" yang menyebut apa
   yang TIDAK dapat dilakukan — bukan hanya apa yang bisa.
4. **Tidak ada tombol palsu.** Tombol hanya aktif bila jalur hitungnya ada.

| Workspace | Layar | Endpoint utama |
|---|---|---|
| #5 CAD 2D | Unduhan DXF + rekap entitas | `GET /api/cad2d/demo/dxf`, `/summary` |
| #7 BIM | Impor berkas `.ifc` | `POST /api/bim/import/ifc` |
| #9 Baja | Pilih profil → D2/E3/F2/G2 | `POST /api/design/steel`, `GET /api/sections/library` |
| #10 Beton | Balok tulangan tunggal + geser | `POST /api/design/concrete` |
| #11 Geoteknik | Daya dukung Terzaghi | `POST /api/geotech/bearing` |
| #12 Pondasi | Telapak, tiang tunggal, grup tiang | `POST /api/geotech/bearing`, `/pile`, `/pile-group`; demo `GET /api/geotech/demo/pile-group` |
| #14 Gempa | Spektrum, geser dasar, partisipasi modal | `GET /api/seismic/spectrum`, `POST /api/seismic/base-shear-static`, `GET /api/seismic/demo/modal` |
| #17 Hidraulik | Kapasitas Manning (rect/trap/circle) | `POST /api/hydraulics/capacity` |
| #18 Fabrikasi | BBS + pemetaan potong stok | `GET /api/fabrication/demo/bbs`, `POST /api/fabrication/cut` |
| #19 Jadwal 4D | CPM, kurva-S, histogram sumber daya | `GET /api/schedule/demo*` |
| #20 Digital twin | Deviasi as-built vs desain | `GET /api/twin/demo/as-built` |
| #21 Drone | Indikator kualitas point cloud | `GET /api/pointcloud/demo/quality` |
| #22 AR | Registrasi bidang & residu | `GET /api/ar/demo/registration` |
| #23/#24 Biaya | BOQ + basis harga bersumber | `GET /api/cost/demo/bq`, `/price-book` |
| #25 Mutu | Status butir + putusan | `GET /api/quality/inspection` |
| #26 K3 | Register bahaya 5×5 + stop-work | `GET /api/hse/hazards` |
| #27 Kopilot | Temuan berseverity + dasar & saran | `GET /api/copilot/demo` |

### `dims` pada `/api/sections/library`

Sejak layar baja ada, respons library menyertakan **dimensi nominal** tiap profil
(`d`, `bf`, `tw`, `tf`). Tanpa itu, pemeriksaan pasal F2/G2 terpaksa menebak tinggi
bersih badan `h` dan luas badan `Aw` — kesalahan yang tidak terlihat karena hasilnya
tetap berupa angka wajar.

`Zx` (modulus plastis) **tidak** tersedia di library; layar meminta pengguna
mengisinya dari tabel profil yang berlaku. Menyamakan `Zx = Sz` akan terlalu
konservatif tanpa memberi tahu siapa pun.

### Seismik (#14) — apa yang dihitung dan apa yang tidak

`GET /api/seismic/spectrum?sds&sd1&tl&points` mengembalikan kurva SNI 1726:2019
Pasal 6.4. Batas periode dihitung, bukan diterima: `T0 = 0,2·SD1/SDS`,
`TS = SD1/SDS`. Di bawah `T0` kurva naik linear dari `0,4·SDS`; antara `T0` dan
`TS` dataran pada `SDS`; di atas `TS` turun `SD1/T`, lalu `SD1·TL/T²` melewati
`TL`.

`POST /api/seismic/base-shear-static` menghitung `Cs = SDS/(R/Ie)` dengan batas
bawah `0,044·SDS·Ie` dan `0,01`, lalu `V = Cs·W`. `W_kN` wajib — rute menolak
permintaan tanpa berat seismik efektif alih-alih mengarang nilai.

`GET /api/seismic/demo/modal` menjalankan analisis modal pada model contoh dan
mengembalikan partisipasi massa serta geser dasar modal (SRSS). **Partisipasi
memakai matriks massa solver.** Percobaan memakai massa nodal lumped bersama
mode shape yang dinormalisasi massa pernah menghasilkan ΣMeff 140–162 %;
bentuk yang benar adalah `(φᵀMι)²/(φᵀMφ)` dengan `M` dari solver. Model 2D
hanya punya arah horizontal X — porsi arah Y dilaporkan nol dengan keterangan,
karena indeks DOF 1 pada model 2D adalah perpindahan vertikal, bukan Y.

Belum ada: amplifikasi situs (`Fa`/`Fv`) sehingga SDS/SD1 harus datang dari
peta gempa yang berlaku, kombinasi dua arah 100 %/30 %, torsi bawaan & tak
terduga, CQC, dan analisis riwayat waktu.

### Grup tiang (#12) — dua mekanisme, yang terkecil menentukan

`POST /api/geotech/pile-group` menerima geometri grup (`n_rows`, `n_cols`,
`spacing`) plus tahanan satuan yang sama dengan rute tiang tunggal. Dua
mekanisme dihitung dan **yang lebih kecil** dipakai:

- **Jumlah individual berefisiensi** — `η·n·Q_ult` dengan
  `η = 1 − θ·[(n−1)·m + (m−1)·n]/(90·m·n)` (Converse-Labarre), θ = arctan(D/s).
- **Keruntuhan blok** — tiang dan tanah di antaranya menahan sebagai satu blok:
  `2·(B + Lp)·L·fs + B·Lp·qb` dengan `B = (n_cols−1)·s + D`, `Lp = (n_rows−1)·s + D`.

Jarak `s < 2,5·D` **ditolak** dengan alasan tertulis: gesekan selimut antar-tiang
bertumpang tindih sehingga kedua rumus di atas tidak berlaku. Menghitungnya
tetap memberi angka wajar — kesalahan yang tidak terlihat.

Contoh terverifikasi: D=0,4 m, L=12 m, fs=30 kPa, qb=2.000 kPa, 2×2, s=1,2 m →
η=0,7952; individual 2.238,3 kN vs blok 7.424,0 kN → menentukan individual,
kapasitas izin 895,3 kN (SF 2,5). Penurunan grup dan distribusi beban per tiang
belum diperiksa.

### EPM (#01) — kejujuran identitas, bukan klaim keamanan

`GET /api/epm/identity` mengembalikan peran **dan** tingkat kepercayaannya.
Header `X-Role: owner` tanpa `Authorization: Bearer …` dilaporkan
`verified: false` dengan `trust: "header-belum-terverifikasi"`. Itu bukan
kehati-hatian berlebihan: siapa pun yang bisa menyetel header menjadi owner.
Layar menampilkan tanda merah pada keadaan ini, bukan lencana hijau.

`POST /api/epm/members` menjalankan validasi **sebelum** menyentuh penyimpanan:
masukan salah → 400 dengan alasan masukan; masukan sah + tabel belum ada → 503
yang menyatakan "tidak ada yang disimpan". Menerima masukan lalu membalas 200
adalah kebohongan yang paling mudah dilakukan, dan tidak dilakukan di sini.

`GET /api/projects/{pid}/versions` menutup celah yang lebih halus: versi selama
ini hanya bisa **ditulis**. Riwayat yang tidak dapat dibaca bukan riwayat —
pengguna tidak dapat kembali ke versi lama. Rantai diikuti lewat `parent_id`
dan selalu dimulai dari akar (versi 1), bukan dari versi yang diminta.

`GET /api/epm/tenant-audit?project_id=…` memeriksa entitas terhadap organisasi
pelaku. Entitas **tanpa** `organization_id` dihitung pelanggaran — memperlakukannya
sebagai milik bersama persis kebalikan dari deny-by-default. Rute ini menyatakan
bahwa ia memeriksa daftar yang diberikan, bukan memindai seluruh basis data.

### Satu kartu, satu layar

Bug yang ditutup: **tujuh pasang kartu menunjuk view yang sama**. #02/#03/#04
semuanya `terrain`, #08/#15 `model2d`, #11 berbagi `foundation` dengan #12,
#16 menumpang `terrain`, dan #23/#24 berbagi `cost`. Akibatnya pengguna menekan
"Buka layar" pada menu berbeda dan mendapat form identik — menu berbohong
tentang dirinya sendiri.

Sekarang 28 kartu memakai 28 view unik:

| # | View | Isi |
|---|---|---|
| 02 | `survey` | Batas lahan (shoelace + keliling), statistik elevasi titik ukur |
| 03 | `topography` | DTM: kontur berlapis, peta kemiringan |
| 04 | `site` | Neraca tanah dari parameter pad & kemiringan |
| 08 | `structural` | Pemeriksaan hasil: status solver, DOF, reaksi, gaya batang |
| 11 | `geotech` | Tekanan tanah Rankine (Ka/Kp/Pa) dan stabilitas lereng |
| 15 | `bridge` | Analisis 4 bentang menerus, momen & defleksi |
| 16 | `road` | Profil memanjang koridor & pekerjaan tanah |
| 23 | `boq` | Kuantitas: volume & berat |
| 24 | `estimation` | Harga: basis harga dengan sumber & tanggal |

Rute baru: `POST /api/survey/boundary` dan `POST /api/terrain/dtm`
(statistik + kontur berlapis + peta kemiringan), plus padanan **GET demo**
(`/api/survey/demo/boundary`, `/api/terrain/demo/dtm`) agar keduanya dapat
diverifikasi di produksi — verifikasi produksi hanya bisa GET, dan rute POST
tanpa padanan GET berarti klaimnya tak pernah benar-benar diuji.

Smoke test produksi (`npm run smoke`) kini memeriksa katalog yang dirender:
jumlah kartu harus tepat 28 dan jumlah view unik harus 28. Sebelumnya
pemeriksaan ini mustahil; sekarang ia gagal keras bila ada view kembar.

**Jebakan satuan:** semua model demo memakai `force: N`. Momen jembatan
1.928.571 N·m ditampilkan apa adanya sebagai "kNm" akan salah 1000×. Layar
membaca `model.units.force` dan membagi hanya bila satuannya N.

---

## Agen modul (`/api/agents/*`)

Setiap modul punya agen yang membaca keluaran mesin dan menyusun **temuan,
saran, dan laporan dua bagian** (ringkasan klien + lampiran teknis berpasal).
Agen **tidak menghitung ulang** dan **tidak memuat LLM**: repot ini sengaja
deterministik agar setiap angka bisa dilacak.

| Rute | Guna |
|---|---|
| `GET /api/agents/` | daftar agen, peran, dan standar yang dipakai |
| `POST /api/agents/{key}/run` | jalankan agen atas keluaran mesin |

Body: `{"engine": <keluaran mesin apa adanya>, "inputs": {...}}`.

**Gerbang yang menolak, bukan memperingatkan:**

- `422` bila narasi memuat angka yang tidak ada di keluaran mesin
  (`assert_traceable`). Ini mencegah "diperkirakan pada beban 300 kN" tanpa
  dasar perhitungan masuk ke berkas cetak.
- `422` bila narasi menyatakan struktur aman/layak (`assert_no_claim`), sama
  dengan hukum `cengine.copilot`. Kesimpulan selalu "perlu peninjauan insinyur
  penanggung jawab".
- `400` bila `engine` tidak dikirim — agen bukan kalkulator.

Tersedia sekarang (10): `concrete` (#10), `steel`, `geotech` (#11),
`foundation` (#12), `hydraulics` (#17), `survey` (#02), `cost` (#23/#24),
`schedule` (#19), `twin` (#20), `procurement` (#33). Menambah modul = satu fungsi `_analyse_*` lalu
`register(...)` di `cengine/agent_modules.py`; gerbangnya otomatis ikut.

**Lembar SAP per pekerjaan (#32).** Dua arti "SAP" menempel pada satu
pekerjaan: **SAP2000** (`/api/analysis/run` + `/api/design/concrete`) untuk
kekuatan, beban, deformasi, tegangan, stabilitas, dan desain; **SAP PS**
(`/api/schedule/compute` + `/api/cost/earned-value`) untuk anggaran, jadwal,
biaya, progres, dan keuangan. Kolom tanpa mesin (pengadaan, arus kas,
histogram sumber daya) ditandai *belum ada mesin* — tidak dikosongkan, karena
sel kosong terbaca sebagai nol. Kunci earned value yang benar adalah
`cost_status` dan `schedule_status` (bukan `status`); rumusnya
`CV = EV − AC` dan `SV = EV − PV`, dikunci oleh tes.

**Angka di label ikut diperiksa.** `assert_traceable` membaca *semua* deret
angka di narasi, termasuk yang menempel pada label. Karena itu label tidak
boleh memuat kode satuan berangka — "Satuan biaya terbesar (m3)" ditolak
karena angka `3` tidak pernah dihitung mesin. Kode satuan ditaruh di `detail`
temuan, bukan di label. Kesalahan ini ditemukan oleh gerbangnya sendiri saat
agen `cost` diuji, dan dikunci oleh
`test_agent_cost_bq_traceable`.

**Dua mesin bisa memakai kunci yang sama dengan arti berbeda.** Geoteknik:
daya dukung dan stabilitas lereng sama-sama mengembalikan `factor_of_safety`,
tetapi ambangnya 3,0 lawan 1,5. Agen membedakannya lewat `friction_term` —
tanpa itu, lereng kritis dilaporkan sebagai "daya dukung" dengan ambang salah.

**Pendaftaran agen harus terjadi saat impor.** `api/index.py` mengimpor
`cengine.agent_modules` secara eksplisit; tanpa itu `/api/agents/` hanya
melihat agen yang kebetulan sudah diimpor. Ini pernah membuat `survey`
tampak tidak ada di server walau ada di berkas.

### `POST /api/terrain/dtm`
Kontur marching squares + peta kemiringan dari grid elevasi
(`{"grid": {"x0","y0","dx","dy","z":[[]]}}`, `levels` 2–40). Layar #02
memakainya untuk menggambar bentuk lahan: kontur dan penampang memakai
elevasi yang diketik pengguna. Bila jumlah elevasi bukan n², kontur tidak
dipaksakan — layar menulis alasannya, bukan menebak grid.

### `POST /api/design/steel`
Satuan sama: `M` dalam kN·m, `P`/`V` dalam kN, dikonversi rute ke N·mm/N.
