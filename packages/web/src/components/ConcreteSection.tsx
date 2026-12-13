/**
 * Penampang balok beton dari masukan pengguna — gambar, bukan hiasan.
 *
 * Semua ukuran berasal dari angka yang diketik: lebar b, tinggi h, selimut,
 * diameter tulangan, jumlah batang, dan sengkang. Gambar ini dipakai untuk
 * memeriksa apakah tulangan muat di dalam penampang (batang tidak bertumpuk,
 * tidak menembus selimut) — hal yang tidak terlihat dari tabel angka.
 *
 * Skala gambar mengikuti ukuran sebenarnya (mm -> px dengan satu faktor),
 * jadi proporsi di layar sama dengan proporsi balok.
 */
import { useMemo } from "react";

export interface SectionProps {
  b: number;
  h: number;
  cover: number;
  barDiameter: number;
  nBars: number;
  stirrupDiameter: number;
  stirrupSpacing?: number;
  /** Gaya geser (kN) hanya untuk label; geometri tidak bergantung padanya. */
  shearKN?: number;
}

const PAD = 26;

export default function ConcreteSection({
  b, h, cover, barDiameter, nBars, stirrupDiameter, stirrupSpacing, shearKN,
}: SectionProps) {
  const W = 320;
  const skala = (W - PAD * 2) / Math.max(b, 1);
  const cw = b * skala;
  const ch = h * skala;
  const H = ch + PAD * 2;

  const geometri = useMemo(() => {
    // Titik pusat tulangan tarik: dari dasar, setengah selimut + sengkang + setengah Ø.
    const c = cover + stirrupDiameter + barDiameter / 2;
    const xs: number[] = [];
    if (nBars <= 1) {
      xs.push(b / 2);
    } else if (nBars <= 2) {
      xs.push(c, b - c);
    } else {
      // Sebar merata di antara dua batang pojok; jumlah tetap sesuai masukan.
      const kiri = c, kanan = b - c;
      for (let i = 0; i < nBars; i++) {
        xs.push(kiri + ((kanan - kiri) * i) / (nBars - 1));
      }
    }
    return { c, xs };
  }, [b, cover, stirrupDiameter, barDiameter, nBars]);

  const { c, xs } = geometri;
  const r = (barDiameter / 2) * skala;
  const selimutPx = cover * skala;
  // Tinggi efektif d = h - (selimut + sengkang + Ø/2), digambar sebagai garis putus-putus.
  const dEff = h - c;

  // Apakah batang bertumpuk? Jarak bebas antar batang harus ≥ max(Ø, 25 mm).
  const jarak = xs.length > 1 ? xs[1] - xs[0] - barDiameter : Infinity;
  const minJarak = Math.max(barDiameter, 25);
  const muat = nBars < 2 || jarak >= minJarak - 1e-9;

  return (
    <div className="print-keep">
      <svg width={W} height={H} role="img" aria-label="Penampang balok dengan tulangan">
        <rect x={PAD} y={PAD} width={cw} height={ch}
          fill="var(--bg-1, #f5f5f5)" stroke="currentColor" strokeWidth={1.4} />
        {/* selimut */}
        <rect x={PAD + selimutPx} y={PAD + selimutPx}
          width={cw - selimutPx * 2} height={ch - selimutPx * 2}
          fill="none" stroke="var(--muted)" strokeDasharray="3 3" strokeWidth={0.8} />
        {/* sengkang, posisi di tengah panjang */}
        <rect x={PAD + (cover + stirrupDiameter / 2) * skala}
          y={PAD + (cover + stirrupDiameter / 2) * skala}
          width={cw - (cover + stirrupDiameter / 2) * 2 * skala}
          height={ch - (cover + stirrupDiameter / 2) * 2 * skala}
          fill="none" stroke="var(--warn, #c80)" strokeWidth={1.6} rx={2} />
        {/* tulangan tarik */}
        {xs.map((x, i) => (
          <circle key={i} cx={PAD + x * skala}
            cy={PAD + ch - c * skala} r={Math.max(r, 2.2)}
            fill="currentColor" />
        ))}
        {/* tinggi efektif d */}
        <line x1={PAD + cw + 6} y1={PAD} x2={PAD + cw + 6}
          y2={PAD + ch - c * skala} stroke="var(--accent)" strokeWidth={1} />
        <text x={PAD + cw + 9} y={PAD + (ch - c * skala) / 2}
          fontSize={9} fill="var(--accent)" dominantBaseline="middle">
          d {(dEff).toFixed(0)}
        </text>
        {/* label b dan h */}
        <text x={PAD + cw / 2} y={PAD + ch + 15} fontSize={9}
          textAnchor="middle" fill="var(--muted)">b {b} mm</text>
        <text x={PAD - 6} y={PAD + ch / 2} fontSize={9} textAnchor="end"
          fill="var(--muted)">h {h}</text>
      </svg>
      <div className="small" style={{ lineHeight: 1.5 }}>
        {nBars}Ø{barDiameter} tarik · sengkang Ø{stirrupDiameter}
        {stirrupSpacing ? ` @${stirrupSpacing} mm` : " (belum diisi)"}
        {shearKN !== undefined && <> · Vu {shearKN} kN</>}
        <br />
        Jarak bersih antar batang: <b>{Number.isFinite(jarak) ? jarak.toFixed(0) + " mm" : "—"}</b>
        {" "}(min. {minJarak} mm){" "}
        {muat
          ? <span style={{ color: "var(--ok)" }}>muat</span>
          : <span style={{ color: "var(--bad)" }}>TIDAK muat — batang bertumpuk</span>}
      </div>
    </div>
  );
}
