"""Convert numpy-backed results into JSON-serialisable structures."""
from __future__ import annotations

import math
from typing import Any, Dict, List

import numpy as np

from cengine.structural.solver import AnalysisResult, MemberForce


def _clean(v: Any) -> Any:
    if isinstance(v, (np.floating, np.integer)):
        f = float(v)
    elif isinstance(v, np.ndarray):
        f = [_clean(x) for x in v.tolist()]
    elif isinstance(v, float):
        f = v
    else:
        return v
    if isinstance(f, float) and (math.isnan(f) or math.isinf(f)):
        return 0.0
    return f


def member_force_to_dict(mf: MemberForce) -> Dict[str, float]:
    return {
        "axial_i": _clean(mf.axial_i), "shear_y_i": _clean(mf.shear_y_i),
        "moment_z_i": _clean(mf.moment_z_i), "axial_j": _clean(mf.axial_j),
        "shear_y_j": _clean(mf.shear_y_j), "moment_z_j": _clean(mf.moment_z_j),
        "shear_z_i": _clean(mf.shear_z_i), "torsion_i": _clean(mf.torsion_i),
        "moment_y_i": _clean(mf.moment_y_i), "shear_z_j": _clean(mf.shear_z_j),
        "torsion_j": _clean(mf.torsion_j), "moment_y_j": _clean(mf.moment_y_j),
        "length": _clean(mf.length),
    }


def result_to_dict(r: AnalysisResult) -> Dict[str, Any]:
    return {
        "method": r.method,
        "dimension": r.dimension,
        "solver_status": r.solver_status,
        "dof_count": r.dof_count,
        "displacements": {k: [_clean(x) for x in v] for k, v in r.displacements.items()},
        "reactions": {k: [_clean(x) for x in v] for k, v in r.reactions.items()},
        "member_forces": {k: member_force_to_dict(v) for k, v in r.member_forces.items()},
        "max_displacement": _clean(r.max_displacement),
        "notes": r.notes,
        "frequencies_hz": [_clean(f) for f in r.frequencies_hz],
        "mode_shapes": {
            str(m): {k: [_clean(x) for x in v] for k, v in shape.items()}
            for m, shape in r.mode_shapes.items()
        },
        "metadata": r.metadata,
    }
