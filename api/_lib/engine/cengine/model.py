"""Data model for structural analysis: nodes, members, materials, sections, loads.

The model is serializable to/from plain dicts so it can be persisted in
PostgreSQL / object storage and exchanged with the web client and workers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Node:
    id: str
    x: float
    y: float = 0.0
    z: float = 0.0
    # restraint booleans: 2D -> [ux, uy, rz]; 3D -> [ux,uy,uz,rx,ry,rz]
    restraint: List[bool] = field(default_factory=lambda: [False] * 6)
    # imposed displacements: dof_index -> value (used for settlements, etc.)
    prescribed: Dict[int, float] = field(default_factory=dict)
    metadata: Dict = field(default_factory=dict)

    def is_fixed(self) -> bool:
        return all(self.restraint[:3])


@dataclass
class Material:
    id: str
    name: str
    E: float               # elastic modulus (Pa)
    nu: float = 0.3        # Poisson ratio
    G: Optional[float] = None  # shear modulus (computed if None)
    rho: float = 7850.0    # density (kg/m^3)
    fy: Optional[float] = None
    fu: Optional[float] = None
    kind: str = "steel"    # steel, concrete, timber, masonry, custom

    def shear_modulus(self) -> float:
        if self.G is not None:
            return self.G
        return self.E / (2.0 * (1.0 + self.nu))


@dataclass
class Section:
    id: str
    name: str
    A: float               # area (m^2)
    Iz: float              # strong-axis 2nd moment about local z (m^4)
    Iy: float              # weak-axis 2nd moment about local y (m^4)
    J: float = 0.0         # torsion constant (m^4)
    rz: float = 0.0
    ry: float = 0.0
    weight_per_m: float = 0.0
    source: str = "user-defined"
    verified: bool = False


@dataclass
class Member:
    id: str
    ni: str                # start node id
    nj: str                # end node id
    material_id: str
    section_id: str
    type: str = "frame2d"  # frame2d, frame3d, truss2d, truss3d
    metadata: Dict = field(default_factory=dict)


@dataclass
class NodalLoad:
    node_id: str
    fx: float = 0.0
    fy: float = 0.0
    fz: float = 0.0
    mx: float = 0.0
    my: float = 0.0
    mz: float = 0.0
    case: str = "default"


@dataclass
class MemberLoad:
    member_id: str
    type: str = "UDL"      # uniform distributed (transverse, local +y)
    w: float = 0.0         # load per length (N/m), local +y positive
    case: str = "default"


@dataclass
class StructuralModel:
    id: str
    name: str
    dimension: str = "2D"  # "2D" or "3D"
    nodes: Dict[str, Node] = field(default_factory=dict)
    members: Dict[str, Member] = field(default_factory=dict)
    materials: Dict[str, Material] = field(default_factory=dict)
    sections: Dict[str, Section] = field(default_factory=dict)
    nodal_loads: List[NodalLoad] = field(default_factory=list)
    member_loads: List[MemberLoad] = field(default_factory=list)
    units: Dict = field(default_factory=dict)
    notes: str = ""

    # ---- builder helpers -------------------------------------------------
    def add_node(self, n: Node) -> Node:
        self.nodes[n.id] = n
        return n

    def add_material(self, m: Material) -> Material:
        self.materials[m.id] = m
        return m

    def add_section(self, s: Section) -> Section:
        self.sections[s.id] = s
        return s

    def add_member(self, m: Member) -> Member:
        self.members[m.id] = m
        return m

    def add_nodal_load(self, l: NodalLoad) -> NodalLoad:
        self.nodal_loads.append(l)
        return l

    def add_member_load(self, l: MemberLoad) -> MemberLoad:
        self.member_loads.append(l)
        return l

    def node_ids(self) -> List[str]:
        return list(self.nodes.keys())


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------
def model_to_dict(model: StructuralModel) -> dict:
    return {
        "id": model.id,
        "name": model.name,
        "dimension": model.dimension,
        "units": model.units,
        "notes": model.notes,
        "nodes": [
            {
                "id": n.id, "x": n.x, "y": n.y, "z": n.z,
                "restraint": n.restraint, "prescribed": n.prescribed,
                "metadata": n.metadata,
            }
            for n in model.nodes.values()
        ],
        "members": [
            {
                "id": m.id, "ni": m.ni, "nj": m.nj,
                "material_id": m.material_id, "section_id": m.section_id,
                "type": m.type, "metadata": m.metadata,
            }
            for m in model.members.values()
        ],
        "materials": [
            {
                "id": m.id, "name": m.name, "E": m.E, "nu": m.nu,
                "G": m.G, "rho": m.rho, "fy": m.fy, "fu": m.fu, "kind": m.kind,
            }
            for m in model.materials.values()
        ],
        "sections": [
            {
                "id": s.id, "name": s.name, "A": s.A, "Iz": s.Iz, "Iy": s.Iy,
                "J": s.J, "rz": s.rz, "ry": s.ry,
                "weight_per_m": s.weight_per_m, "source": s.source,
                "verified": s.verified,
            }
            for s in model.sections.values()
        ],
        "nodal_loads": [
            {
                "node_id": l.node_id, "fx": l.fx, "fy": l.fy, "fz": l.fz,
                "mx": l.mx, "my": l.my, "mz": l.mz, "case": l.case,
            }
            for l in model.nodal_loads
        ],
        "member_loads": [
            {
                "member_id": l.member_id, "type": l.type, "w": l.w,
                "case": l.case,
            }
            for l in model.member_loads
        ],
    }


def model_from_dict(d: dict) -> StructuralModel:
    m = StructuralModel(
        id=d["id"], name=d["name"], dimension=d.get("dimension", "2D"),
        units=d.get("units", {}), notes=d.get("notes", ""),
    )
    for n in d.get("nodes", []):
        m.add_node(Node(
            id=n["id"], x=n["x"], y=n.get("y", 0.0), z=n.get("z", 0.0),
            restraint=n.get("restraint", [False] * 6),
            prescribed=n.get("prescribed", {}),
            metadata=n.get("metadata", {}),
        ))
    for mat in d.get("materials", []):
        m.add_material(Material(
            id=mat["id"], name=mat["name"], E=mat["E"], nu=mat.get("nu", 0.3),
            G=mat.get("G"), rho=mat.get("rho", 7850.0), fy=mat.get("fy"),
            fu=mat.get("fu"), kind=mat.get("kind", "steel"),
        ))
    for s in d.get("sections", []):
        m.add_section(Section(
            id=s["id"], name=s["name"], A=s["A"], Iz=s["Iz"], Iy=s["Iy"],
            J=s.get("J", 0.0), rz=s.get("rz", 0.0), ry=s.get("ry", 0.0),
            weight_per_m=s.get("weight_per_m", 0.0), source=s.get("source", ""),
            verified=s.get("verified", False),
        ))
    for mem in d.get("members", []):
        m.add_member(Member(
            id=mem["id"], ni=mem["ni"], nj=mem["nj"],
            material_id=mem["material_id"], section_id=mem["section_id"],
            type=mem.get("type", "frame2d"), metadata=mem.get("metadata", {}),
        ))
    for l in d.get("nodal_loads", []):
        m.add_nodal_load(NodalLoad(
            node_id=l["node_id"], fx=l.get("fx", 0.0), fy=l.get("fy", 0.0),
            fz=l.get("fz", 0.0), mx=l.get("mx", 0.0), my=l.get("my", 0.0),
            mz=l.get("mz", 0.0), case=l.get("case", "default"),
        ))
    for l in d.get("member_loads", []):
        m.add_member_load(MemberLoad(
            member_id=l["member_id"], type=l.get("type", "UDL"),
            w=l.get("w", 0.0), case=l.get("case", "default"),
        ))
    return m
