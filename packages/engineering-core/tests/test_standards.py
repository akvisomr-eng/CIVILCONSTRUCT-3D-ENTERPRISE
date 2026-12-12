"""Regression tests for the standards registry.

Two classes of defect are guarded here, both of which were real:

1. Crossed titles — SNI 1726 (seismic) and SNI 1727 (loads) were swapped, and
   SNI 8460 was labelled as concrete compression testing instead of
   geotechnical design.
2. Editions that do not exist — `SNI 1726:2018` and `SNI 1729:2018` were
   invented; the published editions are 2019 and 2020.

A wrong standard reference is a design-safety defect, so these are assertions,
not documentation.
"""
from cengine import standards


def test_registry_is_not_empty():
    assert len(standards.list_standards()) == len(standards.REGISTRY)
    assert len(standards.list_standards()) >= 5


def test_sni_1726_is_seismic_not_loads():
    s = standards.get_standard("SNI 1726")
    assert "gempa" in s.title.lower()
    assert "ketahanan gempa" in s.title.lower()
    # The published edition is 2019; 2018 never existed and 2012 is superseded.
    assert "2019" in s.edition
    assert "2018" not in s.edition
    # Assert meaning, not language: the domain may be Indonesian.
    assert "seismik" in s.domain.lower() or "seismic" in s.domain.lower()
    assert "seismic" in s.modules


def test_sni_1727_is_loads_not_seismic():
    s = standards.get_standard("SNI 1727")
    assert "beban desain minimum" in s.title.lower()
    # Must not be described as the seismic standard.
    assert "ketahanan gempa" not in s.title.lower()
    assert "2020" in s.edition
    assert "asce 7-16" in s.edition.lower()
    assert "beban" in s.domain.lower() or "load" in s.domain.lower()
    # It must not claim earthquake content.
    assert "gempa" not in s.domain.lower() and "seismik" not in s.domain.lower()


def test_seismic_and_load_titles_are_not_interchangeable():
    a = standards.get_standard("SNI 1726")
    b = standards.get_standard("SNI 1727")
    assert a.title != b.title
    assert "gempa" in a.title.lower() and "gempa" not in b.title.lower()


def test_sni_1729_steel_edition_is_2020():
    s = standards.get_standard("SNI 1729")
    assert "baja" in s.title.lower()
    assert "2020" in s.edition
    assert "2018" not in s.edition
    assert "aisc 360" in s.edition.lower()


def test_sni_2847_concrete_is_aci_318():
    s = standards.get_standard("SNI 2847")
    assert "beton" in s.title.lower()
    assert "2019" in s.edition
    assert "aci 318" in s.edition.lower()


def test_sni_8460_is_geotechnical_not_concrete_testing():
    s = standards.get_standard("SNI 8460")
    assert "geoteknik" in s.title.lower()
    # The old, wrong label.
    assert "kuat tekan" not in s.title.lower()
    assert "beton" not in s.title.lower()
    assert "geoteknik" in s.domain.lower() or "geotechnical" in s.domain.lower()
    assert s.edition.startswith("2017")


def test_every_standard_declares_a_known_status():
    allowed = {"implemented", "partial", "planned", "visualization-only"}
    for s in standards.list_standards():
        assert s.validation_status in allowed, f"{s.code}: {s.validation_status}"
        assert s.title.strip()
        assert s.edition.strip()
        assert s.modules, f"{s.code} has no modules"
        assert s.reference_clauses.strip()


def test_no_standard_claims_to_be_implemented():
    """Nothing may be advertised as a finished design check.

    Section properties are implemented; *code design checks* are not, and the
    platform must never imply otherwise.
    """
    for s in standards.list_standards():
        assert s.validation_status != "implemented", (
            f"{s.code} claims a completed design module; that is not true yet"
        )


def test_active_standards_filters_unknown_codes():
    got = standards.active_standards(["SNI 1726", "TIDAK ADA", "SNI 1727"])
    assert [s.code for s in got] == ["SNI 1726", "SNI 1727"]
    assert standards.active_standards([]) == []
