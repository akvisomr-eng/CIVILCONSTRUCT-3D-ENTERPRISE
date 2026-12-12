"""Solver benchmark / regression tests.

These enforce that the numerical engine matches closed-form analytical
solutions. They MUST remain passing; a failure means the solver is not
trustworthy for engineering use.
"""
import pytest

from cengine.model import (
    Material, Member, NodalLoad, Node, Section, StructuralModel,
)
from cengine.structural.benchmark import run_benchmarks
from cengine.structural.solver import DirectStiffnessSolver


def test_all_benchmarks_pass():
    results = run_benchmarks()
    assert results, "no benchmarks ran"
    failed = [r.name for r in results if not r.passed]
    assert not failed, f"Benchmark failures: {failed}"


def test_cantilever_tip_deflection():
    L, E, A, I, P = 4.0, 2.1e11, 0.01, 3.0e-4, 10000.0
    m = StructuralModel(id="c", name="c", dimension="2D")
    m.add_material(Material(id="M0", name="S", E=E, nu=0.3, rho=7850))
    m.add_section(Section(id="S0", name="s", A=A, Iz=I, Iy=I, J=1e-4))
    m.add_node(Node(id="A", x=0, y=0, restraint=[True, True, True]))
    m.add_node(Node(id="B", x=L, y=0))
    m.add_member(Member(id="M1", ni="A", nj="B", material_id="M0", section_id="S0", type="frame2d"))
    m.add_nodal_load(NodalLoad(node_id="B", fy=-P))
    r = DirectStiffnessSolver(m).solve_static()
    expected = -(P * L ** 3) / (3 * E * I)
    assert abs(r.displacements["B"][1] - expected) / abs(expected) < 1e-6


def test_reactions_sum_to_load():
    """Equilibrium: vertical support reactions must balance the applied load."""
    L, E, A, I, P = 6.0, 2.1e11, 0.01, 3.0e-4, 12000.0
    m = StructuralModel(id="ss", name="ss", dimension="2D")
    m.add_material(Material(id="M0", name="S", E=E, nu=0.3, rho=7850))
    m.add_section(Section(id="S0", name="s", A=A, Iz=I, Iy=I, J=1e-4))
    m.add_node(Node(id="L", x=0, y=0, restraint=[True, True, False]))
    m.add_node(Node(id="R", x=L, y=0, restraint=[False, True, False]))
    m.add_member(Member(id="B", ni="L", nj="R", material_id="M0", section_id="S0", type="frame2d"))
    m.add_nodal_load(NodalLoad(node_id="L", fy=-P / 2))
    m.add_nodal_load(NodalLoad(node_id="R", fy=-P / 2))
    r = DirectStiffnessSolver(m).solve_static()
    # Reactions are the force the supports exert on the structure (positive = up),
    # which must balance the downward applied load (-P).
    ry = sum(r.reactions[nid][1] for nid in r.reactions)
    assert abs(ry - P) < 1e-6


# ---------------------------------------------------------------------------
# 3D element / space-frame regression tests
# ---------------------------------------------------------------------------
import numpy as np

from cengine.structural.solver import _local_stiffness_3d


def test_3d_element_is_positive_semidefinite_with_six_rigid_modes():
    """The 3D frame element must be symmetric PSD with exactly 6 zero modes.

    Regression guard: an earlier build had the (w, theta_y) coupling sign
    inverted, producing two large NEGATIVE eigenvalues and a mechanism that
    reported absurd deflections.
    """
    E, G, A, Iy, Iz, J, L = 2.1e11, 8.0e10, 0.01, 1e-4, 2e-4, 1e-7, 4.0
    k = _local_stiffness_3d(E, G, A, Iy, Iz, J, L)
    assert np.allclose(k, k.T), "element stiffness must be symmetric"
    ev = np.linalg.eigvalsh(k)
    scale = ev[-1]
    assert ev[0] > -1e-9 * scale, f"negative eigenvalue {ev[0]} (indefinite element)"
    n_zero = int((np.abs(ev) < 1e-9 * scale).sum())
    assert n_zero == 6, f"expected 6 rigid-body zero modes, got {n_zero}"


def test_3d_space_frame_equilibrium_and_stability():
    """A braced 3D space frame must be stable and satisfy global equilibrium."""
    from cengine import demo_projects
    from cengine.structural.solver import DirectStiffnessSolver
    import math

    m = demo_projects.build_demo("space_frame_3d")
    solver = DirectStiffnessSolver(m)
    res = solver.solve_static()
    assert res.solver_status == "converged"

    # no mechanism: every free-DOF eigenvalue of Kff is strictly positive
    cons, _ = solver._constrained()
    free = [i for i in range(solver.N) if i not in set(cons)]
    ev = np.linalg.eigvalsh(solver.K[np.ix_(free, free)])
    assert ev[0] > 1e-3, f"structure is a mechanism (eigenvalue {ev[0]:.3e})"

    # global vertical equilibrium: reactions balance applied member loads
    applied = 0.0
    for ml in m.member_loads:
        a = m.nodes[m.members[ml.member_id].ni]
        b = m.nodes[m.members[ml.member_id].nj]
        applied += ml.w * math.dist((a.x, a.y, a.z), (b.x, b.y, b.z))
    reactions = sum(v[1] for v in res.reactions.values())
    assert abs(applied + reactions) / abs(applied) < 1e-9

    # a plausible deflection for a stiff braced frame (not the 1e14 m of a mechanism)
    assert 0.0 < res.max_displacement < 0.5
