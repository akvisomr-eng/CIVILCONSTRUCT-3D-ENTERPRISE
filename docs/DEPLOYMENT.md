# Panduan Deploy — GitHub, Supabase, Vercel

Dokumen ini mencatat **apa yang benar-benar terpasang**, apa yang sudah
terverifikasi, dan apa yang belum. Status kejujuran lebih penting daripada
klaim keberhasilan.

---

## 1. Ringkasan status

| Lapisan | Status | Keterangan |
|---|---|---|
| GitHub | **Aktif** | Repo `akvisomr-eng/CIVILCONSTRUCT-3D-ENTERPRISE`, branch `arena/587ce106-civilconstruct-3d-enterprise` |
| Supabase | **Aktif, terverifikasi** | Proyek `wvncqscywrhjznxbrxdj`, region `ap-northeast-1`, PostgreSQL 17.12, status `ACTIVE_HEALTHY` |
| Vercel | **Aktif, deployment READY** | Proyek `civilconstruct-3d-enterprise`; production aktif `dpl_BNgkkqre6TYqA7vDThANo9PsFcGh` (commit `ef81094`), `READY` + `PROMOTED`, alias diberikan |
| API di Vercel | **Aktif, terverifikasi di produksi** | `api/index.py`, runtime Python, 18 rute; benchmark 7/7 lulus di produksi, 17 penampang, 7 standar |
| API ↔ Supabase | **Terbukti hidup** | `/api/health` melaporkan `storage.status: ok`; function Vercel benar-benar membaca tabel `projects` (lihat §13) |

---

## 2. URL

| Tujuan | URL |
|---|---|
| Aplikasi (production) | `https://civilconstruct-3d-enterprise.vercel.app` |
| URL deployment aktif | `https://civilconstruct-3d-enterprise-f60wihrtd-akvisio-autohost.vercel.app` |
| Alias branch | `https://civilconstruct-3d-enterprise-git-arena-dabf9f-akvisio-autohost.vercel.app` |
| API health | `https://civilconstruct-3d-enterprise.vercel.app/api/health` |
| Supabase REST | `https://wvncqscywrhjznxbrxdj.supabase.co/rest/v1/` |
| Dasbor Vercel | `https://vercel.com/akvisio-autohost/civilconstruct-3d-enterprise` |

> Catatan: ketiganya alamat `vercel.app` (alias produksi, URL deployment, alias
> branch). Ini **bukan** domain kustom.

---

## 3. Arsitektur deploy

```
Browser
   │  same-origin fetch("/api/…")   ← packages/web/src/lib/api.ts: API = ""
   ▼
Vercel (iad1)
   ├── Static: packages/web/dist        (Vite build, 635 modul)
   └── Function: api/index.py           (Python 3.12, numpy + scipy)
           │  HTTP REST + apikey header
           ▼
     Supabase PostgREST  →  tabel public.projects (JSONB)
```

**Mengapa REST, bukan koneksi Postgres langsung.** Function serverless tidak
bisa memakai connection string berisi password tanpa membocorkan rahasia dan
tanpa menghabiskan koneksi; PostgREST sudah tersedia di setiap proyek Supabase
dan cukup memakai kunci API.

**Mengapa mesin numerik di dalam repo API.** `api/_lib/engine/cengine/` adalah
salinan `packages/engineering-core/cengine/`. Vercel hanya memasang dependensi
Python dari `api/requirements.txt` dan hanya membawa berkas yang dirujuk
`includeFiles` di `vercel.json`, sehingga mesin harus berada di dalam `api/`.

---

## 4. Kunci dan variabel lingkungan

| Variabel | Nilai | Dipakai oleh | Aman untuk frontend? |
|---|---|---|---|
| `SUPABASE_URL` | `https://wvncqscywrhjznxbrxdj.supabase.co` | function | ya |
| `SUPABASE_ANON_KEY` | kunci legacy `anon` (JWT) | function | ya (peran `anon`, dibatasi RLS) |

Keduanya disimpan sebagai **encrypted env var** pada target
`production`, `preview`, dan `development`.

**Aturan yang tidak boleh dilanggar:**

- `service_role` dan `sb_secret_…` **tidak pernah** ditaruh di repo, di bundle
  frontend, atau di env var yang dapat dibaca klien. Kunci itu melewati RLS.
- Frontend **tidak** memakai Supabase secara langsung (`grep supabase` di
  `packages/web/src` kosong). Seluruh akses data lewat `/api/*`, sehingga
  kunci hanya hidup di sisi server.

**Mengapa kunci legacy `anon` (JWT), bukan `sb_publishable_…`.** PostgREST pada
proyek ini memverifikasi kunci JWT. Kunci `sb_publishable_…` bukan JWT dan
belum tentu diterima bila dikirim tanpa token pendamping. `api/_lib/store.py`
menangani keduanya: `apikey` selalu dikirim, `Authorization: Bearer` hanya
untuk kunci berformat JWT.

---

## 5. Basis data

Migrasi: `supabase/migrations/0001_init.sql` (juga dieksekusi lewat tool
migrasi Supabase, nama migrasi `init_projects_and_audit`).

| Tabel | Isi |
|---|---|
| `public.projects` | `id`, `name`, `owner`, `dimension`, `data` (jsonb), `version`, `parent_id`, `created_at`, `updated_at` |
| `public.audit_log` | `id`, `actor`, `action`, `entity`, `entity_id`, `detail` (jsonb), `created_at` |

- **RLS aktif** pada kedua tabel.
- Kebijakan `projects demo access` — peran `anon`, `authenticated`, semua
  perintah. Ini **mode demonstrasi**: siapa pun yang punya URL dan kunci dapat
  membaca/menulis. Ganti dengan kebijakan berbasis `auth.uid()` sebelum dipakai
  multi-pengguna sungguhan.
- Indeks: `(owner, updated_at desc)`, `name`, `parent_id`, dan GIN pada `data`.
- Pemicu `projects_touch_updated_at` memperbarui `updated_at` otomatis.
- `audit_log` bersifat append-only dari sisi kebijakan (insert + select).

Terverifikasi dengan query: 16 kolom pada 2 tabel, `relrowsecurity = true`,
3 kebijakan untuk peran `anon`.

---

## 6. Batasan yang harus dinyatakan terbuka

1. ~~Callback PostgREST belum diuji end-to-end.~~ **SELESAI — terbukti hidup.**
   Sandbox pengembangan memang tidak punya jalur HTTPS ke `*.supabase.co`, tetapi
   verifikasi dilakukan lewat `fetch_page` yang mengambil dari luar sandbox.
   Hasil nyata dari produksi:

   ```
   GET /api/health
   {"status":"ok","runtime":"vercel-serverless",
    "engine":"cengine (direct stiffness)",
    "storage":{"backend":"supabase-postgrest","status":"ok",
               "table":"projects","probe_rows":0}}
   ```

   `status: "ok"` berarti function Vercel berhasil membaca tabel `projects`
   lewat PostgREST. Bukan `key_rejected`, bukan `table_missing`.
   Rute lain yang ikut diverifikasi di produksi: `/api/benchmark/` (7/7 lulus),
   `/api/sections/library` (17 penampang), `/api/standards` (7 standar),
   `/api/standards/active?codes=…`, dan `/api/projects`.
2. **Repo tertaut, tetapi auto-deploy dimatikan.** Koreksi terhadap catatan
   sebelumnya: integrasi GitHub **sudah terpasang**. Proyek kini memiliki
   `link` yang sah ke `akvisomr-eng/CIVILCONSTRUCT-3D-ENTERPRISE`
   (`repoId 1493692966`, `productionBranch: main`, `gitCredentialId
   cred_d20d54…`), ditambahkan 10:07 UTC.

   Yang mematikan auto-deploy adalah dua bendera pada
   `gitProviderOptions`:

   | Bendera | Nilai | Akibat |
   |---|---|---|
   | `createDeployments` | `"disabled"` | Vercel tidak membuat deployment dari event Git |
   | `disableRepositoryDispatchEvents` | `true` | Vercel tidak mendengar event push sama sekali |

   **Bukti empiris:** commit `f9bc1d4` di-push ke branch pada 10:03 UTC.
   Daftar deployment berisi tepat empat entri — semuanya dibuat manual lewat
   `create_deployment`. Tidak ada satu pun deployment yang lahir dari push.
   Saat itu deploy terakhir menyatakan SHA `fee9704` sementara branch sudah di
   `f9bc1d4`; saya lakukan deploy manual sehingga keduanya kembali sama.

   **Cara mengaktifkan:** di dasbor Vercel → Project Settings → Git →
   aktifkan *Deploy on push* / "Create deployments from Git". Connector Vercel
   yang tersedia tidak mengekspos `gitProviderOptions` (tidak ada tool update
   untuknya), jadi ini langkah manual satu kali di dasbor.
3. **Selama auto-deploy mati**, setiap rilis perlu `create_deployment` dengan
   `git_source` menunjuk commit yang diinginkan.
4. **Satu deployment percobaan berstatus ERROR** (`dpl_WBjBMDc6…`,
   `missing_lock_file`) sejak sebelum deploy Git berhasil. Itu deploy uji
   berbasis file, bukan deploy produksi. Produksi aktif adalah
   `dpl_DekA3rEEMu7rv6PTrfwduYXQgmey` (commit `9a61bd2`).
   Riwayat: `dpl_AxCM9vsTKviWeKMvBgeHhY5ADQnF` (commit `8070431`) READY lebih
   dulu, digantikan `dpl_6PgL3EcAdYcXZaExKD7vww2Gb7dY` (commit `8eaca00`), digantikan
   `dpl_H5EZ38CcPQmdqYFQaU354PpZwziW` (commit `fee9704`), lalu digantikan
   deployment di atas.
5. **Deployment berumur 30 hari** menurut pengaturan akun
   (`deploymentExpiration.expirationDays: 30`).
6. **Region tunggal `iad1`.** Latensi dari Indonesia tinggi; Supabase berada di
   `ap-northeast-1`. Function dapat dipindah dengan
   `"regions": ["sin1"]` bila perlu. Catatan: pemindahan region adalah
   keputusan produk (biaya dan letak pengguna), jadi belum dilakukan.
7. ~~Bundle frontend 1,15 MB.~~ **SELESAI** — chunk awal kini 245 kB. Lihat §11.
8. **`memory` pada `vercel.json` diabaikan** karena penagihan Active CPU —
   sudah dihapus agar tidak menyesatkan.

---

## 7. Diagnosa

Periksa `/api/health`:

```json
{ "status": "ok",
  "storage": { "backend": "supabase-postgrest", "status": "ok", "probe_rows": 0 } }
```

| Nilai `storage.status` | Arti | Tindakan |
|---|---|---|
| `ok` | Tabel terbaca | tidak ada |
| `unconfigured` | `SUPABASE_URL` / `SUPABASE_ANON_KEY` kosong | set env var, deploy ulang |
| `key_rejected` | 401/403 dari PostgREST | ganti ke kunci `anon` JWT proyek ini |
| `table_missing` | 404 | jalankan `0001_init.sql` |
| `error` | galat jaringan lain | periksa `detail` dan `hint` |

Setelah mengubah env var, **deploy ulang** — env tidak berlaku surut pada
deployment yang sudah jadi.

**Bukti yang sudah ada vs belum.** Deployment ini membuktikan function Python
terbangun dan berjalan (`lambdaRuntimeStats: {"python":1}`,
`status: READY`). Yang **belum** terbukti adalah panggilan balik dari function
ke PostgREST, karena sandbox pengembangan tidak punya jalur TLS ke
`*.supabase.co`. Untuk menutup celah ini, cukup buka `/api/health` sekali dari
jaringan biasa, lalu cocokkan `storage.status` dengan tabel di atas.

---

## 8. Perintah yang berguna

```bash
# verifikasi lokal penuh
make test            # pytest cengine
make smoke           # 51 asersi UI (jsdom)
make print-check     # 21 asersi Pusat Cetak
make build           # tsc + vite build

# uji handler serverless tanpa Vercel
cd api && python3 -m http.server 8100   # atau jalankan api/index.py lewat WSGI adapter

# status repo
git log --oneline -5
git status --short
```

---

## 9. Yang masih terbuka

- ~~Verifikasi `/api/health` di production.~~ **SELESAI**, lihat §13.
- Aktifkan *Deploy on push* di dasbor Vercel (Settings → Git). Repo sudah
  tertaut; hanya bendera `gitProviderOptions` yang masih mematikannya. Lihat
  §6 butir 2.
- Ganti kebijakan RLS `anon` dengan kebijakan berbasis pengguna sebelum rilis
  nyata.
- Optimasi ukuran bundle — **selesai**, lihat §11.
- Pin versi Python — **selesai**, lihat §12.
- Cache header pada fungsi API — **kode selesai, verifikasi belum tuntas.**
  Handler dan `vercel.json` kini sepakat mengirim
  `no-store, no-cache, max-age=0, must-revalidate`, tetapi URL polos
  `/api/projects` masih menyajikan data terhapus. Tidak dapat dipisahkan dari
  sandbox apakah ini cache edge atau cache alat uji. Butuh `curl -I` di luar
  sandbox; lihat §13.
- Pemindahan region function ke `sin1` (keputusan produk, belum diambil).

## 10. Perbaikan register standar (selesai)

Register standar sebelumnya memuat tiga cacat data; kini diperbaiki dan dijaga
oleh tes. Ketiganya cacat keselamatan desain, bukan sekadar kosmetik, karena
rujukan kode yang salah mengarahkan pengguna ke pasal yang salah.

| Sebelum | Sesudah |
|---|---|
| SNI 1726 = "Beban … (Loading)", edisi 2018 | SNI 1726 = ketahanan gempa, **2019** |
| SNI 1727 = ketahanan gempa (Seismic), edisi 2020 | SNI 1727 = beban desain minimum (ASCE 7-16), **2020** |
| SNI 1729 = baja, edisi 2018 | SNI 1729 = baja, **2020** (AISC 360-16) |
| SNI 8460 = "pengujian kuat tekan beton" | SNI 8460 = **persyaratan perancangan geoteknik** |

Catatan verifikasi: SNI 1726:2018 dan SNI 1729:2018 **tidak pernah terbit**.
SNI 1727:2020 adalah revisi 1727:2013 dan mengacu ASCE 7-16, sedangkan beban
gempa diatur di SNI 1726 — bukan di 1727. SNI 2847:2019 mengadopsi
ACI 318M-14/ACI 318RM-14 secara modifikasi.

**Perbaikan UI yang ikut ditemukan:** tabel Register Standar tidak punya kolom
*Judul*, sehingga pengguna hanya melihat kode dan tidak punya cara memeriksa
apakah kodenya benar. Kolom *Judul* kini ada di `StandardsWorkspace` dan di
dokumen cetak S-01.

**Pengaman regresi:**

- `packages/engineering-core/tests/test_standards.py` — 10 tes; dibuktikan
  gagal (4) bila data lama dipulihkan, lulus (23 total) pada data benar.
- `scripts/smoke.mjs` +3 asersi (47 total).
- `scripts/print-check.mjs` +5 asersi (25 total).

## 11. Optimasi ukuran bundle (selesai)

### Masalah

Seluruh aplikasi, termasuk three.js, sebelumnya dibundel menjadi satu chunk
`index-*.js` sebesar **1 150 363 B (~1,1 MB)**. Setiap pengunjung mengunduh dan
mem-parse mesin 3D hanya untuk melihat daftar proyek.

### Penyebab dan perbaikan

`three`, `@react-three/fiber`, dan `@react-three/drei` hanya dipakai oleh
`src/components/MassingViewport3D.tsx`, yang dirender hanya ketika
`view === "massing"`. Tampilan awal aplikasi adalah `"proyek"`
(`App.tsx:57`), jadi viewport 3D tidak pernah diperlukan saat muat pertama.

Perbaikan: `MassingViewport3D` sekarang diimpor secara lazy.

```ts
const MassingViewport3D = lazy(() => import("./components/MassingViewport3D"));
// ...
<Suspense fallback={<div className="empty">Memuat mesin 3D…</div>}>
```

### Hasil

| | Sebelum | Sesudah |
|---|---|---|
| Chunk awal | 1 150 363 B | **245 520 B** (gzip 75,71 kB) |
| Chunk 3D | — (ikut chunk awal) | 904,81 kB, diunduh saat viewport dibuka |
| `modulepreload` di `index.html` | — | **0** |

Chunk awal menyusut **~78,7 %**.

### Jebakan: `manualChunks` justru merusak optimasi ini

Percobaan pertama menamai chunk three.js lewat `build.rollupOptions.output.manualChunks`.
Hasilnya menyesatkan: chunk `three-*.js` memang terpisah, **tetapi Vite tetap
menulis `<link rel="modulepreload" href="/assets/three-*.js">` di `index.html`**,
sehingga three.js kembali berada di jalur kritis muat pertama.

Sebabnya, chunk yang diberi nama eksplisit dianggap dependensi entry, sehingga
helper `__vite__mapDeps` menyertakannya. Rujukan ke three di offset ~131 chunk
index bukan `import` statis, melainkan daftar dependensi itu.

**Karena itu `manualChunks` sengaja tidak dipakai.** Code-splitting bawaan Vite
(cukup `lazy()`) menghasilkan hasil optimal: chunk awal 245 kB tanpa preload.
Komentar peringatan ada di `packages/web/vite.config.ts`, dan tiga asersi
regresi menjaga agar hal ini tidak terulang:

- chunk awal harus < 400 kB,
- `index.html` tidak boleh memuat `rel="modulepreload"`,
- chunk 3D harus terpisah dari chunk awal.

### Dampak pada pengujian

`smoke.mjs` dan `print-check.mjs` menjalankan hasil build di dalam jsdom. jsdom
**tidak mengeksekusi `<script type="module">`** dan tidak dapat mengunduh chunk
lazy, sehingga kedua skrip sebelumnya mengambil "file `.js` pertama" di
`dist/assets` — yang kini justru chunk 3D — dan gagal.

Loader tes kini memakai `scripts/bundle-flatten.mjs`, yang menggabungkan seluruh
chunk menjadi satu skrip klasik:

- tiap chunk dibungkus IIFE sendiri, karena nama minifed seperti `ve` hanya unik
  di dalam chunk-nya,
- `import`/`export` antar-chunk diubah menjadi referensi ke objek scope,
- urutan chunk mengikuti dependensi (siklus diputus sewaktu ditelusuri),
- skrip disuntikkan ke `<head>`, bukan `<body>`, agar `body.textContent` tidak
  tercemar sumber JS dan asersi teks tetap sahih.

Yang berubah hanya cara tes memuat kode; build produksi tetap ter-split.
Verifikasi: smoke **49/49**, print-check **25/25**, pytest **23**, `tsc` 0 galat.

## 12. Pin versi Python untuk fungsi serverless

Log build produksi memperingatkan:

```
No Python version specified in .python-version, pyproject.toml, or Pipfile.lock.
Using python version: 3.12
```

Artinya Vercel memakai Python default 3.12, bukan karena proyek memilihnya, dan
default itu **akan berubah** di masa depan. Solusinya `api/.python-version`
berisi `3.12` — diletakkan di `api/` (samping `api/index.py` dan
`api/requirements.txt`), karena Vercel menyelesaikan pin versi Python relatif
terhadap direktori fungsi root, bukan root repo. File `/.python-version` di root
repo tetap dipertahankan untuk tooling lokal.

Diverifikasi lewat log build `dpl_DekA3rEEMu7rv6PTrfwduYXQgmey`: peringatan
hilang dan tertulis `Using Python 3.12 from api/.python-version`.

## 13. Verifikasi produksi langsung (bukti, bukan asumsi)

Sandbox pengembangan tidak punya jalur jaringan ke `*.vercel.app` maupun
`*.supabase.co` (egress diblokir). Karena itu semua klaim "produksi berjalan"
sebelumnya hanya bersandar pada status deployment Vercel, bukan pada respons
aplikasi. Verifikasi nyata akhirnya dilakukan lewat alat pengambil halaman yang
berjalan di luar sandbox.

### Yang sungguh terbukti

| Rute | Hasil nyata |
|---|---|
| `/api/health` | `status: ok`, `runtime: vercel-serverless`, `storage.status: ok`, `probe_rows: 0` |
| `/api/benchmark/` | `all_passed: true`, 7/7 lulus, galat relatif hingga 2,6e-16 |
| `/api/sections/library` | 17 penampang (W, HEA/HEB, UB/UC, C, L, RHS/SHS, CHS) |
| `/api/standards` | 7 standar, edisi sudah benar (1726:2019, 1727:2020, 1729:2020, 2847:2019, 8460:2017) |
| `/api/standards/active?codes=…` | menyaring sesuai kode yang diminta |
| `/api/projects` | membaca tabel `projects` lewat PostgREST |

Artinya: solver direct-stiffness, registri penampang, registri standar, dan
lapisan penyimpanan Supabase **benar-benar berjalan di produksi** — bukan stub.

Catatan penting: `/api/standards/active` tanpa parameter mengembalikan `[]`.
Itu **bukan bug** — fungsinya menyaring `codes` yang diminta, dan tanpa kode
tidak ada yang lolos. Perilaku ini sengaja: rute itu untuk mengambil standar
tertentu, sedangkan daftar lengkap ada di `/api/standards`.

### Bug yang ditemukan justru lewat verifikasi ini

Setelah satu baris uji dihapus dari tabel `projects`, `/api/health` **masih**
melaporkan `probe_rows: 1`. Dengan parameter pembeda (`?cb=991`) angkanya
berubah menjadi `probe_rows: 0`.

Penyebabnya: `Cache-Control: no-store` dideklarasikan di `vercel.json` pada
aturan `headers` untuk `source: /api/(.*)`, tetapi aturan itu **tidak sampai ke
fungsi Python** — respons dari serverless function di-cache di edge. Akibatnya
data proyek pengguna bisa tampil basi (proyek yang baru dihapus masih muncul,
proyek baru tidak muncul) selama jendela cache.

Perbaikan: header dikirim oleh handler itu sendiri di `api/index.py`:

```python
self.send_header("Cache-Control", "no-store, max-age=0")
```

Tidak lagi bergantung pada konfigurasi platform. Diuji lokal dengan memeriksa
header yang benar-benar terkirim (`_json` dipanggil dengan mock), dan akan
diverifikasi ulang di produksi setelah deploy.

### Status akhir masalah cache: sebagian terselesaikan, satu bagian belum

Perlu dinyatakan jujur, karena ini belum tuntas sepenuhnya.

**Yang sudah benar.** Handler kini mengirim
`Cache-Control: no-store, no-cache, max-age=0, must-revalidate` pada setiap
respons, dan `vercel.json` mendeklarasikan nilai yang sama. Keduanya dijaga
`tests/test_api_headers.py` (5 tes) agar tidak menyimpang. Deployment
`dpl_BNgkkqre6TYqA7vDThANo9PsFcGh` (commit `ef81094`) sudah membawa header itu.

**Yang masih terbukti.** `GET /api/projects` pada URL **polos** masih
mengembalikan proyek yang sudah dihapus dari Supabase, sementara:

| Permintaan | Hasil | Tafsir |
|---|---|---|
| `/api/projects` | proyek terhapus muncul | salinan basi disajikan |
| `/api/projects?` (query kosong) | `[]` | benar |
| `/api/projects?fresh=1` | `[]` | benar |

Artinya penyajian basi **bergantung pada URL**, bukan pada isi data: hanya URL
tanpa query string yang terkena.

**Yang belum dapat dipastikan dari sandbox.** Saya tidak bisa memisahkan dua
kemungkinan ini tanpa informasi header respons:

1. edge Vercel masih memegang salinan `200` lama dan menyajikannya hanya pada
   URL kanonik;
2. alat pengambil halaman yang saya pakai menyimpan sendiri hasil URL polos,
   sementara URL dengan query dianggap kunci berbeda.

Keduanya menghasilkan gejala yang sama persis dari sini, dan `fetch_page`
tidak memberi header respons, jadi tidak ada cara membedakannya lewat alat ini.
Egress sandbox ke `*.vercel.app` diblokir sehingga `curl -I` tidak mungkin.

**Dampak nyata.** Kalau (1) yang benar, pengguna bisa melihat daftar proyek
basi di aplikasi pada permintaan pertama setelah perubahan data. Kalau (2),
produksi sebenarnya sudah benar dan gejalanya artefak pengujian.

**Cara memastikan (butuh satu langkah di luar sandbox):**

```bash
curl -sSI https://civilconstruct-3d-enterprise.vercel.app/api/projects
# periksa: x-vercel-cache: HIT|MISS|STALE, dan age:
# Bila HIT dengan age besar -> kemungkinan (1) benar.
```

Bila ternyata (1), penyelesaiannya bukan di kode aplikasi melainkan di lapisan
platform: purge cache deployment di dasbor Vercel, atau berhenti memakai rute
GET tanpa query untuk data yang berubah (misalnya menambahkan parameter versi
skema pada setiap permintaan daftar proyek).

### Pengaman cermin mesin

Fungsi serverless membundel **salinan** `cengine` di `api/_lib/engine/cengine`
lewat `includeFiles` di `vercel.json`. Salinan itu tidak diimpor oleh tes
mana pun, sehingga bisa menyimpang diam-diam — perbaikan solver yang masuk ke
sumber tidak akan sampai ke produksi, dan tak satu pun tes numerik akan gagal.

`packages/engineering-core/tests/test_api_mirror.py` menutup celah itu:

- membandingkan daftar berkas `.py` (bytecode `__pycache__` diabaikan),
- memastikan setiap berkas identik secara byte (SHA-256),
- melaporkan berkas mana yang berbeda agar perbaikannya jelas,
- memastikan modul inti (`standards.py`, `structural/solver.py`, `sections.py`,
  `terrain.py`) ada di kedua sisi.

Tes ini juga diverifikasi **gagal** saat satu baris ditambahkan ke salinan,
lalu hijau lagi setelah dipulihkan — jadi ia benar-benar menjaga, bukan selalu
lulus.

Total tes Python kini **30**.
