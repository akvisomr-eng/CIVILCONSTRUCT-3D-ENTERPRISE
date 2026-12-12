/**
 * Manajemen Proyek Perusahaan (#01).
 *
 * Layar ini menampilkan tiga hal dan **tidak** menyembunyikan batasnya:
 *
 *   1. Tingkat kepercayaan identitas. Header X-Role saja BUKAN autentikasi —
 *      rute /api/epm/identity menyatakannya, dan layar menampilkannya merah
 *      bila belum terverifikasi. Menampilkan "owner" berwarna hijau tanpa
 *      token akan menjadi jaminan keamanan palsu.
 *   2. Proyek tersimpan organisasi + riwayat versi yang dapat dibaca.
 *   3. Register peran & izin, anggota, dan jejak audit organisasi.
 *
 * Yang belum ada dan dinyatakan: login Supabase Auth, penyimpanan anggota,
 * berbagi antar-organisasi, dan alur persetujuan.
 */
import { useEffect, useState } from "react";
import { api } from "../lib/api";

interface Props {
  log: (level: "info" | "ok" | "warn" | "err" | "solver", msg: string) => void;
}

interface Identity {
  user_id: string | null;
  organization_id: string | null;
  role: string | null;
  trust: string;
  verified: boolean;
  permissions: string[];
  detail: string;
}

interface RoleRow {
  role: string;
  permissions: string[];
}

interface ProjectRow {
  id: string;
  name: string;
  owner: string;
  organization_id: string;
  version: number;
  parent_id?: string | null;
  created_at?: string;
  updated_at: string;
}

interface AuditRow {
  action?: string;
  entity?: string;
  entity_id?: string;
  detail?: string;
  created_at?: string;
  user_id?: string;
  role?: string;
}

interface TenantReport {
  organization_id: string;
  checked: number;
  violation_count: number;
  isolated: boolean;
  violations: { id: string; reason: string }[];
  notes: string[];
}

const fmtTime = (s?: string) => {
  if (!s) return "—";
  const d = new Date(s);
  return Number.isNaN(d.getTime()) ? s : d.toLocaleString("id-ID");
};

export default function EpmWorkspace({ log }: Props) {
  const [identity, setIdentity] = useState<Identity | null>(null);
  const [roles, setRoles] = useState<RoleRow[]>([]);
  const [projects, setProjects] = useState<ProjectRow[]>([]);
  const [audit, setAudit] = useState<AuditRow[]>([]);
  const [members, setMembers] = useState<{ organization_id: string; storage: string; notes: string[] } | null>(null);
  const [selected, setSelected] = useState<ProjectRow | null>(null);
  const [versions, setVersions] = useState<ProjectRow[]>([]);
  const [tenant, setTenant] = useState<TenantReport | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    void (async () => {
      try {
        const id = await api.epmIdentity<Identity>();
        setIdentity(id);
        log(id.verified ? "ok" : "warn",
          id.verified
            ? `Identitas terverifikasi: ${id.user_id} (${id.role}) di ${id.organization_id}.`
            : `Identitas BELUM terverifikasi — peran ${id.role ?? "tidak ada"} berasal dari header.`);

        const r = await api.epmRoles<{ roles: RoleRow[] }>();
        setRoles(r.roles);

        // Proyek/anggota/audit butuh penyimpanan & izin; kegagalan di sini
        // tidak boleh menjatuhkan seluruh layar.
        const [pj, mem, au] = await Promise.allSettled([
          api.projects(),
          api.epmMembers<{ organization_id: string; storage: string; notes: string[] }>(),
          api.epmAudit<AuditRow>(30),
        ]);
        if (pj.status === "fulfilled") setProjects(pj.value as unknown as ProjectRow[]);
        if (mem.status === "fulfilled") setMembers(mem.value);
        if (au.status === "fulfilled") setAudit(au.value);
        if (pj.status === "rejected") setErr(String((pj.reason as Error)?.message ?? pj.reason));
      } catch (e) {
        setErr((e as Error).message);
        log("err", `EPM gagal dimuat: ${(e as Error).message}`);
      } finally {
        setBusy(false);
      }
    })();
  }, [log]);

  const openHistory = async (p: ProjectRow) => {
    setSelected(p);
    setVersions([]);
    setTenant(null);
    try {
      const v = await api.projectVersions<ProjectRow>(p.id);
      setVersions(v);
      log("info", `${p.name}: ${v.length} versi terbaca.`);
    } catch (e) {
      log("warn", `Riwayat versi tidak tersedia: ${(e as Error).message}`);
    }
  };

  const runTenantAudit = async () => {
    if (!selected) return;
    try {
      const t = await api.epmTenantAudit<TenantReport>(selected.id);
      setTenant(t);
      log(t.isolated ? "ok" : "err",
        `Patroli tenant: ${t.checked} entitas, ${t.violation_count} pelanggaran.`);
    } catch (e) {
      log("warn", `Patroli tenant gagal: ${(e as Error).message}`);
    }
  };

  return (
    <div className="scroll-y" style={{ position: "absolute", inset: 0, padding: 14, background: "var(--bg-0)" }}>
      <div className="row wrap" style={{ marginBottom: 10 }}>
        <h3 style={{ margin: 0, fontSize: 14 }}>Manajemen Proyek Perusahaan</h3>
        <span className="badge info">RBAC 4 peran</span>
        <span className="badge warn">login belum</span>
      </div>

      {/* --- identitas: bagian paling penting untuk jujur --- */}
      {identity && (
        <div className="note small" style={{
          marginBottom: 12,
          borderColor: identity.verified ? "var(--ok)" : "var(--warn)",
        }}>
          {identity.user_id === null ? (
            <>
              <b>Tidak ada identitas.</b> {identity.detail}. Layar berjalan dalam mode
              demonstrasi — penulisan proyek memakai <code>owner=demo</code>.
            </>
          ) : (
            <>
              <b>{identity.user_id}</b> · {identity.role} · {identity.organization_id}{" "}
              <span className="badge" style={{ background: identity.verified ? "var(--ok)" : "var(--warn)", color: "#000" }}>
                {identity.verified ? "terverifikasi" : "belum terverifikasi"}
              </span>
              <div style={{ marginTop: 4 }}>{identity.detail}</div>
            </>
          )}
        </div>
      )}

      {err && <div className="note small" style={{ borderColor: "var(--bad)", color: "var(--bad)", marginBottom: 12 }}>{err}</div>}

      {/* --- peran & izin --- */}
      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Register peran &amp; izin (deny by default)
      </div>
      <table className="table" style={{ marginBottom: 14 }}>
        <thead><tr><th>Peran</th><th>Izin</th></tr></thead>
        <tbody>
          {roles.map((r) => (
            <tr key={r.role}>
              <td className="mono">{r.role}</td>
              <td className="small mono">{r.permissions.join(" · ") || "—"}</td>
            </tr>
          ))}
          {roles.length === 0 && <tr><td colSpan={2} className="muted">{busy ? "Memuat…" : "tidak ada data peran"}</td></tr>}
        </tbody>
      </table>

      {/* --- proyek & riwayat versi --- */}
      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Proyek tersimpan ({projects.length})
      </div>
      <table className="table" style={{ marginBottom: 10 }}>
        <thead>
          <tr><th>Nama</th><th>Organisasi</th><th>Versi</th><th>Diperbarui</th><th /></tr>
        </thead>
        <tbody>
          {projects.map((p) => (
            <tr key={p.id}>
              <td>{p.name}</td>
              <td className="mono small">{p.organization_id}</td>
              <td className="mono">v{p.version}</td>
              <td className="small muted">{fmtTime(p.updated_at)}</td>
              <td><button className="btn sm" onClick={() => void openHistory(p)}>Riwayat</button></td>
            </tr>
          ))}
          {projects.length === 0 && (
            <tr><td colSpan={5} className="muted">
              {busy ? "Memuat…" : "Belum ada proyek tersimpan yang terlihat oleh identitas ini."}
            </td></tr>
          )}
        </tbody>
      </table>

      {selected && (
        <div style={{ marginBottom: 14 }}>
          <div className="row wrap" style={{ marginBottom: 6 }}>
            <b className="small">Riwayat versi — {selected.name}</b>
            <span className="badge info">{versions.length} versi</span>
            <div className="grow" />
            <button className="btn sm" onClick={() => void runTenantAudit()}>Patroli isolasi tenant</button>
          </div>
          <table className="table">
            <thead><tr><th>Versi</th><th>ID</th><th>Induk</th><th>Dibuat</th></tr></thead>
            <tbody>
              {versions.map((v) => (
                <tr key={v.id}>
                  <td className="mono">v{v.version}</td>
                  <td className="mono small">{v.id}</td>
                  <td className="mono small">{v.parent_id ?? "—"}</td>
                  <td className="small muted">{fmtTime(v.updated_at)}</td>
                </tr>
              ))}
              {versions.length === 0 && (
                <tr><td colSpan={4} className="muted">
                  Riwayat tidak terbaca. Versi tidak dapat ditampilkan — bukan berarti belum ada versi.
                </td></tr>
              )}
            </tbody>
          </table>

          {tenant && (
            <div className="note small" style={{
              marginTop: 8,
              borderColor: tenant.isolated ? "var(--ok)" : "var(--bad)",
            }}>
              <b>Patroli isolasi tenant:</b> {tenant.checked} entitas diperiksa,{" "}
              <b>{tenant.violation_count} pelanggaran</b>.{" "}
              {tenant.isolated
                ? "Semua entitas milik organisasi ini."
                : tenant.violations.map((v) => `${v.id}: ${v.reason}`).join("; ")}
              <ul style={{ margin: "6px 0 0 16px" }}>
                {tenant.notes.map((n) => <li key={n}>{n}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* --- anggota --- */}
      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Anggota organisasi
      </div>
      <div className="note small" style={{ marginBottom: 14 }}>
        {members ? (
          <>
            <b>{members.organization_id}</b> · penyimpanan: <code>{members.storage}</code>
            <ul style={{ margin: "6px 0 0 16px" }}>
              {members.notes.map((n) => <li key={n}>{n}</li>)}
            </ul>
          </>
        ) : (
          <>Daftar anggota tidak dapat dibaca untuk identitas ini (perlu izin <code>anggota:read</code>).</>
        )}
      </div>

      {/* --- audit --- */}
      <div className="section-label" style={{ position: "static", border: "1px solid var(--line)" }}>
        Jejak audit (append-only)
      </div>
      <table className="table">
        <thead><tr><th>Waktu</th><th>Pelaku</th><th>Aksi</th><th>Entitas</th><th>Rincian</th></tr></thead>
        <tbody>
          {audit.map((a, i) => (
            <tr key={`${a.entity_id ?? "x"}-${i}`}>
              <td className="small muted">{fmtTime(a.created_at)}</td>
              <td className="mono small">{a.user_id ?? "—"}{a.role ? ` (${a.role})` : ""}</td>
              <td className="mono small">{a.action ?? "—"}</td>
              <td className="small">{a.entity ?? "—"}{a.entity_id ? `:${a.entity_id}` : ""}</td>
              <td className="small muted">{a.detail ?? "—"}</td>
            </tr>
          ))}
          {audit.length === 0 && (
            <tr><td colSpan={5} className="muted">
              Tidak ada entri audit yang terbaca (perlu izin <code>audit:read</code>, dan tabel audit harus ada).
            </td></tr>
          )}
        </tbody>
      </table>

      <div className="note small" style={{ marginTop: 14 }}>
        <b>Batas modul:</b> login sungguhan belum ada — identitas datang dari header,
        sehingga peran di layar ini bukan jaminan keamanan. Penyimpanan anggota
        organisasi belum ada, berbagi proyek antar-organisasi dan alur persetujuan
        belum ada. Yang <b>sudah</b> nyata: penegakan izin per peran, isolasi tenant
        pada tulis/baca/hapus, riwayat versi yang dapat dibaca, dan jejak audit
        append-only.
      </div>
    </div>
  );
}
