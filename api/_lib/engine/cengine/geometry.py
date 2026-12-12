"""Core vector and coordinate-transformation math for the engineering engine.

Pure-Python (no numpy) so geometry utilities are usable everywhere, including
lightweight contexts such as the terrain and CAD layers.
"""
from __future__ import annotations

import math
from typing import List, Sequence, Tuple

Vec3 = Tuple[float, float, float]
Mat3 = List[List[float]]


def vadd(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def vsub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vscale(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def vdot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def vcross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def vlen(a: Vec3) -> float:
    return math.sqrt(vdot(a, a))


def vnorm(a: Vec3) -> Vec3:
    L = vlen(a)
    return (a[0] / L, a[1] / L, a[2] / L) if L > 0 else (0.0, 0.0, 0.0)


def angle_between(a: Vec3, b: Vec3) -> float:
    denom = vlen(a) * vlen(b)
    if denom == 0:
        return 0.0
    c = max(-1.0, min(1.0, vdot(a, b) / denom))
    return math.acos(c)


def rotation_matrix_2d(theta: float) -> Mat3:
    c, s = math.cos(theta), math.sin(theta)
    return [[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]


def frame2d_transformation(cx: float, cy: float, theta: float) -> List[List[float]]:
    """6x6 transformation for a 2D frame element (DOF [ux,uy,rz] x2).

    ``cx, cy`` is the element start node and ``theta`` is the angle (radians)
    from the global +x axis to the local member axis.
    """
    c, s = math.cos(theta), math.sin(theta)
    return [
        [c, s, 0, 0, 0, 0],
        [-s, c, 0, 0, 0, 0],
        [0, 0, 1, 0, 0, 0],
        [0, 0, 0, c, s, 0],
        [0, 0, 0, -s, c, 0],
        [0, 0, 0, 0, 0, 1],
    ]


def frame3d_basis(p1: Vec3, p2: Vec3, up: Vec3 = (0.0, 1.0, 0.0)):
    """Return local x, y, z unit axes for a 3D member from p1 -> p2.

    The local x-axis points along the member. The local axes form a
    right-handed triad (ex x ey = ez).
    """
    ex = vnorm(vsub(p2, p1))
    if vlen(vcross(ex, up)) < 1e-9:
        up = (0.0, 1.0, 0.0)
    ez = vnorm(vcross(ex, up))
    ey = vcross(ez, ex)
    return ex, ey, ez


def frame3d_transformation(p1: Vec3, p2: Vec3, up: Vec3 = (0.0, 1.0, 0.0)):
    """12x12 transformation matrix for a 3D frame element.

    DOF order per node: [ux, uy, uz, rx, ry, rz]. Returns ``(T, R)`` where ``R``
    is the 3x3 global->local rotation matrix (rows are local axes in global
    coords). For small displacements the same rotation maps rotational DOFs.
    """
    ex, ey, ez = frame3d_basis(p1, p2, up)
    R = [list(ex), list(ey), list(ez)]
    T = [[0.0] * 12 for _ in range(12)]
    for b in range(4):
        for i in range(3):
            for j in range(3):
                T[b * 3 + i][b * 3 + j] = R[i][j]
    return T, R


def shoelace_area(polygon: Sequence[Vec3]) -> float:
    """Signed area of a polygon in the XY plane (positive if CCW)."""
    n = len(polygon)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x1, y1, _ = polygon[i]
        x2, y2, _ = polygon[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def polygon_perimeter(polygon: Sequence[Vec3]) -> float:
    n = len(polygon)
    if n < 2:
        return 0.0
    return sum(vlen(vsub(polygon[i], polygon[(i + 1) % n])) for i in range(n))
