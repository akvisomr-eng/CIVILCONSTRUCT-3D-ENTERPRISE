"""Verifikasi kendali mutu (#25) dan HSE (#26).

Termasuk uji aturan produk: modul TIDAK BOLEH menyatakan pekerjaan "aman".
"""
from __future__ import annotations

import pytest

from cengine import quality as Q
from cengine.quality import Hazard, InspectionItem


# ---------------------------------------------------------------------------
# Uji terima (acceptance sampling)
# ---------------------------------------------------------------------------
def test_accept_when_defects_at_limit():
    plan = Q.AcceptanceSampling(n=20, c=2)
    r = plan.decide(2)
    assert r["accepted"] is True
    assert r["decision"] == "terima"
    assert r["margin"] == 0


def test_reject_when_defects_exceed_limit():
    plan = Q.AcceptanceSampling(n=20, c=2)
    r = plan.decide(3)
    assert r["accepted"] is False
    assert r["decision"] == "tolak"
    assert r["margin"] == -1


def test_zero_defects_accepted():
    assert Q.AcceptanceSampling(10, 1).decide(0)["accepted"] is True


def test_reject_plan_with_c_not_less_than_n():
    """c >= n membuat rencana tak bermakna: selalu terima."""
    with pytest.raises(ValueError) as exc:
        Q.AcceptanceSampling(n=5, c=5)
    assert "lebih kecil" in str(exc.value)


def test_reject_negative_defects():
    with pytest.raises(ValueError):
        Q.AcceptanceSampling(10, 1).decide(-1)


def test_reject_defects_above_sample_size():
    with pytest.raises(ValueError):
        Q.AcceptanceSampling(10, 1).decide(11)


def test_sampling_plan_comes_from_user_not_module():
    notes = " ".join(Q.AcceptanceSampling(10, 1).decide(0)["notes"]).lower()
    assert "masukan pengguna" in notes


def test_sampling_does_not_claim_safety():
    notes = " ".join(Q.AcceptanceSampling(10, 1).decide(0)["notes"]).lower()
    assert "tidak menyatakan struktur aman" in notes


# ---------------------------------------------------------------------------
# Checklist inspeksi
# ---------------------------------------------------------------------------
def test_incomplete_checklist_is_not_closed():
    s = Q.inspection_summary(Q.demo_inspection())
    assert s["closed"] is False
    assert s["open"] == 1
    assert "terbuka" in s["verdict"] or "ditolak" in s["verdict"]


def test_failed_item_prevents_closure():
    items = [
        InspectionItem("A", "x", "lulus"),
        InspectionItem("B", "y", "gagal"),
    ]
    s = Q.inspection_summary(items)
    assert s["closed"] is False
    assert s["verdict"].startswith("ditolak")


def test_all_passed_is_closed():
    items = [InspectionItem("A", "x", "lulus"), InspectionItem("B", "y", "lulus")]
    s = Q.inspection_summary(items)
    assert s["closed"] is True
    assert s["completion_percent"] == 100.0


def test_open_items_are_not_counted_as_passed():
    """Inti kejujuran checklist: 'belum' bukan lulus."""
    items = [InspectionItem("A", "x", "belum")] * 3
    s = Q.inspection_summary(items)
    assert s["passed"] == 0
    assert s["open"] == 3
    assert s["complete"] is False


def test_unknown_status_rejected():
    with pytest.raises(ValueError) as exc:
        Q.inspection_summary([InspectionItem("A", "x", "mungkin-lulus")])
    assert "mungkin-lulus" in str(exc.value)


def test_empty_checklist_rejected():
    with pytest.raises(ValueError):
        Q.inspection_summary([])


def test_checklist_states_authority():
    notes = " ".join(Q.inspection_summary([InspectionItem("A", "x", "lulus")])["notes"]).lower()
    assert "pengawas" in notes or "ahli" in notes


# ---------------------------------------------------------------------------
# Kuat tekan beton
# ---------------------------------------------------------------------------
def test_strength_accepted_when_average_and_minimum_pass():
    r = Q.concrete_strength_result(design_strength=30, results=[33.2, 31.5, 29.8, 34.1])
    assert r["accepted"] is True
    assert r["average"] == pytest.approx(32.15)
    assert r["minimum"] == pytest.approx(29.8)


def test_strength_rejected_when_minimum_below_threshold():
    """30 × 0.85 = 25.5 ; nilai 24.0 gagal walau rata-rata tinggi."""
    r = Q.concrete_strength_result(design_strength=30, results=[40, 40, 24])
    assert r["minimum_ok"] is False
    assert r["accepted"] is False


def test_strength_rejected_when_average_below_design():
    r = Q.concrete_strength_result(design_strength=30, results=[27, 28])
    assert r["average_ok"] is False
    assert r["accepted"] is False


def test_strength_custom_min_ratio():
    r = Q.concrete_strength_result(design_strength=30, results=[26, 35], min_ratio=0.95)
    assert r["threshold_min"] == pytest.approx(28.5)
    assert r["minimum_ok"] is False


def test_strength_validates_inputs():
    with pytest.raises(ValueError):
        Q.concrete_strength_result(design_strength=0, results=[30])
    with pytest.raises(ValueError):
        Q.concrete_strength_result(design_strength=30, results=[])
    with pytest.raises(ValueError):
        Q.concrete_strength_result(design_strength=30, results=[-1])


def test_strength_states_criteria_are_simplified():
    r = Q.concrete_strength_result(design_strength=30, results=[31])
    notes = " ".join(r["notes"]).lower()
    assert "sederhana" in notes
    assert "bukan" in notes


# ---------------------------------------------------------------------------
# HSE: skor risiko
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("likelihood,severity,score,level", [
    (1, 1, 1, "rendah"),
    (2, 2, 4, "rendah"),
    (1, 5, 5, "sedang"),
    (3, 3, 9, "sedang"),
    (2, 5, 10, "tinggi"),
    (3, 5, 15, "tinggi"),
    (4, 4, 16, "ekstrem"),
    (5, 5, 25, "ekstrem"),
])
def test_risk_matrix_bands(likelihood, severity, score, level):
    r = Q.risk_score(likelihood, severity)
    assert r["score"] == score
    assert r["level"] == level


def test_extreme_risk_requires_work_stoppage():
    r = Q.risk_score(5, 5)
    assert "hentikan" in r["required_action"].lower()


def test_risk_rejects_out_of_range():
    with pytest.raises(ValueError):
        Q.risk_score(0, 3)
    with pytest.raises(ValueError):
        Q.risk_score(3, 6)


def test_risk_labels_are_human_readable():
    r = Q.risk_score(3, 5)
    assert r["likelihood_label"] == "mungkin"
    assert r["severity_label"] == "fatal"


# ---------------------------------------------------------------------------
# HSE: register bahaya
# ---------------------------------------------------------------------------
def test_register_sorted_by_score_descending():
    h = Q.hazard_register(Q.demo_hazards())
    scores = [x["score"] for x in h["hazards"]]
    assert scores == sorted(scores, reverse=True)


def test_register_highest_matches_max():
    h = Q.hazard_register(Q.demo_hazards())
    assert h["highest"]["score"] == max(x["score"] for x in h["hazards"])


def test_register_flags_stop_work_when_extreme():
    hazards = [Hazard("X", "jatuh", 5, 5)]
    h = Q.hazard_register(hazards)
    assert h["stop_work_required"] is True


def test_register_no_stop_work_when_moderate():
    hazards = [Hazard("X", "debu", 2, 2)]
    h = Q.hazard_register(hazards)
    assert h["stop_work_required"] is False


def test_register_rejects_empty():
    with pytest.raises(ValueError):
        Q.hazard_register([])


def test_register_counts_by_level():
    h = Q.hazard_register(Q.demo_hazards())
    assert sum(h["by_level"].values()) == h["count"]


# ---------------------------------------------------------------------------
# Aturan produk: TIDAK PERNAH menyatakan "aman"
# ---------------------------------------------------------------------------
def _all_text(obj) -> str:
    """Kumpulkan seluruh string dari struktur bersarang."""
    parts = []
    if isinstance(obj, dict):
        for v in obj.values():
            parts.append(_all_text(v))
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            parts.append(_all_text(v))
    elif isinstance(obj, str):
        parts.append(obj)
    return " ".join(parts).lower()


def test_no_module_output_claims_work_is_safe():
    """Aturan produk: AI/sistem hanya menyarankan, tidak pernah menyatakan aman.

    Kata "aman" boleh muncul HANYA dalam kalimat penyangkalan.
    """
    outputs = [
        Q.risk_score(3, 5),
        Q.hazard_register(Q.demo_hazards()),
        Q.inspection_summary(Q.demo_inspection()),
        Q.concrete_strength_result(design_strength=30, results=[33, 34]),
        Q.AcceptanceSampling(10, 1).decide(0),
        Q.ppe_matrix(["struktur", "pengelasan"]),
    ]
    for out in outputs:
        text = _all_text(out)
        if "aman" in text:
            # setiap kemunculan harus berada dalam kalimat penyangkalan
            idx = text.find("aman")
            while idx != -1:
                window = text[max(0, idx - 60):idx + 40]
                assert ("tidak" in window or "bukan" in window), (
                    f"Modul menyatakan 'aman' tanpa penyangkalan: ...{window}...")
                idx = text.find("aman", idx + 1)


# ---------------------------------------------------------------------------
# APD
# ---------------------------------------------------------------------------
def test_ppe_combines_multiple_trades():
    r = Q.ppe_matrix(["struktur", "pengelasan"])
    assert "helm_las" in r["combined"]
    assert "rompi" in r["combined"]
    assert r["complete"] is True


def test_ppe_reports_unknown_work_type():
    r = Q.ppe_matrix(["struktur", "menyelam"])
    assert r["unknown_work_types"] == ["menyelam"]
    assert r["complete"] is False


def test_ppe_requires_at_least_one_work_type():
    with pytest.raises(ValueError):
        Q.ppe_matrix([])


def test_ppe_combined_is_sorted_unique():
    r = Q.ppe_matrix(["struktur", "galian"])
    assert r["combined"] == sorted(set(r["combined"]))
