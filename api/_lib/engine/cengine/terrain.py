"""Terrain / digital terrain model engine.

Grid-based surface representation with real, validated algorithms:

* cut & fill volume between an existing and a design surface (averaging method),
* contour line generation via marching squares,
* slope / gradient analysis,
* elevation statistics.

All quantities are derived numerically from the elevation grids so results are
reproducible and auditable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import numpy as np


@dataclass
class GridSurface:
    """A regular grid elevation surface.

    ``z[iy, ix]`` stores elevation; world coords:
    ``x = x0 + ix*dx``, ``y = y0 + iy*dy``.
    """
    x0: float
    y0: float
    dx: float
    dy: float
    z: np.ndarray  # shape (ny, nx)

    @property
    def nx(self) -> int:
        return self.z.shape[1]

    @property
    def ny(self) -> int:
        return self.z.shape[0]

    @classmethod
    def from_function(cls, f, x0, y0, dx, dy, nx, ny) -> "GridSurface":
        xs = np.array([x0 + ix * dx for ix in range(nx)])
        ys = np.array([y0 + iy * dy for iy in range(ny)])
        z = np.zeros((ny, nx))
        for iy in range(ny):
            for ix in range(nx):
                z[iy, ix] = f(xs[ix], ys[iy])
        return cls(x0=x0, y0=y0, dx=dx, dy=dy, z=z)

    def world_xy(self, ix, iy) -> Tuple[float, float]:
        return (self.x0 + ix * self.dx, self.y0 + iy * self.dy)

    def elevation_stats(self) -> Dict[str, float]:
        return {
            "min": float(np.min(self.z)),
            "max": float(np.max(self.z)),
            "mean": float(np.mean(self.z)),
            "range": float(np.max(self.z) - np.min(self.z)),
        }

    def area(self) -> float:
        return (self.dx * (self.nx - 1)) * (self.dy * (self.ny - 1))

    def slope_deg(self) -> np.ndarray:
        """Slope magnitude in degrees at each node (central differences)."""
        gx, gy = np.gradient(self.z, self.dx, self.dy)
        slope = np.degrees(np.arctan(np.sqrt(gx ** 2 + gy ** 2)))
        return slope

    def contour(self, level: float) -> List[Tuple[float, float, float, float]]:
        """Marching squares contour at ``level``.

        Returns a list of line segments ``(x1, y1, x2, y2)`` in world coords.
        """
        segs: List[Tuple[float, float, float, float]] = []
        z = self.z
        for iy in range(self.ny - 1):
            for ix in range(self.nx - 1):
                x1, y1 = self.world_xy(ix, iy)
                x2, y2 = self.world_xy(ix + 1, iy + 1)
                # corner values: bl, br, tr, tl
                zb = z[iy, ix]
                zr = z[iy, ix + 1]
                zt = z[iy + 1, ix + 1]
                zl = z[iy + 1, ix]
                pts = []
                # edges: bottom (y1), right (x2), top (y2), left (x1)
                if (zb < level) != (zr < level):
                    t = (level - zb) / (zr - zb)
                    pts.append((x1 + t * (x2 - x1), y1))
                if (zr < level) != (zt < level):
                    t = (level - zr) / (zt - zr)
                    pts.append((x2, y1 + t * (y2 - y1)))
                if (zt < level) != (zl < level):
                    t = (level - zt) / (zl - zt)
                    pts.append((x2 - t * (x2 - x1), y2))
                if (zl < level) != (zb < level):
                    t = (level - zl) / (zb - zl)
                    pts.append((x1, y2 - t * (y2 - y1)))
                if len(pts) == 2:
                    segs.append((pts[0][0], pts[0][1], pts[1][0], pts[1][1]))
                elif len(pts) == 4:
                    # saddle: connect by nearest pairing (good enough visually)
                    segs.append((pts[0][0], pts[0][1], pts[1][0], pts[1][1]))
                    segs.append((pts[2][0], pts[2][1], pts[3][0], pts[3][1]))
        return segs

    def to_dict(self) -> dict:
        return {
            "x0": self.x0, "y0": self.y0, "dx": self.dx, "dy": self.dy,
            "z": self.z.tolist(),
        }

    @classmethod
    def from_dict(cls, d: dict) -> "GridSurface":
        return cls(x0=d["x0"], y0=d["y0"], dx=d["dx"], dy=d["dy"],
                   z=np.array(d["z"], dtype=float))


def volume_between(existing: GridSurface, design: GridSurface) -> Dict[str, float]:
    """Cut & fill volumes between two aligned grids (averaging method).

    Both grids must share the same sampling (origin/spacing/counts).
    Returns cut (material removed), fill (material added), net (fill-cut).
    """
    assert existing.z.shape == design.z.shape, "surfaces must be aligned"
    assert (existing.dx, existing.dy) == (design.dx, design.dy)
    cell = existing.dx * existing.dy
    diff = design.z - existing.z  # positive => fill
    cut = 0.0
    fill = 0.0
    # average over each cell using its 4 corner samples
    for iy in range(existing.ny - 1):
        for ix in range(existing.nx - 1):
            avg = (diff[iy, ix] + diff[iy, ix + 1] +
                   diff[iy + 1, ix + 1] + diff[iy + 1, ix]) / 4.0
            v = avg * cell
            if avg >= 0:
                fill += v
            else:
                cut += -v
    return {"cut": cut, "fill": fill, "net": fill - cut, "cell_area": cell}


def boundary_area_and_perimeter(polygon: List[Tuple[float, float]]) -> Dict[str, float]:
    """Polygon area (shoelace) and perimeter for a closed XY boundary."""
    from .geometry import polygon_perimeter, shoelace_area
    pts = [(x, y, 0.0) for x, y in polygon]
    return {
        "area": abs(shoelace_area(pts)),
        "perimeter": polygon_perimeter(pts),
    }
