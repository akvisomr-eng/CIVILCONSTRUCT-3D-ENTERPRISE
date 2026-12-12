"""Unit tests for geometry, section properties and terrain engines."""
import math

import numpy as np

from cengine import geometry, sections, terrain
from cengine.sections import SectionProperties, compute_section


def test_rectangle_section_properties():
    # 200 mm wide (z) x 400 mm deep (y)
    p = compute_section("rectangle", name="R", b=200, h=400)
    assert abs(p.A - 200 * 400) < 1e-6
    # I about strong axis (bending in x-y plane, about z) = b h^3 / 12
    assert abs(p.Iz - 200 * 400 ** 3 / 12) < 1e-3
    assert abs(p.Iy - 400 * 200 ** 3 / 12) < 1e-3
    # section moduli
    assert abs(p.Sz - p.Iz / (400 / 2)) < 1e-3
    # radius of gyration
    assert abs(p.rz - math.sqrt(p.Iz / p.A)) < 1e-6


def test_ibeam_via_composite_matches_reference():
    # W-style I beam: depth 400, flange 200, web 10, flange thick 15
    p = compute_section("I", name="I40", d=400, bf=200, tw=10, tf=15)
    # recompute analytically
    A = 2 * 200 * 15 + (400 - 2 * 15) * 10
    Iz = 200 * 400 ** 3 / 12 - (200 - 10) * (400 - 2 * 15) ** 3 / 12
    assert abs(p.A - A) < 1e-3
    assert abs(p.Iz - Iz) < 1e-1  # mm^4 tolerance
    assert p.weight_per_m > 0


def test_chs_properties():
    p = compute_section("CHS", name="CHS", D=168, t=8)
    d_in = 168 - 2 * 8
    A = math.pi / 4 * (168 ** 2 - d_in ** 2)
    assert abs(p.A - A) < 1e-3
    Iz = math.pi / 64 * (168 ** 4 - d_in ** 4)
    assert abs(p.Iz - Iz) < 1e-1
    assert abs(p.Iz - p.Iy) < 1e-6  # circular symmetry


def test_standard_library_loads():
    lib = sections.STANDARD_SECTIONS
    assert "W310x97" in lib or any("310" in k for k in lib)
    for s in lib.values():
        assert s.A > 0 and s.Iz > 0 and s.Iy > 0


def test_shoelace_and_perimeter():
    # unit square
    sq = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
    assert abs(geometry.shoelace_area(sq) - 1.0) < 1e-9
    assert abs(geometry.polygon_perimeter(sq) - 4.0) < 1e-9


def test_frame3d_basis_right_handed():
    ex, ey, ez = geometry.frame3d_basis((0, 0, 0), (1, 0, 0))
    # ex along x, ey along y (up), ez along z -> right handed
    cross = geometry.vcross(ex, ey)
    assert np.allclose(cross, ez, atol=1e-9)


def test_terrain_cut_fill_known():
    # design is uniformly +1 m above existing -> pure fill of area*1
    nx = ny = 5
    dx = dy = 2.0
    existing = terrain.GridSurface.from_function(
        lambda x, y: 0.0, x0=0, y0=0, dx=dx, dy=dy, nx=nx, ny=ny)
    design = terrain.GridSurface.from_function(
        lambda x, y: 1.0, x0=0, y0=0, dx=dx, dy=dy, nx=nx, ny=ny)
    vol = terrain.volume_between(existing, design)
    # interior cells: (nx-1)*(ny-1) = 16 cells, each area 4 m^2, avg 1 m
    assert abs(vol["fill"] - 16 * dx * dy * 1.0) < 1e-6
    assert abs(vol["cut"]) < 1e-9
    assert abs(vol["net"] - vol["fill"]) < 1e-9


def test_terrain_contour_runs():
    surf = terrain.GridSurface.from_function(
        lambda x, y: x, x0=0, y0=0, dx=1.0, dy=1.0, nx=10, ny=10)
    segs = surf.contour(level=4.5)
    assert len(segs) > 0
