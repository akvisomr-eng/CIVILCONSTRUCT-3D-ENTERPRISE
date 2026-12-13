/**
 * Katalog 30 MASTER APPLICATION WORKSPACES.
 *
 * Setiap workspace menyatakan status SEBENARNYA: tersedia, sebagian,
 * khusus visualisasi, atau direncanakan. Tidak ada tombol palsu: aksi hanya
 * ditampilkan bila memang ada fungsi nyata di baliknya.
 */

export type CenterView =
  | "proyek"
  | "model2d"
  | "massing"
  | "results"
  | "terrain"
  | "standards"
  | "bim-import"
  | "design-import"
  | "cad-export"
  | "foundation"
  | "hydraulics"
  | "schedule"
  | "fabrication"
  | "cost"
  | "twin"
  | "quality"
  | "hse"
  | "steel"
  | "concrete"
  | "ar"
  | "drone"
  | "copilot"
  | "sap"
  | "pengadaan"
  | "seismic"
  | "epm"
  | "survey"
  | "topography"
  | "site"
  | "geotech"
  | "road"
  | "bridge"
  | "structural"
  | "boq"
  | "estimation"
  | "price-master"
  | "rab"
  | "cetak"
  | "cetak";

export type WorkspaceStatus = "tersedia" | "sebagian" | "visualisasi" | "direncanakan";

export interface Workspace {
  no: number;
  id: string;
  /** Nama Indonesia */
  name: string;
  /** Nama asli pada spesifikasi produk */
  nameEn: string;
  group: string;
  status: WorkspaceStatus;
  summary: string;
  /** Kapabilitas yang benar-benar berjalan hari ini */
  done: string[];
  /** Yang belum ada — dinyatakan terbuka */
  gaps: string[];
  /** Layar nyata yang dapat dibuka */
  view?: CenterView;
  /** Data demonstrasi sintetis yang dapat dimuat */
  demoId?: string;
}

export const STATUS_LABEL: Record<WorkspaceStatus, string> = {
  tersedia: "Tersedia",
  sebagian: "Sebagian",
  visualisasi: "Visualisasi",
  direncanakan: "Direncanakan",
};

export const STATUS_ORDER: WorkspaceStatus[] = ["tersedia", "sebagian", "visualisasi", "direncanakan"];

export const WORKSPACES: Workspace[] = [
  {
    no: 1,
    id: "epm",
    name: "Manajemen Proyek Perusahaan",
    nameEn: "Enterprise Project Management",
    group: "Manajemen & Data",
    status: "sebagian",
    summary:
      "Penyimpanan proyek + RBAC 4 peran + isolasi organisasi + jejak audit append-only. Data proyek memuat model struktur dan hasil analisis.",
    done: [
      "Simpan/buka/versi/hapus proyek ke basis data",
      "Riwayat versi (version + parent_id)",
      "Model struktur dan hasil solver ikut tersimpan",
      "Peran & izin: viewer, engineer, admin, owner (deny by default)",
      "Penegakan izin pada tulis dan hapus proyek (401/403 sebelum 503)",
      "Isolasi tenant: data organisasi lain tidak dapat disentuh",
      "Jejak audit append-only: penolakan akses pun dicatat",
      "Register peran & identitas efektif dapat dibaca di /api/epm/*",
      "Layar EPM: identitas, register peran, daftar proyek, riwayat versi, anggota, jejak audit",
      "Riwayat versi dapat DIBACA lewat GET /api/projects/{id}/versions (sebelumnya hanya bisa ditulis)",
      "Tingkat kepercayaan identitas dinyatakan: header tanpa token ditandai 'belum terverifikasi'",
      "Patroli isolasi tenant: entitas tanpa organization_id dihitung pelanggaran",
    ],
    gaps: [
      "Login sungguhan (identitas kini lewat header, belum lewat Supabase Auth)",
      "Penyimpanan anggota organisasi (validasi sudah ada, tabel belum)",
      "Berbagi proyek antar-organisasi",
      "Alur persetujuan & tanda tangan elektronik",
    ],
    view: "epm",
  },
  {
    no: 2,
    id: "survey",
    name: "Survei Tanah & Rekayasa Geospasial",
    nameEn: "Land Surveying and Geospatial Engineering",
    group: "Survei & Lahan",
    status: "sebagian",
    summary:
      "Batas lahan (luas shoelace + keliling) dan statistik elevasi titik ukur dari data yang Anda masukkan; koordinat lokal tanpa proyeksi peta.",
    done: [
      "Batas lahan: luas (shoelace) + keliling dari titik yang Anda isi",
      "Statistik elevasi titik ukur (min/maks/rata-rata/beda tinggi)",
      "Layar survei tersendiri — bukan lagi menumpang layar galian/timbunan",
    ],
    gaps: [
      "Impor GNSS/total station (CSV/NMEA) belum ada",
      "Proyeksi peta (UTM/geografis) & koreksi geoid belum ada",
      "Reduksi sudut-jarak dan hitung perataan (least squares) belum ada",
    ],
    view: "survey",
  },
  {
    no: 3,
    id: "topography",
    name: "Topografi & Pemodelan Terrain Digital",
    nameEn: "Topography and Digital Terrain Modeling",
    group: "Survei & Lahan",
    status: "sebagian",
    summary: "DTM grid dengan kontur berlapis (marching squares) dan peta kemiringan (gradien terpusat), ditampilkan di layar.",
    done: [
      "DTM grid (nx × ny) dengan statistik elevasi",
      "Kontur berlapis + panjang total per level, tampil di layar",
      "Peta kemiringan per titik dan kemiringan maks/rata-rata",
      "Layar topografi tersendiri — bukan lagi layar galian/timbunan",
    ],
    gaps: [
      "Profil memanjang/melintang belum ada",
      "DSM/TIN tak teratur dan impor point cloud (LAS/LAZ) belum ada",
      "Analisis pandangan dan volumetri berbasis TIN belum ada",
    ],
    view: "topography",
  },
  {
    no: 4,
    id: "site",
    name: "Rekayasa Sipil & Pengembangan Lahan",
    nameEn: "Civil Engineering and Site Development",
    group: "Survei & Lahan",
    status: "sebagian",
    summary: "Neraca tanah tapak dari parameter rencana Anda: elevasi pad, kemiringan lereng, dan jarak grid — galian/timbunan dihitung terhadap tanah asli.",
    done: [
      "Rencana tapak dibentuk dari parameter (elevasi pad + kemiringan %)",
      "Neraca galian/timbunan/net dengan penjelasan arti tanda",
      "Layar pengembangan lahan tersendiri — bukan lagi layar survei",
    ],
    gaps: [
      "Jaringan drainase, jalan masuk, dan pekerjaan tanah bertahap belum ada",
      "Pemadatan/penurunan tanah dan faktor gembur (bulking) belum ada",
      "Penentuan lokasi borrow/disposal belum ada",
    ],
    view: "site",
    demoId: "road_earthwork",
  },
  {
    no: 5,
    id: "cad2d",
    name: "Drafting CAD 2D",
    nameEn: "CAD 2D Drafting",
    group: "CAD & BIM",
    status: "sebagian",
    summary:
      "Mesin geometri CAD berjalan: primitif, offset, trim, fillet, extend, layer, dimensi, snap, riwayat undo/redo, dan ekspor DXF lewat /api/cad2d/*.",
    done: [
      "Penampil 2D to-scale (bukan drafting)",
      "Primitif: garis, polyline (tertutup/terbuka), busur, lingkaran",
      "Offset kiri/kanan sejajar, trim di antara dua potong, extend ke batas",
      "Fillet dua ruas garis dengan titik singgung & pusat busur",
      "Layer: warna, kunci, dan beku (layer beku menolak penulisan)",
      "Dimensi linier dengan teks terukur & offset",
      "Snap: ujung, persilangan, tengah, pusat, grid — dengan prioritas tetap",
      "Undo/redo berbasis snapshot dengan batas riwayat",
      "Extent gambar yang benar untuk busur (bukan lingkaran penuh)",
      "Ekspor DXF R12 (AC1009) yang terbaca CAD: polyline, garis, busur, teks, layer, dimensi",
    ],
    gaps: [
      "Editor grafis interaktif — kini mesin lewat API, belum UI gambar",
      "Ekspor DWG (biner Autodesk) — hanya DXF yang tersedia",
      "Hatch/arsir dan pattern material",
      "Spline, ellips, blok & atribut, xref",
      "Skala cetak & tata letak lembar",
      "Dimension style (panah, teks, toleransi) yang dapat diatur",
    ],
    view: "cad-export",
  },
  {
    no: 6,
    id: "parametric3d",
    name: "Pemodelan 3D Parametrik",
    nameEn: "Parametric 3D Modeling",
    group: "CAD & BIM",
    status: "sebagian",
    summary:
      "Padatan 3D dibangkitkan otomatis dari parameter model (dimensi penampang, koordinat nodal, elevasi lantai).",
    done: ["Padatan kolom/balok dari penampang sebenarnya", "Elevasi lantai & pelat", "Kamera orbit 3D"],
    gaps: ["Pengeditan parametrik interaktif", "Ekstrusi/revolusi/loft/boolean", "Kernel CAD (OpenCascade) belum terhubung"],
    view: "massing",
    demoId: "space_frame_3d",
  },
  {
    no: 7,
    id: "bim",
    name: "Arsitektur BIM",
    nameEn: "BIM Architecture",
    group: "CAD & BIM",
    status: "sebagian",
    summary:
      "Entitas BIM ber-atribut (dinding, pintu, jendela, pelat, atap, tangga, level, grid) dengan jadwal material, denah, potongan, clash detection, pemetaan kelas IFC4, dan impor berkas IFC STEP lewat /api/bim/*.",
    done: [
      "Massing 3D dari model struktur",
      "Label elevasi lantai",
      "Entitas dinding/pintu/jendela/pelat/atap/tangga ber-atribut",
      "Level & grid sebagai entitas bername",
      "Validasi bukaan: keluar dinding, menimpa, lebih tinggi dari dinding",
      "Jadwal material per level & per material (volume m³, luas m², jumlah)",
      "Denah potong per level dengan bukaan terpotong",
      "Potongan vertikal dengan elevasi dasar & puncak",
      "Clash detection: membedakan sambungan, tembus, dan berdekatan",
      "Pemetaan kelas IFC4 beserta atribut",
      "Impor berkas IFC4 STEP (.ifc) nyata: profil swept solid, satuan mm/cm/m, elevasi lantai, bukaan dari void",
      "Rekap hasil impor: satuan terdeteksi, jumlah dinding/pelat/atap, elemen yang dilewati dihitung",
      "Model bangunan demonstrasi 2 lantai (SINTETIS)",
    ],
    gaps: [
      "Ekspor balik model ke berkas .ifc (impor sudah; tulis STEP belum)",
      "Solid modeling presisi (bukaan sebagai potongan volume)",
      "Join otomatis sudut dinding",
      "Penggambaran denah/potongan menjadi gambar CAD",
      "Clash antar-disiplin (MEP vs struktur vs arsitektur)",
      "Penyuntingan model di layar 3D (kini lewat API)",
      "Kolom, balok arsitektur, dan kusen",
    ],
    view: "bim-import",
  },
  {
    no: 8,
    id: "structural",
    name: "Rekayasa Struktur",
    nameEn: "Structural Engineering",
    group: "Struktur",
    status: "tersedia",
    summary:
      "Pemodelan rangka 2D/3D, material, penampang, tumpuan, dan beban. Analisis langsung dengan metode kekakuan.",
    done: [
      "Rangka & truss 2D dan 3D",
      "Material beton/baja dengan E, ν, ρ, fy",
      "Beban UDL & nodal, berat sendiri opsional",
      "Reaksi, gaya batang, perpindahan",
    ],
    gaps: ["Pelepasan ujung (release) & sendi internal", "Pelat/shell", "Pemeriksaan desain kode"],
    view: "structural",
    demoId: "three_story_commercial",
  },
  {
    no: 9,
    id: "steel",
    name: "Rekayasa Struktur Baja",
    nameEn: "Steel Structure Engineering",
    group: "Struktur",
    status: "sebagian",
    summary:
      "17 profil baja + pemeriksaan SNI 1729:2020: tarik (D2), tekan (E3), lentur (F2), geser (G2) lewat /api/design/steel.",
    done: [
      "17 profil + penampang kustom",
      "Sifat penampang dari geometri (paralel-axis)",
      "Dipasok ke solver",
      "Tarik D2: leleh bruto & patah netto (φ 0.90 / 0.75)",
      "Tekan E3: cabang inelastis 0.658^(Fy/Fe) dan elastis 0.877·Fe",
      "Lentur F2: zona plastis, transisi, elastis dengan Lp/Lr",
      "Geser G2: Cv leleh vs tekuk badan",
      "Layar baja: pilih profil dari library, Zx diisi pengguna, hasil D2/E3/F2/G2 per pasal",
    ],
    gaps: [
      "Tekuk lokal elemen (klasifikasi penampang) — kini dianggap kompak",
      "Sambungan, baut, las (Bab J)",
      "Interaksi aksial–lentur (Bab H1)",
      "Torsi, tekuk torsi-lateral kasus khusus",
      "Daftar potong & gambar fabrikasi",
    ],
    demoId: "steel_warehouse",
    view: "steel",
  },
  {
    no: 10,
    id: "rc",
    name: "Rekayasa Beton Bertulang",
    nameEn: "Reinforced Concrete Engineering",
    group: "Struktur",
    status: "sebagian",
    summary:
      "Desain balok & geser pons SNI 2847:2019 lewat /api/design/concrete dan /api/design/punching; penulangan otomatis belum ada.",
    done: [
      "Material beton untuk analisis elastis",
      "Penampang persegi",
      "Lentur 22.2: blok tegangan persegi, β1, φMn, regangan tarik εt",
      "Peringatan eksplisit untuk penampang over-reinforced & transisi",
      "Geser 22.5: Vc = 0.17√fc'·bw·d, Vs sengkang, batas 0.66√fc'",
      "Geser pons 22.6: tiga ekspresi vc, bo keliling kritis",
      "Modulus elastisitas Ec (19.2.2.1)",
      "Layar beton: lentur 22.2, geser balok 22.5 dengan sengkang (kaki × Ø @jarak), dan geser pons 22.6 — semuanya per pasal SNI",
      "Penampang penulangan digambar berskala dari masukan; jarak bersih antar batang diperiksa (batang bertumpuk = tidak bisa dituang)",
      "Gaya pons diketik kN dan dikonversi di rute; sebelum perbaikan terbaca 10^3 terlalu kecil sehingga rasio tampak 0,0002",
    ],
    gaps: [
      "Tulangan rangkap & penampang T",
      "Kolom dan interaksi P–M (22.4)",
      "Torsi (22.7)",
      "Panjang penyaluran, sambungan, kait (Bab 25)",
      "Detail kegempaan (Bab 18)",
      "Bar bending schedule otomatis",
    ],
    demoId: "two_story_rc_house",
    view: "concrete",
  },
  {
    no: 11,
    id: "geotech",
    name: "Rekayasa Geoteknik",
    nameEn: "Geotechnical Engineering",
    group: "Struktur",
    status: "sebagian",
    summary:
      "Tekanan tanah Rankine, daya dukung Terzaghi, penurunan elastis, dan stabilitas lereng tak hingga lewat /api/geotech/*.",
    done: [
      "Ka/Kp Rankine & resultan Pa per meter",
      "Kasus muka tanah miring",
      "Beban permukaan (surcharge) & tekanan hidrostatis",
      "Daya dukung Terzaghi: jalur, persegi, lingkaran",
      "Penurunan elastis (faktor pengaruh bentuk)",
      "Stabilitas lereng tak hingga, kering & terendam",
      "Kapasitas tiang dari tahanan satuan yang diinput pengguna",
      "Layar daya dukung Terzaghi: kapasitas izin, faktor Nc/Nq/Nγ, rincian per suku",
    ],
    gaps: [
      "Log bor, SPT, CPT — belum ada basis data penyelidikan",
      "Korelasi SPT/CPT ke parameter tanah (sengaja tidak dikarang)",
      "Konsolidasi primer & sekunder",
      "Stabilitas lereng umum (irisan Bishop/Spenser)",
      "Likuifaksi & amplifikasi gempa",
      "Potongan 3D lapisan tanah",
    ],
    demoId: "retaining_wall",
    view: "geotech",
  },
  {
    no: 12,
    id: "foundation",
    name: "Rekayasa Pondasi",
    nameEn: "Foundation Engineering",
    group: "Struktur",
    status: "sebagian",
    summary:
      "Pondasi telapak (daya dukung + penurunan + geser pons), tiang tunggal, dan grup tiang (efisiensi Converse-Labarre vs keruntuhan blok); rakit belum ada.",
    done: [
      "Representasi tumpuan jepit/sendi pada model",
      "Daya dukung telapak: Terzaghi jalur/persegi/lingkaran dengan SF",
      "Penurunan elastis telapak (fleksibel & kaku)",
      "Geser pons telapak (SNI 2847 22.6)",
      "Kapasitas tiang tunggal dari tahanan selimut & ujung",
      "Layar fondasi: daya dukung dangkal, tiang tunggal & grup tiang dengan input parameter tanah pengguna",
      "Grup tiang: efisiensi Converse-Labarre & keruntuhan blok (yang menentukan diambil terkecil)",
    ],
    gaps: [
      "Pondasi rakit (mat) dan analisis tanah–struktur",
      "Penurunan grup tiang & distribusi beban per tiang",
      "Penurunan konsolidasi di bawah telapak",
      "Distribusi beban kolom ke tanah (bila > 1 kolom)",
      "Pile cap: geser pons & lentur",
    ],
    view: "foundation",
  },
  {
    no: 13,
    id: "fem",
    name: "Analisis Struktur & FEM",
    nameEn: "Structural Analysis and FEM",
    group: "Struktur",
    status: "tersedia",
    summary:
      "Metode kekakuan langsung 2D/3D tervalidasi 7/7 benchmark analitik, termasuk analisis modal massa konsisten.",
    done: [
      "Statik linear (2D/3D)",
      "Analisis modal (frekuensi & bentuk mode)",
      "Beban ekuivalen konsisten terdistribusi",
      "Tabel gaya batang, perpindahan, reaksi",
      "Diagram N/V/M & bentuk terdeformasi",
    ],
    gaps: ["Response spectrum & time-history", "P-Delta, tekuk, nonlinier", "Mesh pelat/shell"],
    view: "results",
    demoId: "space_frame_3d",
  },
  {
    no: 14,
    id: "dynamic",
    name: "Simulasi Gempa & Dinamik",
    nameEn: "Earthquake and Dynamic Simulation",
    group: "Struktur",
    status: "sebagian",
    summary: "Spektrum respons SNI 1726:2019, geser dasar statik & modal, partisipasi massa, dan simpangan antar-lantai. Riwayat waktu belum ada.",
    done: [
      "Frekuensi alami & bentuk mode",
      "Spektrum respons desain SNI 1726:2019 Pasal 6.4",
      "Geser dasar statik ekivalen V = Cs·W (Pasal 7.8.1.1)",
      "Partisipasi modal & geser dasar modal (SRSS)",
      "Simpangan antar-lantai dengan batas 0,020/0,015·h",
    ],
    gaps: [
      "Spektrum situs MCER dengan amplifikasi Fa/Fv",
      "Kombinasi dua arah 100 %/30 % (Pasal 7.9.2.1)",
      "Torsi bawaan & tak terduga (Pasal 7.8.4.3)",
      "CQC untuk mode berdekatan",
      "Analisis riwayat waktu",
    ],
    view: "seismic",
  },
  {
    no: 15,
    id: "bridge",
    name: "Rekayasa Jembatan",
    nameEn: "Bridge Engineering",
    group: "Infrastruktur",
    status: "sebagian",
    summary: "Model jembatan 4 bentang menerus sebagai rangka 2D yang dapat dianalisis; bukan modul jembatan khusus.",
    done: ["Model dek menerus 4 × 20 m", "Beban UDL lalu lintas (ilustratif)", "Analisis kekakuan penuh"],
    gaps: ["Gelagar/pier/abutment sebagai objek", "Beban garis & muatan kendaraan terpisah", "Bearing & sambungan ekspansi"],
    view: "bridge",
    demoId: "multi_span_bridge",
  },
  {
    no: 16,
    id: "road",
    name: "Rekayasa Jalan & Raya",
    nameEn: "Road and Highway Engineering",
    group: "Infrastruktur",
    status: "sebagian",
    summary: "Alinyemen horizontal (busur/SCS, superelevasi, jarak pandang henti, lengkung vertikal) dan pekerjaan tanah koridor. Lapis perkerasan belum ada.",
    done: [
      "Alinyemen dari koordinat titik: azimut, jarak, defleksi kiri/kanan",
      "Tikungan busur sederhana & spiral S–C–S (Ls, p, k, Ts, Lc)",
      "Jari-jari minimum & superelevasi AASHTO 2011 (e + f = V²/127R)",
      "Jarak pandang henti dengan gesek pengereman, tabel AASHTO sebagai lantai",
      "Lengkung vertikal cembung/cekung dari jarak pandang (A, K, L)",
      "Cut & fill koridor dari grid terain",
    ],
    gaps: ["Lapis perkerasan & tebal struktur jalan", "Drainase jalan & penampang melintang", "Keselarasan alinyemen 3D", "Kuantitas jalan"],
    view: "road",
    demoId: "road_earthwork",
  },
  {
    no: 17,
    id: "hydraulic",
    name: "Infrastruktur Hidraulik & Air",
    nameEn: "Hydraulic and Water Infrastructure",
    group: "Infrastruktur",
    status: "sebagian",
    summary:
      "Aliran saluran (Manning), gorong-gorong, drainase, dan kolam retensi dapat dihitung lewat /api/hydraulics/*.",
    done: [
      "Kapasitas saluran: persegi, trapesium, segitiga, lingkaran",
      "Kedalaman normal (bisection, terverifikasi round-trip)",
      "Kedalaman kritis & bilangan Froude (klasifikasi aliran)",
      "Gorong-gorong: kontrol inlet dan outlet, keduanya dilaporkan",
      "Debit puncak DAS kecil (metode rasional)",
      "Waktu konsentrasi Kirpich",
      "Volume tampungan kolam retensi",
    ],
    gaps: [
      "Pemodelan hidrolika tak-tunak (unsteady) seperti HEC-RAS",
      "Aliran berlapis & transisi rezim (hydraulic jump)",
      "Angkutan sedimen & gerusan di hilir gorong-gorong",
      "Jaringan drainase berkelindan (routing antar-node)",
      "Profil muka air (backwater) memanjang",
      "Intensitas hujan dari data stasiun — harus dari pengguna",
      "Visualisasi aliran",
    ],
    view: "hydraulics",
  },
  {
    no: 18,
    id: "fabrication",
    name: "Simulasi Fabrikasi & Perakitan",
    nameEn: "Fabrication and Assembly Simulation",
    group: "Produksi & Konstruksi",
    status: "sebagian",
    summary:
      "Bar bending schedule nyata: panjang potong memperhitungkan kait & bengkokan, massa per diameter, dan pemetaan potong ke batang standar.",
    done: [
      "Panjang potong tulangan (kait 90°/135°/180°, tekukan −2d)",
      "Daftar potong per diameter + massa (kg)",
      "Pemetaan potong ke batang standar (first-fit decreasing) + sisa",
      "Layar BBS: panjang potong, massa, dan pemetaan potong ke stok 6/9/12 m (first-fit decreasing)",
    ],
    gaps: [
      "Jadwal baut & las",
      "Urutan perakitan & exploded view",
      "Toleransi fabrikasi & cek benturan alat angkat",
      "Impor BBS dari gambar (masih input manual)",
    ],
    view: "fabrication",
  },
  {
    no: 19,
    id: "construction4d",
    name: "Simulasi Urutan Konstruksi (4D)",
    nameEn: "Construction Sequence Simulation",
    group: "Produksi & Konstruksi",
    status: "sebagian",
    summary:
      "Metode jalur kritis (CPM/PDM) berjalan untuk jadwal pengguna: FS/SS/FF/SF + lag, float, lintasan kritis, kurva-S, dan histogram sumber daya.",
    done: [
      "CPM/PDM penuh: FS, SS, FF, SF + lag/lead",
      "Total float & free float per aktivitas",
      "Lintasan kritis & durasi proyek",
      "Kurva-S (progres & biaya per periode)",
      "Histogram beban sumber daya",
      "Penolakan siklus dan preseden hilang (galat jelas, bukan hang)",
      "Layar 4D: tabel CPM (ES/EF/LS/LF, float), kurva-S biaya, histogram sumber daya",
    ],
    gaps: [
      "Tampilan animasi 4D tersambung ke geometri BIM (baru keluaran numerik & API)",
      "Kalender kerja, hari libur, dan shift",
      "Penyeimbangan sumber daya (resource leveling)",
      "Penugasan 3D per aktivitas (4D = jadwal + model)",
    ],
    view: "schedule",
  },
  {
    no: 20,
    id: "digitaltwin",
    name: "Digital Twin",
    nameEn: "Digital Twin",
    group: "Digital",
    status: "sebagian",
    summary:
      "Banding as-built vs desain dan evaluasi ambang batas berjalan dari data yang Anda kirim. Tidak ada sensor terhubung — modul tidak berpura-pura memilikinya.",
    done: [
      "Deviasi as-built vs desain (dx, dy, dz, planar, total) + tingkat keparahan",
      "Daftar tindak lanjut pemantauan terurut deviasi",
      "Evaluasi ambang peringatan/alarm per kanal + deteksi kanal tak termonitor",
      "Layar twin: deviasi dx/dy/dz, planar, total per titik beserta statusnya",
    ],
    gaps: [
      "Koneksi sensor / MQTT / riwayat waktu nyata (tidak ada perangkat terhubung)",
      "Penyimpanan deret waktu & dasbor pemantauan",
      "Kalibrasi model (update properti dari data terukur)",
      "Perbandingan otomatis terhadap BIM per elemen (kini per titik survei)",
    ],
    view: "twin",
  },
  {
    no: 21,
    id: "drone",
    name: "Integrasi Drone & Point Cloud",
    nameEn: "Drone and Point Cloud Integration",
    group: "Digital",
    status: "sebagian",
    summary:
      "Pengolahan point cloud yang Anda berikan: indikator kualitas, grid DTM (IDW) dengan volume galian/timbunan, dan rencana terbang. Tidak ada kendali drone maupun penerbangan.",
    done: [
      "Indikator kualitas cloud: kepadatan (titik/m²), cakupan, hitungan klasifikasi",
      "Grid DTM inverse-distance-weighting + volume galian/timbunan",
      "Rencana terbang: jarak jalur, jumlah jalur, panjang terbang, jumlah foto",
      "Jarak titik kueri ke cloud terdekat (cek deviasi)",
      "Layar drone: indikator kualitas point cloud, sebaran klasifikasi, putusan kerapatan",
    ],
    gaps: [
      "Pembacaan berkas LAS/LAZ/PCD biner (butuh pustaka khusus; titik harus dikirim sebagai data)",
      "Rekonstruksi mesh/triangulasi & orthofoto",
      "Kendali/telemetri drone dan rencana misi otomatis",
      "Akurasi absolut (RMSE GCP) — butuh titik kontrol",
    ],
    view: "drone",
  },
  {
    no: 22,
    id: "ar",
    name: "Rekayasa AR",
    nameEn: "AR Engineering",
    group: "Digital",
    status: "sebagian",
    summary:
      "Georeferensi lapangan berjalan: registrasi bidang dari titik kontrol, konversi dua arah, dan daftar penandaan. Render kamera AR tidak ada — tidak ada tombol palsu.",
    done: [
      "Registrasi homografi dari ≥4 titik kontrol (4 titik eksak, >4 kuasa-sedikit-kuadrat)",
      "Residu per titik + RMS, sehingga mutu registrasi terukur bukan diasumsikan",
      "Konversi dua arah lokal ↔ global",
      "Daftar penandaan: koordinat global, jarak & azimut dari alat ukur",
      "Cek penempatan terukur vs rencana dengan toleransi",
      "Penolakan titik kontrol segaris/berimpit dan nama ganda",
      "Layar AR: matriks registrasi, residu per titik kontrol, skala terhitung",
    ],
    gaps: [
      "Render kamera & pelacakan visual (butuh runtime AR di perangkat)",
      "Overlay model 3D di lapangan dan kalibrasi skala visual",
      "Deteksi penanda/marker otomatis",
      "Penyesuaian elevasi (registrasi kini bidang 2D plan)",
      "Impor langsung koordinat dari total station/GNSS",
    ],
    view: "ar",
  },
  {
    no: 23,
    id: "qs",
    name: "Quantity Surveying & BOQ",
    nameEn: "Quantity Surveying and BOQ",
    group: "Biaya & Mutu",
    status: "sebagian",
    summary:
      "Jadwal elemen (volume & berat) dihitung dari geometri nyata, dan BOQ dapat disusun dari basis data harga Anda sendiri.",
    done: [
      "Volume & berat per anggota dari A × L × ρ",
      "Layar BOQ: baris, volume, harga satuan, sumber & tanggal berlaku ditampilkan per baris",
      "Rekap per penampang (jadwal material)",
      "BOQ: volume × harga satuan dari harga bersumber (lihat #24)",
    ],
    gaps: [
      "Analisa harga satuan (AHSP) per item pekerjaan",
      "WBS & struktur rincian biaya",
      "Bekisting, besi tulangan, arsitektur",
      "Faktor susut/waste",
      "Tarik volume BIM → BOQ otomatis (kini volume diinput)",
    ],
    view: "boq",
  },
  {
    no: 24,
    id: "cost",
    name: "Estimasi Biaya Konstruksi",
    nameEn: "Construction Cost Estimation",
    group: "Biaya & Mutu",
    status: "sebagian",
    summary:
      "Aritmetika biaya berjalan di atas harga MILIK ANDA: harga tanpa sumber & tanggal ditolak, baris tanpa harga menggagalkan perhitungan, bukan dianggap nol.",
    done: [
      "Basis data harga wajib bersumber (AHSP/kontrak/penawaran) + tanggal berlaku",
      "BOQ: volume x harga satuan, rekap per satuan, overhead & pajak",
      "Analisis varians: PV, EV, AC, CV, SV, CPI, SPI",
      "Prakiraan biaya akhir (EAC/ETC/VAC) dengan asumsi dinyatakan",
    ],
    gaps: [
      "Analisa harga satuan (AHSP) lengkap: upah, bahan, alat per item",
      "Faktor lokasi/waktu dan indeks harga",
      "Integrasi otomatis volume BIM → BOQ (kini volume diinput)",
      "WBS, jadwal pembayaran, dan kurva biaya proyek tersimpan",
    ],
    view: "estimation",
  },
  {
    no: 25,
    id: "qc",
    name: "Kendali Mutu & Inspeksi",
    nameEn: "Quality Control and Inspection",
    group: "Biaya & Mutu",
    status: "sebagian",
    summary:
      "Status penerimaan dihitung, bukan diklaim: butir 'belum' tidak pernah dihitung lulus, dan checklist tidak bisa ditutup selama ada butir gagal/terbuka.",
    done: [
      "Ringkasan checklist inspeksi (lulus/gagal/belum) + vonis penerimaan",
      "Penolakan penutupan checklist bila masih ada butir gagal atau terbuka",
      "Uji terima sampling (rencana n/c dari pengguna)",
      "Terima/tolak kuat tekan beton terhadap kuat rencana (rata-rata & minimum)",
      "Layar mutu: status tiap butir, bukti, saksi, dan putusan mesin (tidak bisa ditutup bila ada gagal/belum)",
    ],
    gaps: [
      "Penyimpanan checklist & foto lapangan (baru keluaran perhitungan)",
      "Alur persetujuan/ttd pengawas",
      "Rencana sampling otomatis berbasis AQL",
      "Kriteria SNI lengkap (modul memakai kriteria sederhana yang dinyatakan terbuka)",
    ],
    view: "quality",
  },
  {
    no: 26,
    id: "hse",
    name: "Keselamatan, Kesehatan & Lingkungan",
    nameEn: "Health, Safety and Environment",
    group: "Biaya & Mutu",
    status: "sebagian",
    summary:
      "Register bahaya dengan matriks risiko 5×5 (skor, tingkat, tindakan wajib), penanda stop-work untuk risiko ekstrem, dan matriks APD per jenis pekerjaan.",
    done: [
      "Skor risiko 5×5: rendah/sedang/tinggi/ekstrem + tindakan wajib",
      "Pananda stop-work otomatis untuk risiko ekstrem",
      "Register bahaya terurut + rekap per tingkat",
      "Matriks APD per jenis pekerjaan",
      "Layar K3: matriks 5×5, skor, tingkat, pengendalian, dan penanda stop-work",
    ],
    gaps: [
      "JSA & izin kerja (permit to work)",
      "Statistik insiden & investigasi",
      "Kepatuhan lingkungan (limbah, debu, kebisingan)",
      "Penyimpanan register & riwayat (baru keluaran perhitungan)",
    ],
    view: "hse",
  },
  {
    no: 27,
    id: "copilot",
    name: "Kopilot AI Teknik",
    nameEn: "Engineering AI Copilot",
    group: "Kecerdasan & Dokumen",
    status: "sebagian",
    summary:
      "Analisis berbasis aturan (bukan model bahasa) yang hanya menyarankan: setiap keluaran diperiksa dan ditolak bila menyatakan struktur aman.",
    done: [
      "Pemeriksaan model: simpul/batang/material/penampang hilang, batang panjang nol",
      "Deteksi tumpuan hilang & mekanisme (matriks singular) sebagai temuan KRITIS",
      "Tinjau hasil solver: perpindahan, batang aksial/momen ekstrem, rekap reaksi",
      "Saran alternatif berbasis rasio lendutan, selalu dengan langkah hitung ulang",
      "Penjaga aturan produk: klaim 'aman/layak pakai' otomatis ditolak",
      "Layar kopilot: temuan berseverity dengan dasar & saran, penutup 'bukan persetujuan'",
    ],
    gaps: [
      "Penjelasan bahasa alami (tanpa LLM; repo ini tidak memuat model bahasa)",
      "Optimasi otomatis multi-variabel (hanya saran arah perbaikan)",
      "Pengetahuan standar per wilayah yang dapat dikutip",
      "Uji coba pada model pengguna nyata di luar contoh",
    ],
    view: "copilot",
  },
  {
    no: 28,
    id: "docs",
    name: "Dokumentasi Teknis & Pelaporan",
    nameEn: "Technical Documentation and Reporting",
    group: "Kecerdasan & Dokumen",
    status: "tersedia",
    summary:
      "Pusat cetak menghasilkan dokumen nyata dari data nyata: laporan perhitungan, tabel hasil, gambar denah berdimensi, dan jadwal BIM.",
    done: [
      "Laporan perhitungan + jejak asumsi",
      "Tabel gaya batang/perpindahan/reaksi",
      "Gambar denah umum berdimensi (SVG)",
      "Jadwal elemen BIM (volume & berat)",
      "Ekspor CSV & cetak A4",
    ],
    gaps: ["Gambar detail & penulangan", "Ekspor DXF/IFC/PDF server-side", "Tanda tangan & alur persetujuan"],
    view: "cetak",
  },
  {
    no: 29,
    id: "price-master",
    name: "Master Data Harga & AHSP",
    nameEn: "Price Master Data and Unit Price Analysis",
    group: "Biaya & Mutu",
    status: "sebagian",
    summary:
      "Gudang harga bahan, upah, alat, dan tarif angkutan milik Anda — wajib bersumber & bertanggal, dengan pemeriksaan umur harga.",
    done: [
      "Bahan (harga, satuan, massa jenis, susut), upah harian, sewa alat per jam",
      "Tarif angkutan per ton-km + biaya bongkar/muat",
      "Validasi wajib sumber & tanggal; kode ganda ditolak",
      "Pemeriksaan kesegaran harga: umur, batas, daftar harga basi",
      "Konversi berat angkutan dari satuan (kg, m³, liter) — tanpa menebak",
      "Riwayat versi append-only per organisasi (diff, siapa, kapan)",
      "Pemisahan tugas: engineer menyusun RAB, admin yang mengubah harga dasar",
    ],
    gaps: [
      "Impor CSV/Excel AHSP dan indeks harga wilayah",
      "Persetujuan (approval) perubahan harga berjenjang",
      "Katalog AHSP resmi Permen PUPR 8/2023 sebagai data awal",
      "Autentikasi sungguhan — identitas kini lewat header, bukan Supabase Auth",
    ],
    view: "price-master",
  },
  {
    no: 30,
    id: "rab",
    name: "Generator RAB",
    nameEn: "Automatic Cost Estimate Generator",
    group: "Biaya & Mutu",
    status: "sebagian",
    summary:
      "Susun RAB dari analisa harga satuan: koefisien AHSP × harga Anda × volume, dengan rekap WBS dan PPN. Pekerjaan tanpa volume dilaporkan, bukan dianggap nol.",
    done: [
      "HSP dari bahan + upah + alat + angkutan, dengan overhead",
      "Angkutan dihitung dari tonase nyata × jarak × tarif",
      "Volume per pekerjaan → jumlah; yang kosong ditandai 'belum diisi'",
      "Rekapitulasi per WBS dan PPN di atas subtotal",
      "Rincian tiap komponen HSP beserta sumber harganya",
      "Peringatan harga basi ikut terbawa ke RAB",
    ],
    gaps: [
      "Menyimpan RAB, versi, dan persetujuan",
      "Ekspor Excel/PDF dan format dokumen tender",
      "AHSP resmi bawaan + produktivitas lapangan per wilayah",
      "Eskalasi/indeks harga dan analisa terhadap RAP",
      "Tarik volume otomatis dari model BIM (#07/#23)",
    ],
    view: "rab",
  },
  {
    no: 31,
    id: "design-import",
    name: "Impor Desain Lantai",
    nameEn: "Floor Plan Import (DXF → 3D → BOQ → RAB)",
    group: "BIM & Model",
    status: "sebagian",
    summary:
      "Baca denah DXF, rangkai ruang tertutup, bangun model 3D, ambil kuantitas, lalu susun RAB dengan harga Anda sendiri. Berkas DWG ditolak dengan jalan keluarnya, bukan ditebak.",
    done: [
      "DXF ASCII dari CAD mana pun: LINE, LWPOLYLINE, POLYLINE, ARC, CIRCLE, TEXT/MTEXT",
      "BLOCK + INSERT (skala, rotasi) dan larik MINSERT ikut diperluas",
      "Satuan dari $INSUNITS (mm/cm/m/in/ft) atau ditentukan pengguna; tanpa satuan = ditolak",
      "Ruang tertutup dirangkai dari garis, toleransi snap dapat diatur",
      "Nama ruang dari teks di dalamnya; tanpa teks diberi nomor dan ditandai",
      "Garis yang tidak menutup dilaporkan beserta besar celahnya",
      "Dinding: tebal dari teks/parameter; tanpa tebal tidak dihitung dan dilaporkan",
      "Model 3D dinding + pelat dari geometri yang sama",
      "BOQ: luas lantai, volume dinding, luas plester",
      "RAB: BOQ × AHSP × master harga pengguna, overhead + PPN",
    ],
    gaps: [
      "Berkas DWG (biner, tertutup) — harus diekspor ke DXF lebih dulu",
      "Bukaan pintu/jendela belum dipotong dari luas dinding",
      "Atap, tangga, dan pembesian belum diambil dari gambar",
      "Multi-lantai dari beberapa berkas sekaligus",
      "Lapisan/konvensi dinding khusus per kantor (bisa diatur manual, belum tersimpan)",
    ],
    view: "design-import",
  },
  {
    no: 32,
    id: "sap",
    name: "Lembar Kerja SAP per Pekerjaan",
    nameEn: "SAP Work Package Sheet",
    group: "Produksi & Konstruksi",
    status: "sebagian",
    summary:
      "Satu pekerjaan, dua sisi: analisis struktur (kekuatan, beban, deformasi, tegangan, stabilitas, desain) dan pengelolaan proyek (anggaran, jadwal, biaya, progres).",
    done: [
      "SAP2000: status solver, deformasi maksimum, momen/geser/aksial desain terbesar",
      "SAP2000: rasio desain beton + pasal SNI 2847:2019 yang mengendalikan",
      "SAP PS: durasi jalur kritis, lintasan kritis, aktivitas tanpa cadangan waktu",
      "SAP PS: anggaran dari aktivitas + CPI/SPI dari earned value",
      "Sel yang belum punya mesin ditandai 'belum ada mesin', bukan dikosongkan",
      "Lembar bisa dicetak dan disimpan di peramban",
    ],
    gaps: [
      "Pengadaan (PO, termin vendor) belum punya mesin",
      "Arus kas & termin pembayaran belum punya mesin",
      "Histogram beban sumber daya belum dirakit per pekerjaan",
      "Stabilitas tekuk (buckling) belum dihitung lembar ini",
    ],
    view: "sap",
  },
  {
    no: 33,
    id: "pengadaan",
    name: "Pengadaan — Penawaran, PO, Penerimaan",
    nameEn: "Procurement — Offers, PO, Receipts",
    group: "Biaya & Produksi",
    status: "sebagian",
    summary:
      "Saring penawaran (termurah BELUM tentu menang), susun PO, rekonsiliasi penerimaan, termin pembayaran, dan arus kas pengadaan.",
    done: [
      "Penawaran ditolak dengan alasan tertulis: vendor belum terverifikasi, kedaluwarsa, atau qty tidak sanggup",
      "Pemenang = harga terendah di antara yang memenuhi syarat, bukan harga terendah keseluruhan",
      "PO: qty x harga pemenang + overhead + PPN, dengan rincian per vendor",
      "Penerimaan vs pesanan: kekurangan dilaporkan, PO tidak ditutup sebelum sisa jelas",
      "Termin pembayaran wajib berjumlah tepat 100%; residu pembulatan tidak hilang diam-diam",
      "Arus kas: komitmen (PO) vs realisasi, per bulan, terhadap tanggal acuan",
    ],
    gaps: [
      "Jadwal pengiriman bertahap (delivery schedule) belum ada",
      "Evaluasi vendor (kualitas, kinerja) sengaja tidak dinilai — keputusan manusia",
      "Retensi/jaminan pelaksanaan belum dihitung",
      "Integrasi PO ke jurnal keuangan belum ada",
    ],
    view: "pengadaan",
  },
];

export const WORKSPACE_GROUPS: string[] = Array.from(new Set(WORKSPACES.map((w) => w.group)));

export function workspaceStats() {
  const s = { tersedia: 0, sebagian: 0, visualisasi: 0, direncanakan: 0 } as Record<WorkspaceStatus, number>;
  WORKSPACES.forEach((w) => { s[w.status] += 1; });
  return s;
}
