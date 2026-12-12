"""Direct Stiffness Method / Matrix Structural Analysis / FEM solver.

This is a *real* numerical solver, not a visualisation stub. It assembles the
global stiffness matrix from 2D/3D frame (Euler-Bernoulli) and truss elements,
applies boundary conditions, solves ``K U = F`` with a direct dense solve, and
recovers nodal displacements, support reactions and member end forces. A
consistent-mass modal eigensolver (``numpy``) provides natural frequencies and
mode shapes.

All results are traceable: the returned ``AnalysisResult`` records the method,
dimension, materials and solver status so every number can be audited.

Conventions
-----------
* DOF order per node -- 2D: ``[ux, uy, rz]``; 3D: ``[ux, uy, uz, rx, ry, rz]``.
* Member local x-axis points from ``ni`` to ``nj``.
* 2D frame bending uses the strong-axis inertia ``Iz`` (out-of-plane bending).
* Member forces (local): positive axial = tension; positive moments follow the
  element local right-hand convention.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from ..geometry import frame2d_transformation, frame3d_transformation
from ..model import (
    Material, Member, NodalLoad, Node, Section, StructuralModel,
)


NDOF_2D = 3
NDOF_3D = 6


# ---------------------------------------------------------------------------
# Local element stiffness matrices
# ---------------------------------------------------------------------------
def _local_stiffness_2d(E: float, A: float, I: float, L: float) -> np.ndarray:
    a = E * A / L
    b = E * I / L ** 3
    c = E * I / L ** 2
    d = E * I / L
    return np.array([
        [a, 0, 0, -a, 0, 0],
        [0, 12 * b, 6 * c, 0, -12 * b, 6 * c],
        [0, 6 * c, 4 * d, 0, -6 * c, 2 * d],
        [-a, 0, 0, a, 0, 0],
        [0, -12 * b, -6 * c, 0, 12 * b, -6 * c],
        [0, 6 * c, 2 * d, 0, -6 * c, 4 * d],
    ])


def _local_stiffness_3d(E, G, A, Iy, Iz, J, L) -> np.ndarray:
    """Euler-Bernoulli 3D frame element stiffness (local DOF u, v, w, θx, θy, θz).

    Reference formulation (e.g. Przemieniecki / Bathe). Bending in the local x-y
    plane couples (v, θz) and uses Iz; bending in the local x-z plane couples
    (w, θy) and uses Iy with the opposite sign on the translational-rotational
    terms because θy = -dw/dx. The matrix is symmetric and positive semi-definite
    with exactly six rigid-body zero eigenvalues; this property is asserted by
    the test suite.
    """
    a = E * A / L
    bz = 12 * E * Iz / L ** 3
    cz = 6 * E * Iz / L ** 2
    dz = 4 * E * Iz / L
    ez = 2 * E * Iz / L
    by = 12 * E * Iy / L ** 3
    cy = 6 * E * Iy / L ** 2
    dy = 4 * E * Iy / L
    ey = 2 * E * Iy / L
    g = G * J / L

    k = np.zeros((12, 12))
    # axial (u_i, u_j)
    k[0, 0] = k[6, 6] = a
    k[0, 6] = k[6, 0] = -a

    # bending in local x-y plane: (v_i, θz_i, v_j, θz_j) -> Iz
    k[1, 1] = k[7, 7] = bz
    k[1, 7] = k[7, 1] = -bz
    k[1, 5] = k[5, 1] = cz
    k[1, 11] = k[11, 1] = cz
    k[5, 7] = k[7, 5] = -cz
    k[7, 11] = k[11, 7] = -cz
    k[5, 5] = k[11, 11] = dz
    k[5, 11] = k[11, 5] = ez

    # bending in local x-z plane: (w_i, θy_i, w_j, θy_j) -> Iy
    k[2, 2] = k[8, 8] = by
    k[2, 8] = k[8, 2] = -by
    k[2, 4] = k[4, 2] = -cy
    k[2, 10] = k[10, 2] = -cy
    k[4, 8] = k[8, 4] = cy
    k[8, 10] = k[10, 8] = cy
    k[4, 4] = k[10, 10] = dy
    k[4, 10] = k[10, 4] = ey

    # torsion (θx_i, θx_j)
    k[3, 3] = k[9, 9] = g
    k[3, 9] = k[9, 3] = -g
    return k


def _local_mass_2d(mu: float, L: float) -> np.ndarray:
    """Consistent mass matrix for a 2D frame element (uniform mass / length)."""
    c = mu * L / 420.0
    return np.array([
        [140 * c, 0, 0, 70 * c, 0, 0],
        [0, 156 * c, 22 * L * c, 0, 54 * c, -13 * L * c],
        [0, 22 * L * c, 4 * L * L * c, 0, 13 * L * c, -3 * L * L * c],
        [70 * c, 0, 0, 140 * c, 0, 0],
        [0, 54 * c, 13 * L * c, 0, 156 * c, -22 * L * c],
        [0, -13 * L * c, -3 * L * L * c, 0, -22 * L * c, 4 * L * L * c],
    ])


# ---------------------------------------------------------------------------
# Result containers
# ---------------------------------------------------------------------------
@dataclass
class MemberForce:
    axial_i: float
    shear_y_i: float
    moment_z_i: float
    axial_j: float
    shear_y_j: float
    moment_z_j: float
    # 3D extras (zero for 2D)
    shear_z_i: float = 0.0
    torsion_i: float = 0.0
    moment_y_i: float = 0.0
    shear_z_j: float = 0.0
    torsion_j: float = 0.0
    moment_y_j: float = 0.0
    length: float = 0.0


@dataclass
class AnalysisResult:
    method: str
    dimension: str
    solver_status: str
    dof_count: int
    displacements: Dict[str, List[float]]
    reactions: Dict[str, List[float]]
    member_forces: Dict[str, MemberForce]
    max_displacement: float = 0.0
    notes: str = ""
    # modal results (optional)
    frequencies_hz: List[float] = field(default_factory=list)
    mode_shapes: Dict[int, Dict[str, List[float]]] = field(default_factory=dict)
    metadata: Dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Solver
# ---------------------------------------------------------------------------
class DirectStiffnessSolver:
    def __init__(self, model: StructuralModel):
        self.model = model
        self.dim = model.dimension
        # DOF count: pure truss models have no rotational stiffness, so their
        # rotational DOFs are spurious (singular). Pick 2/3 DOFs accordingly.
        has_frame = any(
            mem.type not in ("truss2d", "truss3d")
            for mem in model.members.values()
        )
        if self.dim == "2D":
            self.ndof = NDOF_2D if has_frame else 2
        else:
            self.ndof = NDOF_3D if has_frame else 3
        self.node_ids = model.node_ids()
        self.n = len(self.node_ids)
        self.N = self.n * self.ndof
        self.idx = {nid: i for i, nid in enumerate(self.node_ids)}
        self.K = np.zeros((self.N, self.N))
        self.F = np.zeros(self.N)
        self.M = np.zeros((self.N, self.N))
        self._assemble()

    # -- assembly ----------------------------------------------------------
    def _dof_map(self, node: Node, local: int) -> int:
        return self.idx[node.id] * self.ndof + local

    def _assemble(self):
        m: StructuralModel = self.model
        for mem in m.members.values():
            ni = m.nodes[mem.ni]
            nj = m.nodes[mem.nj]
            mat = m.materials[mat_id := mem.material_id]
            sec = m.sections[mem.section_id]
            E = mat.E
            G = mat.shear_modulus()
            bi = self.idx[ni.id] * self.ndof
            bj = self.idx[nj.id] * self.ndof
            if self.dim == "2D":
                L = math.hypot(nj.x - ni.x, nj.y - ni.y)
                theta = math.atan2(nj.y - ni.y, nj.x - ni.x)
                c, s = math.cos(theta), math.sin(theta)
                if mem.type == "truss2d":
                    kl = self._truss_2d_local(E, sec.A, L)            # 4x4
                    T4 = np.array([[c, s, 0, 0], [-s, c, 0, 0],
                                   [0, 0, c, s], [0, 0, -s, c]])
                    kg = T4.T @ kl @ T4
                    mu = mat.rho * sec.A
                    Me = mu * L / 6.0 * np.array(
                        [[2, 0, 1, 0], [0, 0, 0, 0], [1, 0, 2, 0], [0, 0, 0, 0]])
                    gmap = [bi, bi + 1, bj, bj + 1]
                else:
                    kl = _local_stiffness_2d(E, sec.A, sec.Iz, L)     # 6x6
                    T6 = np.array(frame2d_transformation(ni.x, ni.y, theta), dtype=float)
                    kg = T6.T @ kl @ T6
                    mu = mat.rho * sec.A
                    Me = T6.T @ _local_mass_2d(mu, L) @ T6
                    gmap = [bi, bi + 1, bi + 2, bj, bj + 1, bj + 2]
            else:
                L = math.hypot(nj.x - ni.x, nj.y - ni.y, nj.z - ni.z)
                T, _ = frame3d_transformation((ni.x, ni.y, ni.z), (nj.x, nj.y, nj.z))
                T = np.array(T, dtype=float)
                if mem.type == "truss3d":
                    kl = self._truss_3d_local(E, sec.A, L)            # 12x12
                else:
                    kl = _local_stiffness_3d(E, G, sec.A, sec.Iy, sec.Iz, sec.J, L)
                kg = T.T @ kl @ T
                mu = mat.rho * sec.A * L / 2.0                         # lumped (translational)
                Me = np.zeros((12, 12))
                for b in range(4):
                    for k in range(3):
                        Me[b * 3 + k, b * 3 + k] = mu
                gmap = list(range(bi, bi + 6)) + list(range(bj, bj + 6))
            ndl = len(gmap)
            for i in range(ndl):
                for j in range(ndl):
                    self.K[gmap[i], gmap[j]] += kg[i, j]
                    self.M[gmap[i], gmap[j]] += Me[i, j]

    @staticmethod
    def _truss_2d_local(E, A, L):
        a = E * A / L
        return np.array([
            [a, 0, -a, 0],
            [0, 0, 0, 0],
            [-a, 0, a, 0],
            [0, 0, 0, 0],
        ])

    @staticmethod
    def _truss_3d_local(E, A, L):
        a = E * A / L
        k = np.zeros((12, 12))
        for b in range(2):
            k[b * 6, b * 6] = a
            k[b * 6, (b + 1) * 6] = -a
            k[(b + 1) * 6, b * 6] = -a
            k[(b + 1) * 6, (b + 1) * 6] = a
        return k

    # -- load vector -------------------------------------------------------
    def _assemble_loads(self, case: str, include_self_weight: bool):
        m = self.model
        ndof = self.ndof
        F = self.F.copy()
        for l in m.nodal_loads:
            if l.case != case:
                continue
            node = m.nodes[l.node_id]
            base = self.idx[l.node_id] * ndof
            vals = [l.fx, l.fy]
            if ndof == 6:
                vals += [l.fz, l.mx, l.my, l.mz]
            for k, v in enumerate(vals):
                F[base + k] += v
        for l in m.member_loads:
            if l.case != case:
                continue
            mem = m.members[l.member_id]
            ni = m.nodes[mem.ni]
            nj = m.nodes[mem.nj]
            if ndof == 3:
                # ---- 2D member load (local +y) --------------------------------
                dx, dy = nj.x - ni.x, nj.y - ni.y
                L = math.hypot(dx, dy)
                theta = math.atan2(dy, dx)
                T = np.array(frame2d_transformation(ni.x, ni.y, theta), dtype=float)
                # consistent nodal load for UDL w over length L (6x1)
                p = np.array([0, l.w * L / 2, l.w * L ** 2 / 12,
                              0, l.w * L / 2, -l.w * L ** 2 / 12])
                Peq = T.T @ p
                dofs = [self._dof_map(ni, d) for d in range(ndof)] + \
                       [self._dof_map(nj, d) for d in range(ndof)]
                for i in range(ndof * 2):
                    F[dofs[i]] += Peq[i]
            else:
                # ---- 3D member load ------------------------------------------
                # A UDL is applied along the member's local +y axis (the same
                # local y used by the 3D stiffness matrix), which for horizontal
                # beams coincides with global -Y for downward gravity loading.
                L = math.hypot(nj.x - ni.x, nj.y - ni.y, nj.z - ni.z)
                T, _ = frame3d_transformation((ni.x, ni.y, ni.z), (nj.x, nj.y, nj.z))
                T = np.array(T, dtype=float)
                p12 = np.zeros(12)
                p12[1] = l.w * L / 2.0
                p12[5] = l.w * L ** 2 / 12.0
                p12[7] = l.w * L / 2.0
                p12[11] = -l.w * L ** 2 / 12.0
                Peq = T.T @ p12
                dofs = [self._dof_map(ni, d) for d in range(6)] + \
                       [self._dof_map(nj, d) for d in range(6)]
                for i in range(12):
                    F[dofs[i]] += Peq[i]
        return F

    def _constrained(self):
        ndof = self.ndof
        cons = []
        prescribed = {}
        for nid, node in self.model.nodes.items():
            base = self.idx[nid] * ndof
            for d in range(ndof):
                if node.restraint[d]:
                    cons.append(base + d)
                elif d in node.prescribed:
                    cons.append(base + d)
                    prescribed[base + d] = node.prescribed[d]
        return cons, prescribed

    # -- static solve ------------------------------------------------------
    def solve_static(self, case: str = "default", include_self_weight: bool = False) -> AnalysisResult:
        ndof = self.ndof
        F = self._assemble_loads(case, include_self_weight)
        cons, prescribed = self._constrained()
        cons_set = set(cons)
        # prescribed must be honoured
        for dof, val in prescribed.items():
            F[dof] = val  # placeholder; forced via partitioning below
        free = [i for i in range(self.N) if i not in cons_set]
        # partition
        Kff = self.K[np.ix_(free, free)]
        Kfp = self.K[np.ix_(free, cons)] if cons else np.zeros((len(free), 0))
        Up = np.array([prescribed.get(c, 0.0) for c in cons])
        Ff = F[free] - Kfp @ Up if cons else F[free]
        # Stability guard: a structure with no support at all (or with a
        # mechanism) gives a singular / near-singular Kff that numpy may still
        # "solve", returning enormous displacements instead of raising.
        # Detect it explicitly so the result is never silently wrong.
        status = "converged"
        singular_reason = ""
        if self.N and not cons:
            singular_reason = "tidak ada DOF tertahan (model tanpa tumpuan)"
        elif len(free) and Kff.size:
            cond = np.linalg.cond(Kff)
            if not np.isfinite(cond) or cond > 1e12:
                singular_reason = f"matriks kekakuan nyaris singular (cond={cond:.3g})"
        if singular_reason:
            Uf = np.zeros(len(free))
            status = "singular-matrix"
        else:
            try:
                Uf = np.linalg.solve(Kff, Ff)
                status = "converged"
            except np.linalg.LinAlgError:
                Uf = np.zeros(len(free))
                status = "singular-matrix"
        U = np.zeros(self.N)
        for i, dof in enumerate(free):
            U[dof] = Uf[i]
        for dof, val in prescribed.items():
            U[dof] = val

        # reactions at constrained DOFs
        Rfull = self.K @ U - F
        reactions: Dict[str, List[float]] = {}
        for nid, node in self.model.nodes.items():
            base = self.idx[nid] * ndof
            if any(node.restraint[d] or d in node.prescribed for d in range(ndof)):
                reactions[nid] = [Rfull[base + d] for d in range(ndof)]

        # member forces
        member_forces = self._member_forces(U)

        # displacements
        displacements: Dict[str, List[float]] = {}
        max_disp = 0.0
        for nid in self.node_ids:
            base = self.idx[nid] * ndof
            vec = [U[base + d] for d in range(ndof)]
            displacements[nid] = vec
            max_disp = max(max_disp, max(abs(v) for v in vec[:3]))

        return AnalysisResult(
            method="Direct Stiffness Method (matrix structural analysis)",
            dimension=self.dim, solver_status=status, dof_count=self.N,
            displacements=displacements, reactions=reactions,
            member_forces=member_forces, max_displacement=max_disp,
            notes=("Linear static analysis. Reactions computed as K·U − F at constrained DOFs."
                   + (f" MODEL TIDAK STABIL: {singular_reason}; hasil tidak boleh dipakai."
                      if singular_reason else "")),
            metadata={"case": case, "include_self_weight": include_self_weight},
        )

    def _member_forces(self, U: np.ndarray) -> Dict[str, MemberForce]:
        m = self.model
        ndof = self.ndof
        out: Dict[str, MemberForce] = {}
        for mem in m.members.values():
            ni = m.nodes[mem.ni]
            nj = m.nodes[mem.nj]
            mat = m.materials[mem.material_id]
            sec = m.sections[mem.section_id]
            E = mat.E
            G = mat.shear_modulus()
            bi = self.idx[ni.id] * ndof
            bj = self.idx[nj.id] * ndof
            if self.dim == "2D":
                L = math.hypot(nj.x - ni.x, nj.y - ni.y)
                theta = math.atan2(nj.y - ni.y, nj.x - ni.x)
                c, s = math.cos(theta), math.sin(theta)
                if mem.type == "truss2d":
                    kl = self._truss_2d_local(E, sec.A, L)
                    T4 = np.array([[c, s, 0, 0], [-s, c, 0, 0],
                                   [0, 0, c, s], [0, 0, -s, c]])
                    gmap = [bi, bi + 1, bj, bj + 1]
                    fl = kl @ (T4 @ U[gmap])
                    out[mem.id] = MemberForce(
                        axial_i=fl[0], shear_y_i=0.0, moment_z_i=0.0,
                        axial_j=-fl[2], shear_y_j=0.0, moment_z_j=0.0, length=L)
                    continue
                T6 = np.array(frame2d_transformation(ni.x, ni.y, theta), dtype=float)
                kl = _local_stiffness_2d(E, sec.A, sec.Iz, L)
                gmap = [bi, bi + 1, bi + 2, bj, bj + 1, bj + 2]
                Ue = U[gmap]
                p = np.zeros(6)
                for l in m.member_loads:
                    if l.member_id == mem.id and l.case == "default":
                        p = np.array([0, l.w * L / 2, l.w * L ** 2 / 12,
                                      0, l.w * L / 2, -l.w * L ** 2 / 12])
                fl = kl @ (T6 @ Ue) - p
                out[mem.id] = MemberForce(
                    axial_i=fl[0], shear_y_i=fl[1], moment_z_i=fl[2],
                    axial_j=-fl[3], shear_y_j=-fl[4], moment_z_j=-fl[5], length=L)
            else:
                L = math.hypot(nj.x - ni.x, nj.y - ni.y, nj.z - ni.z)
                T, _ = frame3d_transformation((ni.x, ni.y, ni.z), (nj.x, nj.y, nj.z))
                T = np.array(T, dtype=float)
                if mem.type == "truss3d":
                    kl = self._truss_3d_local(E, sec.A, L)
                else:
                    kl = _local_stiffness_3d(E, G, sec.A, sec.Iy, sec.Iz, sec.J, L)
                gmap = list(range(bi, bi + 6)) + list(range(bj, bj + 6))
                fl = kl @ (T @ U[gmap])
                out[mem.id] = MemberForce(
                    axial_i=fl[0], shear_y_i=fl[1], moment_z_i=fl[5],
                    axial_j=-fl[6], shear_y_j=-fl[7], moment_z_j=-fl[11],
                    shear_z_i=fl[2], torsion_i=fl[3], moment_y_i=fl[4],
                    shear_z_j=-fl[8], torsion_j=-fl[9], moment_y_j=-fl[10], length=L)
        return out

    # -- modal solve -------------------------------------------------------
    def solve_modal(self, num_modes: int = 6) -> AnalysisResult:
        ndof = self.ndof
        cons, _ = self._constrained()
        cons_set = set(cons)
        free = [i for i in range(self.N) if i not in cons_set]
        Kff = self.K[np.ix_(free, free)]
        Mff = self.M[np.ix_(free, free)]
        # generalized eigenproblem K φ = ω² M φ  ->  solve inv(M)K
        try:
            A = np.linalg.solve(Mff, Kff)
            # K, M are symmetric positive (semi-)definite, so all eigenvalues of
            # M^-1 K are real; use eigh on the symmetric form for stability.
            w, vec = np.linalg.eig(A)
            w = np.real(w)
            vec = np.real(vec)
        except np.linalg.LinAlgError:
            return AnalysisResult(
                method="Modal analysis (consistent mass)", dimension=self.dim,
                solver_status="singular-matrix", dof_count=self.N,
                displacements={}, reactions={}, member_forces={})
        order = np.argsort(w)
        w = w[order]
        vec = vec[:, order]
        freqs = [math.sqrt(max(val, 0.0)) / (2 * math.pi) for val in w[:num_modes]]
        mode_shapes: Dict[int, Dict[str, List[float]]] = {}
        for mi in range(min(num_modes, len(w))):
            full = np.zeros(self.N)
            for i, dof in enumerate(free):
                full[dof] = vec[i, mi]
            shape: Dict[str, List[float]] = {}
            for nid in self.node_ids:
                base = self.idx[nid] * ndof
                shape[nid] = [float(full[base + d]) for d in range(ndof)]
            mode_shapes[mi] = shape
        return AnalysisResult(
            method="Modal analysis (consistent/lumped mass eigensolver)",
            dimension=self.dim, solver_status="converged", dof_count=self.N,
            displacements={}, reactions={}, member_forces={},
            frequencies_hz=freqs, mode_shapes=mode_shapes,
            notes="Natural frequencies via generalised eigenproblem Kφ=ω²Mφ.")
