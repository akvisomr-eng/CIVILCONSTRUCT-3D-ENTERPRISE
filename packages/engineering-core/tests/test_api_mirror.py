"""Mesin di `api/_lib/engine/cengine` harus identik dengan sumber aslinya.

Fungsi serverless Vercel membundel SALINAN `cengine` (lihat `includeFiles` di
`vercel.json`). Salinan itu tidak diimpor oleh tes mana pun, jadi tanpa
pemeriksaan ini ia bisa menyimpang diam-diam: perbaikan solver atau register
standar masuk ke produksi hanya jika salinannya ikut disalin, dan kesalahan
tersebut tidak akan tertangkap oleh satu pun tes numerik yang ada.

Tes ini membandingkan berkas sumber Python, bukan `.pyc`, dan melaporkan
berkas mana yang berbeda agar perbaikannya jelas.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

# tests/ -> engineering-core/ -> packages/ -> repo root
REPO = Path(__file__).resolve().parents[3]
CORE = Path(__file__).resolve().parents[1] / "cengine"
MIRROR = REPO / "api" / "_lib" / "engine" / "cengine"


def _sources(root: Path) -> dict[str, Path]:
    """Peta path relatif -> berkas .py, mengabaikan bytecode dan cache."""
    if not root.is_dir():
        return {}
    return {
        p.relative_to(root).as_posix(): p
        for p in root.rglob("*.py")
        if "__pycache__" not in p.parts
    }


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_mirror_directory_exists():
    assert MIRROR.is_dir(), f"Salinan mesin tidak ditemukan di {MIRROR}"


def test_mirror_has_no_missing_or_extra_files():
    core, mirror = set(_sources(CORE)), set(_sources(MIRROR))
    missing = sorted(core - mirror)
    extra = sorted(mirror - core)
    assert not missing, f"Berkas ada di sumber tetapi hilang dari salinan api/: {missing}"
    assert not extra, f"Berkas ada di salinan api/ tetapi tidak ada di sumber: {extra}"


def test_mirror_files_are_byte_identical():
    core = _sources(CORE)
    mirror = _sources(MIRROR)
    differing = [name for name in sorted(core) if name in mirror and _digest(core[name]) != _digest(mirror[name])]
    assert not differing, (
        "Salinan mesin di api/_lib/engine/cengine berbeda dari sumbernya: "
        f"{differing}. Sinkronkan dengan menyalin ulang dari packages/engineering-core/cengine."
    )


@pytest.mark.parametrize("relative", ["standards.py", "structural/solver.py", "sections.py", "terrain.py"])
def test_key_modules_are_present_in_mirror(relative: str):
    """Modul inti harus ada di kedua sisi, bukan hanya di salah satunya."""
    assert (CORE / relative).is_file(), f"{relative} hilang dari sumber"
    assert (MIRROR / relative).is_file(), f"{relative} hilang dari salinan api/"
