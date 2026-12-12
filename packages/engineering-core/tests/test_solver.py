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
