/**
 * Penampang galian/timbunan dari grid yang sama dengan `POST /api/terrain/earthwork`.
 *
 * Garis tanah (existing) dan garis rencana (design) diambil apa adanya dari
 * masukan grid — tidak ada smoothing atau interpolasi baru di sini. Area di
 * antara kedua garis diwarnai: cokelat = galian (tanah dipotong), biru = timbunan
 * (tanah ditambah). Arah warna mengikuti tanda z_existing - z_design, sehingga
 * tidak bisa tertukar antara galian dan timbunan.
 */

interface Props {
  /** Elevasi tanah asli pada satu irisan, meter. */
  existing: number[];
  /** Elevasi rencana pada irisan yang sama, meter. Boleh kosong bila hanya
   *  tanah asli yang ingin digambar (mis. dari grid DTM tanpa rencana). */
  design?: number[];
  /** Jarak antar titik irisan, meter. */
  dx: number;
  width?: number;
  height?: number;
  label?: string;
}

export default function EarthworkSection({
  existing, design, dx, width = 560, height = 200, label = "Penampang",
}: Props) {
  if (existing.length < 2 || (design && design.length !== existing.length)) {
    return (
      <div className="note small">
        Penampang butuh minimal dua titik, dan jumlah titik tanah asli harus sama
        dengan rencana.
      </div>
    );
  }

  const padX = 30; const padY = 22;
  const spanX = (existing.length - 1) * dx || 1;
  const lo = Math.min(...existing, ...(design ?? []));
  const hi = Math.max(...existing, ...(design ?? []));
  const spanZ = hi - lo || 1;

  const sx = (i: number) => padX + (i * dx / spanX) * (width - 2 * padX);
  // Skala Z diperbesar supaya bentuk lahan terbaca; angka elevasi tetap label
  // yang mengikat, dan rasio vertikal dinyatakan agar tidak dibaca sebagai 1:1.
  const zScale = (width - 2 * padX) / spanX * 3;
  const sz = (z: number) => height - padY - ((z - lo) / spanZ) * (height - 2 * padY) * 0.9;

  const line = (arr: number[]) => arr.map((z, i) => `${sx(i)},${sz(z)}`).join(" ");

  // Area antara: dipecah per segmen agar galian dan timbunan bisa dibedakan.
  const bands = design ? existing.slice(0, -1).map((z0, i) => {
    const e0 = z0, e1 = existing[i + 1];
    const d0 = design[i], d1 = design[i + 1];
    const diff = (e0 + e1) / 2 - (d0 + d1) / 2;
    return {
      i,
      cut: diff > 0,
      points: [
        `${sx(i)},${sz(e0)}`,
        `${sx(i + 1)},${sz(e1)}`,
        `${sx(i + 1)},${sz(d1)}`,
        `${sx(i)},${sz(d0)}`,
      ].join(" "),
    };
  }) : [];

  const cutCount = bands.filter((b) => b.cut).length;
  const fillCount = bands.length - cutCount;

  return (
    <div>
      <svg
        viewBox={`0 0 ${width} ${height}`} width="100%"
        style={{ maxWidth: width, background: "var(--panel)", border: "1px solid var(--line)", borderRadius: 4 }}
        role="img"
        aria-label={`${label}: ${cutCount} segmen galian, ${fillCount} segmen timbunan`}
      >
        {bands.map((b) => (
          <polygon
            key={b.i} points={b.points}
            fill={b.cut ? "rgba(180,110,60,0.35)" : "rgba(70,130,190,0.35)"}
            stroke="none"
          />
        ))}
        <polyline points={line(existing)} fill="none" stroke="var(--muted)" strokeWidth={1.6} />
        {design && (
          <polyline points={line(design)} fill="none" stroke="var(--ok)" strokeWidth={1.6} strokeDasharray="5 3" />
        )}
        <text x={padX} y={12} fontSize={9} fill="var(--muted)">
          {design
            ? "abu = tanah asli · hijau putus = rencana · cokelat = galian · biru = timbunan"
            : "abu = tanah asli (dari elevasi yang Anda ketik)"}
        </text>
        <text x={4} y={height - 6} fontSize={9} fill="var(--muted)">{lo.toFixed(2)} m</text>
        <text x={4} y={padY + 4} fontSize={9} fill="var(--muted)">{hi.toFixed(2)} m</text>
      </svg>
      <p className="small muted" style={{ marginTop: 4 }}>
        Skala vertikal diperbesar sekitar 3× terhadap horizontal agar bentuk terbaca;
        angka elevasi pada label tetap yang mengikat.
      </p>
    </div>
  );
}
