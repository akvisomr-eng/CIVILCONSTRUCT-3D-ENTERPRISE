"""Agen teknis per modul — analisa, saran, dan laporan dari angka mesin.

## Prinsip yang ditegakkan modul ini

Modul ini **tidak menghitung apa pun**. Ia membaca keluaran mesin deterministik
(cengine) dan menyusun tiga hal yang bisa dipertanggungjawabkan:

* ``findings`` — temuan yang selalu menunjuk ke sumber angka dan, bila ada,
  pasal standar.
* ``advice``   — saran bertingkat; agen hanya boleh menyarankan.
* ``report``   — laporan dua bagian: ringkasan untuk klien (awam) dan
  lampiran teknis (berpasal, dapat dilacak).

Hukum produk:

    Agen TIDAK PERNAH menyatakan struktur aman, layak, atau boleh dipakai.
    Setiap angka di laporan harus berasal dari mesin, bukan dari narasi.

Karena itu laporan diperiksa ``assert_traceable`` sebelum keluar: setiap angka
yang muncul di teks harus ada di himpunan angka mesin. Pelanggaran melempar
galat — bukan peringatan — supaya tidak pernah lolos ke berkas cetak.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

__all__ = [
    "AgentError", "Finding", "Advice", "AgentReport", "ModuleAgent",
    "REGISTRY", "register", "get_agent", "list_agents",
    "assert_traceable", "assert_no_claim", "FORBIDDEN_CLAIMS", "DISCLAIMER",
    "fmt_id",
]

DISCLAIMER = (
    "Kesimpulan akhir tetap pada insinyur penanggung jawab. Agen ini menyusun "
    "analisa dari keluaran mesin dan tidak menyatakan struktur layak atau aman."
)

# Sama dengan copilot.FORBIDDEN_CLAIMS: frasa yang menyiratkan persetujuan.
FORBIDDEN_CLAIMS = (
    "aman", "selamat", "layak pakai", "boleh dipakai", "boleh dibangun",
    "dijamin", "tanpa perlu peninjauan",
)


class AgentError(ValueError):
    """Keluaran agen melanggar hukum produk (mis. klaim keselamatan)."""


@dataclass
class Finding:
    """Satu temuan yang bisa dilacak ke angka mesin dan pasal standar."""

    key: str
    label: str
    value: Any
    unit: str = ""
    source: str = ""
    clause: str = ""
    level: str = "info"            # info | warn | crit
    detail: str = ""


@dataclass
class Advice:
    action: str
    rationale: str
    priority: int = 2              # 1 = segera, 2 = sebelum lanjut, 3 = tinjau
    clause: str = ""


@dataclass
class AgentReport:
    module: str
    title: str
    role: str
    findings: List[Finding] = field(default_factory=list)
    advice: List[Advice] = field(default_factory=list)
    summary_client: str = ""
    summary_technical: str = ""
    disclaimer: str = DISCLAIMER
    standards: List[str] = field(default_factory=list)
    inputs_echo: Dict[str, Any] = field(default_factory=dict)

    def numbers(self) -> set:
        """Himpunan angka yang sah — satu-satunya yang boleh muncul di narasi."""
        out = set()

        def walk(v: Any) -> None:
            if isinstance(v, bool) or v is None:
                return
            if isinstance(v, (int, float)):
                if isinstance(v, float) and v != v:
                    return
                fv = float(v)
                out.add(round(fv, 6))
                for digits in (1, 2, 3):
                    try:
                        out.add(round(float(f"{fv:.{digits}f}"), 6))
                    except ValueError:
                        pass
            elif isinstance(v, str):
                for m in re.findall(r"-?\d+(?:[.,]\d+)?", v):
                    try:
                        out.add(round(float(m.replace(",", ".")), 6))
                    except ValueError:
                        pass
            elif isinstance(v, dict):
                for x in v.values():
                    walk(x)
            elif isinstance(v, (list, tuple, set)):
                for x in v:
                    walk(x)

        for f in self.findings:
            walk(f.value)
            # Nomor pasal (mis. "22.2", "SNI 2847:2019") adalah SITASI, bukan
            # hasil hitung. Tetap diizinkan karena himpunannya terbatas pada
            # pasal yang benar-benar dipakai mesin — bukan angka bebas.
            walk(f.clause)
        walk(self.standards)
        walk(self.inputs_echo)
        # Hitungan turunan ("2 besaran", "1 melewati batas") sah, dan hanya
        # angka ini yang boleh muncul sebagai jumlah.
        crit = sum(1 for f in self.findings if f.level == "crit")
        warn = sum(1 for f in self.findings if f.level == "warn")
        for n in (len(self.findings), len(self.advice), crit, warn, len(self.standards)):
            out.add(round(float(n), 6))
        return out

    def to_dict(self) -> Dict[str, Any]:
        return {
            "module": self.module,
            "title": self.title,
            "role": self.role,
            "findings": [dict(f.__dict__) for f in self.findings],
            "advice": [dict(a.__dict__) for a in self.advice],
            "report": {
                "summary_client": self.summary_client,
                "summary_technical": self.summary_technical,
                "disclaimer": self.disclaimer,
                "standards": self.standards,
            },
            "inputs_echo": self.inputs_echo,
        }


_NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?")


def assert_traceable(text: str, allowed: Iterable[Any], where: str = "") -> None:
    """Pastikan setiap angka di ``text`` berasal dari ``allowed``.

    Laporan teknik tidak boleh memuat angka yang tidak dihitung mesin. Fungsi
    ini menolak teks semacam "diperkirakan pada beban 300 kN" bila 300 tidak
    pernah muncul di keluaran mesin — angka karangan pada dokumen bertanda
    tangan adalah risiko, bukan kosmetik.
    """
    allowed_set = set()
    for a in allowed:
        try:
            allowed_set.add(round(float(a), 6))
        except (TypeError, ValueError):
            continue
    bad = []
    for m in _NUM_RE.findall(text):
        try:
            v = round(float(m.replace(",", ".")), 6)
        except ValueError:
            continue
        if v not in allowed_set:
            bad.append(m)
    if bad:
        raise AgentError(
            "angka tidak terlacak pada %s: %s"
            % (where or "narasi", ", ".join(sorted(set(bad))[:6]))
        )


def assert_no_claim(text: str) -> None:
    low = text.lower()
    for claim in FORBIDDEN_CLAIMS:
        if claim in low:
            raise AgentError(f"klaim terlarang pada laporan: '{claim}'")


class ModuleAgent:
    """Agen satu modul: nama, peran, sumber pasal, dan fungsi analisa."""

    def __init__(
        self,
        key: str,
        title: str,
        role: str,
        standards: Sequence[str],
        analyse: Callable[[Dict[str, Any]], Tuple[List[Finding], List[Advice]]],
        client_note: Optional[Callable[[Dict[str, Any]], str]] = None,
    ) -> None:
        self.key = key
        self.title = title
        self.role = role
        self.standards = list(standards)
        self._analyse = analyse
        self._client_note = client_note

    def run(self, payload: Dict[str, Any]) -> AgentReport:
        findings, advice = self._analyse(payload)
        report = AgentReport(
            module=self.key,
            title=self.title,
            role=self.role,
            findings=findings,
            advice=sorted(advice, key=lambda a: a.priority),
            standards=self.standards,
            inputs_echo=payload.get("inputs", {}) if isinstance(payload, dict) else {},
        )
        report.summary_technical = _technical_text(report)
        report.summary_client = (
            self._client_note(payload) if self._client_note else _client_text(report)
        )
        # Gerbang terakhir sebelum keluar: tidak boleh ada angka karangan atau
        # klaim persetujuan di teks yang akan dicetak.
        allowed = report.numbers()
        for text, where in (
            (report.summary_client, "ringkasan klien"),
            (report.summary_technical, "ringkasan teknis"),
        ):
            assert_traceable(text, allowed, where)
            assert_no_claim(text)
        for a in report.advice:
            assert_no_claim(a.action)
            assert_no_claim(a.rationale)
        return report


def fmt_id(v: Any) -> str:
    """Format angka gaya Indonesia: 1.234,56."""
    if isinstance(v, bool):
        return "ya" if v else "tidak"
    if isinstance(v, (int, float)):
        s = ("%0.3f" % v).rstrip("0").rstrip(".")
        return s.replace(",", "#").replace(".", ",").replace("#", ".")
    return str(v)


def _technical_text(r: AgentReport) -> str:
    if not r.findings:
        return f"{r.title}: tidak ada temuan yang dapat dilaporkan dari masukan ini."
    # "Diperiksa N besaran" — angka N ikut dijamin oleh AgentReport.numbers()
    # (len(findings) ada di himpunan). Jangan menambah kata berangka lain di sini.
    parts = [f"{r.title} — {r.role}. Diperiksa {len(r.findings)} besaran:"]
    for f in r.findings:
        clause = f" [{f.clause}]" if f.clause else ""
        unit = f" {f.unit}" if f.unit else ""
        parts.append(f"{f.label} = {fmt_id(f.value)}{unit}{clause}.")
    crit = [f for f in r.findings if f.level == "crit"]
    warn = [f for f in r.findings if f.level == "warn"]
    if crit:
        parts.append(f"{len(crit)} besaran melewati batas dan menjadi pengendali.")
    elif warn:
        parts.append(f"{len(warn)} besaran mendekati batas dan perlu ditinjau.")
    else:
        parts.append("Tidak ada besaran yang melewati batas pada masukan ini.")
    return " ".join(parts)


def _client_text(r: AgentReport) -> str:
    crit = [f for f in r.findings if f.level == "crit"]
    warn = [f for f in r.findings if f.level == "warn"]
    if crit:
        head = (
            f"Pemeriksaan {r.title} menemukan {len(crit)} hal yang perlu diperbaiki "
            "sebelum pekerjaan dilanjutkan."
        )
    elif warn:
        head = (
            f"Pemeriksaan {r.title} tidak menemukan pelanggaran batas, "
            f"namun {len(warn)} hal perlu ditinjau."
        )
    else:
        head = f"Pemeriksaan {r.title} tidak menemukan pelanggaran batas pada masukan ini."
    follow = (
        "Daftar lengkap besaran dan pasal yang dipakai ada pada lampiran teknis, "
        "sehingga setiap angka dapat diperiksa ulang oleh insinyur independen."
    )
    return f"{head} {follow}"


REGISTRY: Dict[str, ModuleAgent] = {}


def register(agent: ModuleAgent) -> ModuleAgent:
    if agent.key in REGISTRY:
        raise AgentError(f"agen ganda untuk modul '{agent.key}'")
    REGISTRY[agent.key] = agent
    return agent


def get_agent(key: str) -> ModuleAgent:
    try:
        return REGISTRY[key]
    except KeyError:
        raise AgentError(
            "modul '%s' belum punya agen; tersedia: %s"
            % (key, ", ".join(sorted(REGISTRY)))
        ) from None


def list_agents() -> List[Dict[str, Any]]:
    return [
        {"key": a.key, "title": a.title, "role": a.role, "standards": a.standards}
        for a in sorted(REGISTRY.values(), key=lambda a: a.key)
    ]
