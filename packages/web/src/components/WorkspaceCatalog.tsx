/**
 * Katalog 28 MASTER APPLICATION WORKSPACES.
 *
 * Menampilkan status jujur tiap workspace. Tombol hanya muncul bila ada
 * layar nyata di belakangnya — tidak ada tombol palsu.
 */
import {
  STATUS_LABEL, WORKSPACES, WORKSPACE_GROUPS, workspaceStats,
  type Workspace, type CenterView, type WorkspaceStatus,
} from "../lib/workspaces";
import type { DemoMeta } from "../lib/api";

const badgeClass: Record<WorkspaceStatus, string> = {
  tersedia: "ok",
  sebagian: "warn",
  visualisasi: "info",
  direncanakan: "muted",
};

interface Props {
  demos: DemoMeta[];
  savedProjects: number;
  benchmarkOk: boolean | null;
  benchmarkCount: string;
  standardsCount: number;
  sectionCount: number;
  onOpenView: (v: CenterView) => void;
  onLoadDemo: (id: string) => void;
  onSelect: (w: Workspace) => void;
  selectedId: string | null;
}

export default function WorkspaceCatalog({
  demos, savedProjects, benchmarkOk, benchmarkCount, standardsCount, sectionCount,
  onOpenView, onLoadDemo, onSelect, selectedId,
}: Props) {
  const stats = workspaceStats();
  const total = WORKSPACES.length;

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, background: "var(--bg-0)" }}>
      <div style={{ padding: "14px 16px 0" }}>
        <div className="row wrap" style={{ marginBottom: 4 }}>
          <h2 style={{ margin: 0, fontSize: 16, letterSpacing: "0.02em" }}>
            MASTER APPLICATION WORKSPACES
          </h2>
          <span className="badge info">{total} ruang kerja</span>
        </div>
        <div className="small muted" style={{ marginBottom: 12 }}>
          Satu platform — alur kerja teknik sipil menyeluruh. Setiap workspace di bawah menyatakan
          statusnya secara terbuka. <b>Direncanakan</b> berarti belum ada tombol maupun angka yang dipalsukan.
        </div>

        <div className="kv-grid" style={{ marginBottom: 14 }}>
          <div className="kv"><div className="k">Tersedia</div><div className="v" style={{ color: "var(--ok)" }}>{stats.tersedia}</div></div>
          <div className="kv"><div className="k">Sebagian</div><div className="v" style={{ color: "var(--warn)" }}>{stats.sebagian}</div></div>
          <div className="kv"><div className="k">Visualisasi</div><div className="v" style={{ color: "var(--accent)" }}>{stats.visualisasi}</div></div>
          <div className="kv"><div className="k">Direncanakan</div><div className="v" style={{ color: "var(--txt-3)" }}>{stats.direncanakan}</div></div>
          <div className="kv"><div className="k">Benchmark solver</div><div className="v" style={{ color: benchmarkOk ? "var(--ok)" : "var(--bad)" }}>{benchmarkCount}</div></div>
          <div className="kv"><div className="k">Profil baja</div><div className="v">{sectionCount}</div></div>
          <div className="kv"><div className="k">Standar terdaftar</div><div className="v">{standardsCount}</div></div>
          <div className="kv"><div className="k">Proyek tersimpan</div><div className="v">{savedProjects}</div></div>
        </div>

        <div className="note small" style={{ marginBottom: 16 }}>
          Klasifikasi hasil: <b>visualisasi</b> · <b>analisis pendahuluan</b> · <b>analisis tervalidasi</b> ·
          <b> pemeriksaan desain kode</b> · <b>dokumen disetujui engineer</b>. Hasil solver hari ini berada pada
          tingkat <b>analisis pendahuluan/tervalidasi numerik</b> — bukan desain yang memenuhi kode.
        </div>
      </div>

      {WORKSPACE_GROUPS.map((group) => (
        <div key={group} style={{ padding: "0 16px 18px" }}>
          <div className="section-label" style={{ position: "static", background: "var(--bg-2)", border: "1px solid var(--line)", borderLeft: "3px solid var(--accent)" }}>
            {group}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(330px, 1fr))", gap: 10, marginTop: 10 }}>
            {WORKSPACES.filter((w) => w.group === group).map((w) => {
              const demoAvailable = w.demoId ? demos.some((d) => d.id === w.demoId) : false;
              const isSel = selectedId === w.id;
              return (
                <div
                  key={w.id}
                  className={`card ${isSel ? "on" : ""}`}
                  data-workspace={w.id}
                  data-view={w.view ?? ""}
                  onClick={() => onSelect(w)}
                  style={{ cursor: "pointer" }}
                >
                  <div className="row" style={{ marginBottom: 6 }}>
                    <span className="mono" style={{ color: "var(--txt-3)", fontSize: 10.5, minWidth: 20 }}>
                      {String(w.no).padStart(2, "0")}
                    </span>
                    <h4 style={{ flex: 1, margin: 0 }}>{w.name}</h4>
                    <span className={`badge ${badgeClass[w.status]}`}>{STATUS_LABEL[w.status]}</span>
                  </div>
                  <div className="mono small" style={{ color: "var(--txt-3)", marginBottom: 6, fontSize: 9.5 }}>
                    {w.nameEn}
                  </div>
                  <p style={{ marginBottom: 8 }}>{w.summary}</p>

                  <div className="row wrap" style={{ gap: 5 }}>
                    {w.view && (
                      <button
                        className="btn sm"
                        onClick={(e) => { e.stopPropagation(); onOpenView(w.view!); }}
                        title="Buka layar nyata"
                      >
                        Buka layar →
                      </button>
                    )}
                    {demoAvailable && (
                      <button
                        className="btn sm ghost"
                        onClick={(e) => { e.stopPropagation(); onLoadDemo(w.demoId!); }}
                        title="Muat model demonstrasi sintetis"
                      >
                        Muat demo
                      </button>
                    )}
                    {!w.view && !demoAvailable && (
                      <span className="small muted" style={{ fontStyle: "italic" }}>
                        Belum ada layar — modul direncanakan
                      </span>
                    )}
                  </div>

                  {isSel && (
                    <div style={{ marginTop: 10, borderTop: "1px solid var(--line-2)", paddingTop: 9 }}>
                      <div className="small" style={{ marginBottom: 6, color: "var(--ok)" }}>
                        <b>Sudah berjalan</b>
                      </div>
                      {w.done.length === 0 && <div className="small muted">—</div>}
                      <ul style={{ margin: "0 0 9px", paddingLeft: 17, fontSize: 10.5, color: "var(--txt-1)", lineHeight: 1.6 }}>
                        {w.done.map((d) => <li key={d}>{d}</li>)}
                      </ul>
                      <div className="small" style={{ marginBottom: 6, color: "var(--warn)" }}>
                        <b>Belum tersedia</b>
                      </div>
                      {w.gaps.length === 0 && <div className="small muted">—</div>}
                      <ul style={{ margin: 0, paddingLeft: 17, fontSize: 10.5, color: "var(--txt-2)", lineHeight: 1.6 }}>
                        {w.gaps.map((d) => <li key={d}>{d}</li>)}
                      </ul>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}
