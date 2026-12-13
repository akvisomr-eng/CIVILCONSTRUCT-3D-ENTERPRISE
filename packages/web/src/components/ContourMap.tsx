/**
 * Penggambar kontur dari keluaran `POST /api/terrain/dtm`.
 *
 * Semua garis di sini berasal dari marching squares di server — komponen ini
 * tidak menginterpolasi apa pun sendiri. Yang dikerjakan hanya memetakan
 * koordinat dunia (meter) ke layar dan memberi label elevasi.
 *
 * Skala sumbu X dan Y sengaja dibuat SAMA (isometrik). Kalau X dan Y berbeda
 * skala, bentuk lahan akan tampak lebih curam atau lebih landai daripada
 * kenyataan — gambar teknik yang menyesatkan lebih buruk daripada tanpa gambar.
 */

export interface ContourLevel {
  level: number;
  count: number;
  segments: number[][][];   // [[ [x1,y1], [x2,y2] ], ...]
}

export interface DtmResult {
  nx: number; ny: number; dx: number; dy: number;
  stats: { min: number; max: number; mean: number; range: number; n?: number };
  levels: ContourLevel[];
  slope: { max_deg: number; mean_deg: number; grid: number[][] };
  notes: string[];
}

interface Props {
  dtm: DtmResult;
  width?: number;
  height?: number;
}

export default function ContourMap({ dtm, width = 560, height = 420 }: Props) {
  const pad = 34;
  const worldW = (dtm.nx - 1) * dtm.dx;
  const worldH = (dtm.ny - 1) * dtm.dy;

  if (!(worldW > 0) || !(worldH > 0)) {
    return <div className="note small">Grid tidak punya luas: periksa nx, ny, dx, dy.</div>;
  }

  // Satu faktor skala untuk X dan Y: bentuk lahan tidak boleh dipelintir.
  const scale = Math.min((width - 2 * pad) / worldW, (height - 2 * pad) / worldH);
  const offX = pad + ((width - 2 * pad) - worldW * scale) / 2;
  const offY = pad + ((height - 2 * pad) - worldH * scale) / 2;

  const px = (x: number) => offX + x * scale;
  // Sumbu Y dunia naik ke utara; SVG naik ke bawah. Dibalik di sini.
  const py = (y: number) => offY + (worldH - y) * scale;

  const { min, max } = dtm.stats;
  const span = max - min || 1;

  // Warna per elevasi: rendah biru-hijau, tinggi cokelat. Bukan data, hanya
  // pemandu mata — angka label tetap yang mengikat.
  const colour = (lv: number) => {
    const t = Math.max(0, Math.min(1, (lv - min) / span));
    const r = Math.round(70 + t * 150);
    const g = Math.round(140 - t * 60);
    const b = Math.round(120 - t * 90);
    return `rgb(${r},${g},${b})`;
  };

  const tick = Math.max(1, Math.round(worldW / 5));

  return (
    <div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        width="100%"
        style={{ maxWidth: width, background: "var(--panel)", border: "1px solid var(--line)", borderRadius: 4 }}
        role="img"
        aria-label={`Peta kontur elevasi ${min.toFixed(2)} sampai ${max.toFixed(2)} meter`}
      >
        {/* kotak batas lahan */}
        <rect
          x={px(0)} y={py(worldH)} width={worldW * scale} height={worldH * scale}
          fill="none" stroke="var(--line)" strokeWidth={1}
        />

        {dtm.levels.map((lv, i) => (
          <g key={`${lv.level}-${i}`}>
            {lv.segments.map((seg, j) => (
              <line
                key={j}
                x1={px(seg[0][0])} y1={py(seg[0][1])}
                x2={px(seg[1][0])} y2={py(seg[1][1])}
                stroke={colour(lv.level)}
                strokeWidth={i % 2 === 0 ? 1.4 : 0.9}
                strokeLinecap="round"
              />
            ))}
            {lv.segments.length > 0 && (
              <text
                x={px(lv.segments[0][0][0]) + 3}
                y={py(lv.segments[0][0][1]) - 2}
                fontSize={8} fill={colour(lv.level)}
              >
                {lv.level.toFixed(1)} m
              </text>
            )}
          </g>
        ))}

        {/* sumbu: jarak sebenarnya, bukan angka karangan */}
        <text x={px(0)} y={height - 8} fontSize={9} fill="var(--muted)">0</text>
        <text x={px(worldW) - 24} y={height - 8} fontSize={9} fill="var(--muted)">{worldW.toFixed(0)} m</text>
        <text x={4} y={py(0)} fontSize={9} fill="var(--muted)">0</text>
        <text x={4} y={py(worldH) + 10} fontSize={9} fill="var(--muted)">{worldH.toFixed(0)} m</text>
        <text x={width / 2 - 26} y={12} fontSize={9} fill="var(--muted)">
          grid {dtm.nx}×{dtm.ny}, sel {tick} m
        </text>
      </svg>
      <p className="small muted" style={{ marginTop: 4 }}>
        Skala X dan Y sama. {dtm.notes.join(" ")}
      </p>
    </div>
  );
}
