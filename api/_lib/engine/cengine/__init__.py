"""CIVILCONSTRUCT engineering core.

A real, validated numerical engine for civil & structural engineering:
geometry, section properties, terrain, and FEM/matrix structural analysis.
"""
__version__ = "0.1.0"

from . import geometry, sections, standards, terrain
from .structural import benchmark, solver
from .model import (
    Material, Member, NodalLoad, Node, Section, StructuralModel, model_from_dict, model_to_dict,
)

__all__ = [
    "geometry", "sections", "standards", "terrain", "solver", "benchmark",
    "Material", "Member", "NodalLoad", "Node", "Section", "StructuralModel",
    "model_from_dict", "model_to_dict",
]
