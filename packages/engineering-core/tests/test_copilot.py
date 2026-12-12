"""Verifikasi kopilot (#27) — termasuk hukum produk: hanya menyarankan.

Aturan yang diuji di sini bukan preferensi gaya, melainkan syarat produk:
kopilot tidak boleh pernah menyatakan struktur aman/layak, dan harus
melaporkan model tak stabil sebagai kritis — bukan menyembunyikannya.
"""
from __future__ import annotations

import copy

import pytest

from cengine import copilot, demo_projects
from cengine.structural.solver import DirectStiffnessSolver


# ---------------------------------------------------------------------------
# Aturan produk
# ---------------------------------------------------------------------------
def test_rejects_outright_safety_claim():
    with pytest.raises(copilot.CopilotError):
        copilot.assert_no_safety_claim({"message": "Struktur ini aman."})


@pytest.mark.parametrize("phrase", [
    "selamat", "layak pakai", "boleh dipakai", "terjamin",
])
def test_rejects_each_forbidden_phrase(phrase):
    with pytest.raises(copilot.CopilotError):
        copilot.assert_no_safety_claim(f"Hasil: {phrase}.")


def test_allows_negated_mention():
    copilot.assert_no_safety_claim("Kopilot tidak menyatakan struktur aman.")
    copilot.assert_no_safety_claim("Ini bukan pernyataan layak pakai.")


def test_wrapped_review_passes_its_own_guard():
    """Setiap keluaran modul harus lolos penjaga aturan produk."""
    model = demo_projects.demo_two_story_rc_house()
    result = DirectStiffnessSolver(model).solve_static()
    for payload in (
        copilot.check_model(model),
        copilot.review_analysis(result),
        copilot.suggest_alternatives(max_displacement=result.max_displacement, span=4.0),
    ):
        copilot.assert_no_safety_claim(payload)   # tidak melempar


# ---------------------------------------------------------------------------
# check_model
# ---------------------------------------------------------------------------
def _house():
    return demo_projects.demo_two_story_rc_house()


def test_complete_model_has_no_critical_findings():
    out = copilot.check_model(_house())
    assert out["by_severity"]["kritis"] == 0
    assert out["requires_review"] is False


def test_missing_supports_is_critical():
    model = _house()
    for node in model.nodes.values():
        node.restraint = [False] * 6
    out = copilot.check_model(model)
    codes = {f["code"] for f in out["findings"] if f["severity"] == "kritis"}
    assert "M-010" in codes
    assert out["requires_review"] is True


def test_dangling_member_node_is_critical():
    model = _house()
    first = next(iter(model.members.values()))
    first.nj = "TIDAK-ADA"
    codes = {f["code"] for f in copilot.check_model(model)["findings"]}
    assert "M-004" in codes


def test_missing_material_is_critical():
    model = _house()
    first = next(iter(model.members.values()))
    first.material_id = "TIDAK-ADA"
    codes = {f["code"] for f in copilot.check_model(model)["findings"]}
    assert "M-005" in codes


def test_missing_section_is_critical():
    model = _house()
    first = next(iter(model.members.values()))
    first.section_id = "TIDAK-ADA"
    codes = {f["code"] for f in copilot.check_model(model)["findings"]}
    assert "M-006" in codes


def test_empty_model_is_critical():
    model = _house()
    model.nodes = {}
    model.members = {}
    out = copilot.check_model(model)
    codes = {f["code"] for f in out["findings"] if f["severity"] == "kritis"}
    assert {"M-001", "M-002"} <= codes


def test_zero_length_member_flagged():
    model = _house()
    node = next(iter(model.nodes.values()))
    other = type(node)(id="N-DUP", x=node.x, y=node.y, z=node.z)
    model.nodes["N-DUP"] = other
    member = next(iter(model.members.values()))
    member.nj = "N-DUP"
    codes = {f["code"] for f in copilot.check_model(model)["findings"]}
    assert "M-007" in codes


def test_assumptions_are_always_stated():
    codes = {f["code"] for f in copilot.check_model(_house())["findings"]}
    assert {"A-001", "A-002"} <= codes


def test_findings_sorted_by_severity():
    model = _house()
    for node in model.nodes.values():
        node.restraint = [False] * 6
    severities = [f["severity"] for f in copilot.check_model(model)["findings"]]
    order = {"kritis": 0, "peringatan": 1, "saran": 2, "info": 3}
    assert severities == sorted(severities, key=lambda s: order[s])


# ---------------------------------------------------------------------------
# review_analysis — termasuk bug solver nyata yang diperbaiki
# ---------------------------------------------------------------------------
def test_singular_model_is_reported_as_singular_by_solver():
    """Regresi: model tanpa tumpuan dulu dilaporkan 'converged' (salah)."""
    model = _house()
    for node in model.nodes.values():
        node.restraint = [False] * 6
    result = DirectStiffnessSolver(model).solve_static()
    assert result.solver_status == "singular-matrix"
    assert result.max_displacement == 0.0
    assert "TIDAK STABIL" in result.notes


def test_copilot_flags_singular_model_as_critical():
    model = _house()
    for node in model.nodes.values():
        node.restraint = [False] * 6
    result = DirectStiffnessSolver(model).solve_static()
    out = copilot.review_analysis(result)
    codes = {f["code"] for f in out["findings"] if f["severity"] == "kritis"}
    assert "S-001" in codes
    assert out["requires_review"] is True


def test_healthy_analysis_has_no_critical():
    result = DirectStiffnessSolver(_house()).solve_static()
    out = copilot.review_analysis(result)
    assert out["by_severity"]["kritis"] == 0
    assert out["context"]["solver_status"] == "converged"


def test_drift_limit_triggers_warning():
    result = DirectStiffnessSolver(_house()).solve_static()
    out = copilot.review_analysis(result, drift_limit=result.max_displacement / 10)
    codes = {f["code"] for f in out["findings"]}
    assert "S-010" in codes


def test_no_drift_warning_when_within_limit():
    result = DirectStiffnessSolver(_house()).solve_static()
    out = copilot.review_analysis(result, drift_limit=result.max_displacement * 2)
    codes = {f["code"] for f in out["findings"]}
    assert "S-010" not in codes


def test_review_reports_extreme_members():
    result = DirectStiffnessSolver(_house()).solve_static()
    codes = {f["code"] for f in copilot.review_analysis(result)["findings"]}
    assert {"S-020", "S-021"} <= codes


def test_review_includes_reaction_summary():
    result = DirectStiffnessSolver(_house()).solve_static()
    codes = {f["code"] for f in copilot.review_analysis(result)["findings"]}
    assert "S-030" in codes


# ---------------------------------------------------------------------------
# suggest_alternatives
# ---------------------------------------------------------------------------
def test_large_deflection_suggests_options():
    out = copilot.suggest_alternatives(max_displacement=0.05, span=6.0)
    codes = {f["code"] for f in out["findings"]}
    assert "L-010" in codes
    assert len(out["context"]["alternatives"]) == 3


def test_small_deflection_has_no_stiffness_suggestion():
    out = copilot.suggest_alternatives(max_displacement=0.001, span=6.0)
    codes = {f["code"] for f in out["findings"]}
    assert "L-010" not in codes


def test_ratio_reported_correctly():
    out = copilot.suggest_alternatives(max_displacement=0.02, span=8.0)
    assert out["context"]["ratio"] == pytest.approx(400.0)


def test_zero_deflection_is_handled():
    out = copilot.suggest_alternatives(max_displacement=0.0, span=6.0)
    codes = {f["code"] for f in out["findings"]}
    assert "L-001" in codes
    assert out["context"]["ratio"] is None


def test_suggest_validates_span():
    with pytest.raises(copilot.CopilotError):
        copilot.suggest_alternatives(max_displacement=0.01, span=0)


def test_suggest_rejects_negative_displacement():
    with pytest.raises(copilot.CopilotError):
        copilot.suggest_alternatives(max_displacement=-1, span=6.0)


def test_every_suggestion_has_a_recheck_step():
    out = copilot.suggest_alternatives(max_displacement=0.05, span=6.0)
    for alt in out["context"]["alternatives"]:
        assert alt["check"].strip()


def test_closing_always_requires_engineer():
    out = copilot.suggest_alternatives(max_displacement=0.01, span=6.0)
    assert "insinyur penanggung jawab" in out["closing"]
