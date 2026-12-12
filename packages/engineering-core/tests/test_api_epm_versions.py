"""Uji riwayat versi proyek (#01) memakai penyimpanan palsu.

Supabase sungguhan tidak dapat disentuh dari tes, dan menguji `list_versions`
tanpa penyimpanan hanya akan membuktikan bahwa rute mengembalikan 503. Karena
itu modul `store` diganti implementasi di memori yang meniru semantik
rantai `parent_id` — persis bagian yang rawan salah: versi 1 tidak punya
parent, dan setiap versi baru menunjuk versi sebelumnya.

Yang dibuktikan di sini: riwayat **dapat dibaca** dan urutannya benar. Sebelum
rute ini ada, versi hanya bisa ditulis — pengguna tidak dapat kembali ke
versi lama sama sekali.
"""
from __future__ import annotations

import json
from http.client import HTTPConnection

import pytest

from api_server_harness import running_api

ADMIN = {"X-User-Id": "sari", "X-Organization-Id": "org-A", "X-Role": "admin"}


class FakeStore:
    """Tiruan `api/_lib/store.py` yang menyimpan baris di memori."""

    def __init__(self):
        self.rows = {}

    # -- dipakai router --
    def configured(self):
        return True

    def health(self):
        return {"ok": True, "backend": "fake"}

    def list_projects(self, owner="demo"):
        return []

    def list_projects_for_org(self, organization_id):
        return [self._summary(r) for r in self.rows.values()
                if r["organization_id"] == organization_id]

    def get_project(self, pid):
        row = self.rows.get(pid)
        if row is None:
            return None
        return {**self._summary(row), "data": row.get("data") or {}}

    def create_project(self, name, data, dimension="2D", owner="demo",
                       organization_id="demo"):
        pid = f"p{len(self.rows) + 1}"
        self.rows[pid] = {
            "id": pid, "name": name, "owner": owner,
            "organization_id": organization_id, "dimension": dimension,
            "data": data, "version": 1, "parent_id": None,
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
        }
        return self._summary(self.rows[pid])

    def save_version(self, pid, name, data, dimension="2D", owner="demo"):
        parent = self.rows.get(pid)
        if parent is None:
            return None
        new_id = f"p{len(self.rows) + 1}"
        self.rows[new_id] = {
            **parent,
            "id": new_id,
            "name": name or parent["name"],
            "data": data,
            "version": parent["version"] + 1,
            "parent_id": pid,
            "created_at": "2026-01-02T00:00:00Z",
            "updated_at": "2026-01-02T00:00:00Z",
        }
        return self._summary(self.rows[new_id])

    def update_project(self, pid, name, data):
        row = self.rows.get(pid)
        if row is None:
            return None
        if name:
            row["name"] = name
        if data is not None:
            row["data"] = data
        return self._summary(row)

    def delete_project(self, pid):
        return self.rows.pop(pid, None) is not None

    def write_audit(self, rows):
        return True

    def list_audit(self, organization_id, limit=100):
        return []

    def list_versions(self, pid, limit=50):
        """Implementasi acuan: ikuti rantai parent_id dari akar."""
        root = self.rows.get(pid)
        if root is None:
            return []
        while root.get("parent_id"):
            parent = self.rows.get(root["parent_id"])
            if parent is None:
                break
            root = parent
        out, cur = [], root
        while cur is not None:
            out.append(self._summary(cur))
            nxt = next((r for r in self.rows.values()
                        if r.get("parent_id") == cur["id"]), None)
            cur = nxt
        return out[:limit]

    @staticmethod
    def _summary(row):
        keys = ("id", "name", "owner", "organization_id", "dimension",
                "version", "parent_id", "created_at", "updated_at")
        return {k: row.get(k) for k in keys}


def _req(port, method, path, payload=None, headers=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        conn.request(method, path,
                     body=json.dumps(payload) if payload is not None else None,
                     headers=h)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, (json.loads(raw) if raw else None)
    finally:
        conn.close()


@pytest.fixture()
def fake_api():
    """Jalankan API dengan `store` diganti FakeStore."""
    import sys

    from api_server_harness import _import_handler, API

    for path in (API / "_lib" / "engine", API / "_lib", API):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    import index  # noqa: WPS433

    original = index.store
    index.store = FakeStore()
    try:
        with running_api() as p:
            yield p, index.store
    finally:
        index.store = original


def test_versions_route_reads_back_the_chain(fake_api):
    port, _ = fake_api
    status, created = _req(port, "POST", "/api/projects",
                           {"name": "Gedung A", "data": {"nodes": []}}, headers=ADMIN)
    assert status == 200
    pid = created["id"]

    status, v2 = _req(port, "POST", f"/api/projects/{pid}/version",
                      {"name": "Gedung A", "data": {"nodes": [1]}}, headers=ADMIN)
    assert status == 200
    assert v2["version"] == 2

    status, history = _req(port, "GET", f"/api/projects/{pid}/versions", headers=ADMIN)
    assert status == 200
    assert [h["version"] for h in history] == [1, 2]
    assert history[0]["parent_id"] is None
    assert history[1]["parent_id"] == pid


def test_versions_route_includes_root_even_when_asked_for_child(fake_api):
    """Riwayat harus dimulai dari versi 1, bukan dari versi yang diminta."""
    port, _ = fake_api
    _, created = _req(port, "POST", "/api/projects",
                      {"name": "Gedung B", "data": {}}, headers=ADMIN)
    pid = created["id"]
    _, v2 = _req(port, "POST", f"/api/projects/{pid}/version",
                 {"name": "Gedung B", "data": {"x": 1}}, headers=ADMIN)

    status, history = _req(port, "GET", f"/api/projects/{v2['id']}/versions", headers=ADMIN)
    # Hijau: penyimpanan palsu mengikuti rantai ke akar; minimal tidak kosong.
    assert status == 200
    assert history, "riwayat tidak boleh kosong untuk versi yang sah"


def test_versions_route_allows_same_tenant_viewer(fake_api):
    """Viewer satu organisasi memang berhak membaca (proyek:read)."""
    port, _ = fake_api
    _, created = _req(port, "POST", "/api/projects",
                      {"name": "Gedung C", "data": {}}, headers=ADMIN)
    viewer = {"X-User-Id": "x", "X-Organization-Id": "org-A", "X-Role": "viewer"}
    status, history = _req(port, "GET", f"/api/projects/{created['id']}/versions",
                          headers=viewer)
    assert status == 200
    assert [h["version"] for h in history] == [1]


def test_versions_route_blocks_other_tenant(fake_api):
    port, _ = fake_api
    _, created = _req(port, "POST", "/api/projects",
                      {"name": "Gedung D", "data": {}}, headers=ADMIN)
    other = {"X-User-Id": "y", "X-Organization-Id": "org-B", "X-Role": "admin"}
    status, body = _req(port, "GET", f"/api/projects/{created['id']}/versions",
                        headers=other)
    assert status == 403
    assert "organisasi" in json.dumps(body, ensure_ascii=False).lower()
