"""Benchmark suite: validate the solver against closed-form analytical solutions.

Every numerical result in this platform must be traceable to a solver, method,
materials and geometry. These benchmarks are the *independent verification*: if
any of them fail the solver is not trustworthy and must not be used for design.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List

from ..model import (
    Material, Member, NodalLoad, Node, Section, StructuralModel,
)
from ..sections import compute_section
from .solver import DirectStiffnessSolver


@dataclass
class BenchmarkResult:
    name: str
    passed: bool
    computed: float
    expected: float
    rel_error: float
    tolerance: float
    detail: str = ""


def _steel(E=2.0e11, A=1.0, Iz=1.0):
    return Material(id="M0", name="Steel", E=E, nu=0.3, rho=7850.0, fy=355e6, kind="steel"), \
           Section(id="S0", name="Sec", A=A, Iz=Iz, Iy=Iz, J=1e-4, rz=0.1, ry=0.1, source="test")


def _line_beam_2d(L, E, A, I, n_elem, pin_left=True, pin_right=True):
    """Build a 2D frame beam along +x from 0..L with n_elem elements."""
    mat, sec = _steel(E, A, I)
    m = StructuralModel(id="beam", name="beam", dimension="2D")
    m.add_material(mat)
    m.add_section(sec)
    nx = n_elem + 1
    for i in range(nx):
        x = L * i / n_elem
        rest = [False, False, False]
        if i == 0 and pin_left:
            rest = [True, True, False]  # pin
        if i == nx - 1 and pin_right:
            rest = [True, True, False]  # pin/roller (uy fixed)
        m.add_node(Node(id=f"N{i}", x=x, y=0.0, restraint=rest))
    for i in range(n_elem):
        m.add_member(Member(id=f"E{i}", ni=f"N{i}", nj=f"N{i+1}",
                            material_id="M0", section_id="S0", type="frame2d"))
    return m


def bench_cantilever_point_load() -> BenchmarkResult:
    L, E, A, I, P = 4.0, 2.1e11, 0.01, 3.0e-4, 10000.0
    mat, sec = _steel(E, A, I)
    m = StructuralModel(id="cant", name="cantilever", dimension="2D")
    m.add_material(mat); m.add_section(sec)
    m.add_node(Node(id="A", x=0, y=0, restraint=[True, True, True]))
    m.add_node(Node(id="B", x=L, y=0))
    m.add_member(Member(id="M1", ni="A", nj="B", material_id="M0", section_id="S0", type="frame2d"))
    m.add_nodal_load(NodalLoad(node_id="B", fy=-P))
    r = DirectStiffnessSolver(m).solve_static()
    disp = r.displacements["B"][1]  # uy
    expected = -(P * L ** 3) / (3 * E * I)
    rel = abs(disp - expected) / abs(expected)
    moment = r.member_forces["M1"].moment_z_i
    moment_ok = abs(abs(moment) - P * L) / (P * L) < 0.02
    return BenchmarkResult(
        name="Cantilever 2D - tip point load deflection & support moment",
        passed=(rel < 0.01) and moment_ok, computed=disp, expected=expected,
        rel_error=rel, tolerance=0.01,
        detail=f"uy={disp:.3e} (exp {expected:.3e}); M_support={moment:.1f} N·m (exp {P*L:.1f})")


def bench_ss_point_load() -> BenchmarkResult:
    L, E, A, I, P = 6.0, 2.1e11, 0.01, 3.0e-4, 12000.0
    m = _line_beam_2d(L, E, A, I, n_elem=20)
    mid = "N10"
    m.add_nodal_load(NodalLoad(node_id=mid, fy=-P))
    r = DirectStiffnessSolver(m).solve_static()
    disp = r.displacements[mid][1]
    expected = -(P * L ** 3) / (48 * E * I)
    rel = abs(disp - expected) / abs(expected)
    # max moment at midspan = P L / 4 (from the loaded member at mid node)
    mids = list(r.member_forces.values())
    max_moment = max(abs(mf.moment_z_i) for mf in mids)
    moment_ok = abs(max_moment - P * L / 4) / (P * L / 4) < 0.02
    return BenchmarkResult(
        name="Simply supported 2D - central point load",
        passed=(rel < 0.01) and moment_ok, computed=disp, expected=expected,
        rel_error=rel, tolerance=0.01,
        detail=f"midspan uy={disp:.3e} (exp {expected:.3e}); Mmax={max_moment:.1f} (exp {P*L/4:.1f})")


def bench_ss_udl() -> BenchmarkResult:
    L, E, A, I, w = 6.0, 2.1e11, 0.01, 3.0e-4, -5000.0  # w N/m (downward)
    m = _line_beam_2d(L, E, A, I, n_elem=20)
    # apply UDL to every member
    from ..model import MemberLoad
    for mid in list(m.members.keys()):
        m.add_member_load(MemberLoad(member_id=mid, type="UDL", w=w))
    r = DirectStiffnessSolver(m).solve_static()
    mid = "N10"
    disp = r.displacements[mid][1]
    expected = -(5 * abs(w) * L ** 4) / (384 * E * I)
    rel = abs(disp - expected) / abs(expected)
    return BenchmarkResult(
        name="Simply supported 2D - uniform distributed load",
        passed=rel < 0.02, computed=disp, expected=expected, rel_error=rel,
        tolerance=0.02, detail=f"midspan uy={disp:.3e} (exp {expected:.3e})")


def bench_2bar_truss() -> BenchmarkResult:
    L, H, P = 4.0, 3.0, 6000.0
    mat, sec = _steel(E=2.0e11, A=5.0e-3, Iz=1e-5)
    m = StructuralModel(id="truss", name="triangular pin-jointed truss", dimension="2D")
    m.add_material(mat); m.add_section(sec)
    m.add_node(Node(id="A", x=0, y=0, restraint=[True, True, False]))
    m.add_node(Node(id="B", x=L, y=0, restraint=[False, True, False]))
    m.add_node(Node(id="C", x=L / 2, y=H))
    # stable 3-member truss (m + r = 2j): add the base member A-B
    m.add_member(Member(id="AB", ni="A", nj="B", material_id="M0", section_id="S0", type="truss2d"))
    m.add_member(Member(id="AC", ni="A", nj="C", material_id="M0", section_id="S0", type="truss2d"))
    m.add_member(Member(id="BC", ni="B", nj="C", material_id="M0", section_id="S0", type="truss2d"))
    m.add_nodal_load(NodalLoad(node_id="C", fy=-P))
    r = DirectStiffnessSolver(m).solve_static()
    length = ((L / 2) ** 2 + H ** 2) ** 0.5
    expected = P * length / (2 * H)  # tension in AC and BC
    n_ac = r.member_forces["AC"].axial_i
    rel = abs(abs(n_ac) - expected) / expected
    return BenchmarkResult(
        name="Triangular pin-jointed truss - member axial force",
        passed=rel < 0.01, computed=n_ac, expected=expected, rel_error=rel,
        tolerance=0.01, detail=f"N_AC={n_ac:.1f} N (exp {expected:.1f} N tension)")


def bench_3d_cantilever() -> BenchmarkResult:
    L, E, A, Iz, P = 5.0, 2.1e11, 0.02, 8.0e-4, 8000.0
    mat, sec = _steel(E, A, Iz)
    m = StructuralModel(id="c3d", name="3D cantilever", dimension="3D")
    m.add_material(mat); m.add_section(sec)
    m.add_node(Node(id="A", x=0, y=0, z=0, restraint=[True] * 6))
    m.add_node(Node(id="B", x=L, y=0, z=0))
    m.add_member(Member(id="M1", ni="A", nj="B", material_id="M0", section_id="S0", type="frame3d"))
    m.add_nodal_load(NodalLoad(node_id="B", fy=-P))
    r = DirectStiffnessSolver(m).solve_static()
    disp = r.displacements["B"][1]
    expected = -(P * L ** 3) / (3 * E * Iz)
    rel = abs(disp - expected) / abs(expected)
    return BenchmarkResult(
        name="3D cantilever - tip vertical load deflection",
        passed=rel < 0.01, computed=disp, expected=expected, rel_error=rel,
        tolerance=0.01, detail=f"uy={disp:.3e} (exp {expected:.3e})")


def bench_3d_torsion_and_weak_axis() -> BenchmarkResult:
    """3D cantilever under a weak-axis tip load.

    Loading in local z exercises Iy (bending about y) and the (w, theta_y)
    coupling whose sign was previously inverted, which made the 3D element
    indefinite. The closed-form tip deflection is PL^3/(3 E Iy).
    """
    L, E, A, Iz, Iy, P = 4.0, 2.1e11, 0.02, 8.0e-4, 2.0e-4, 5000.0
    mat, sec = _steel(E, A, Iz)
    sec.Iy = Iy
    sec.J = 1.0e-6
    m = StructuralModel(id="c3d_w", name="3D weak axis", dimension="3D")
    m.add_material(mat); m.add_section(sec)
    m.add_node(Node(id="A", x=0, y=0, z=0, restraint=[True] * 6))
    m.add_node(Node(id="B", x=L, y=0, z=0))
    m.add_member(Member(id="M1", ni="A", nj="B", material_id="M0", section_id="S0", type="frame3d"))
    m.add_nodal_load(NodalLoad(node_id="B", fz=P))
    r = DirectStiffnessSolver(m).solve_static()
    disp = r.displacements["B"][2]
    expected = (P * L ** 3) / (3 * E * Iy)
    rel = abs(disp - expected) / abs(expected)
    return BenchmarkResult(
        name="3D cantilever - weak-axis (Iz/Iy coupling) tip load",
        passed=rel < 0.01, computed=disp, expected=expected, rel_error=rel,
        tolerance=0.01, detail=f"uz={disp:.3e} (exp {expected:.3e})")


def bench_ss_modal() -> BenchmarkResult:
    L, E, A, I, rho = 6.0, 2.1e11, 0.01, 3.0e-4, 7850.0
    mat, sec = _steel(E, A, I)
    mat.rho = rho
    m = _line_beam_2d(L, E, A, I, n_elem=20)
    r = DirectStiffnessSolver(m).solve_modal(num_modes=1)
    f = r.frequencies_hz[0]
    mu = rho * A
    expected = (math.pi ** 2 / L ** 2) * (E * I / mu) ** 0.5 / (2 * math.pi)
    rel = abs(f - expected) / expected
    return BenchmarkResult(
        name="Simply supported beam - 1st natural frequency",
        passed=rel < 0.03, computed=f, expected=expected, rel_error=rel,
        tolerance=0.03, detail=f"f1={f:.4f} Hz (exp {expected:.4f} Hz)")


def run_benchmarks() -> List[BenchmarkResult]:
    return [
        bench_cantilever_point_load(),
        bench_ss_point_load(),
        bench_ss_udl(),
        bench_2bar_truss(),
        bench_3d_cantilever(),
        bench_3d_torsion_and_weak_axis(),
        bench_ss_modal(),
    ]


def report() -> str:
    results = run_benchmarks()
    lines = ["Solver benchmark report", "=" * 60]
    ok = 0
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        ok += int(r.passed)
        lines.append(f"[{status}] {r.name}")
        lines.append(f"        computed={r.computed:.6g}  expected={r.expected:.6g}  "
                     f"rel_err={r.rel_error:.4%}  tol={r.tolerance:.2%}")
        lines.append(f"        {r.detail}")
    lines.append("=" * 60)
    lines.append(f"{ok}/{len(results)} benchmarks passed")
    return "\n".join(lines)


if __name__ == "__main__":
    print(report())
