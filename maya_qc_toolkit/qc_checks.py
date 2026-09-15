# -*- coding: utf-8 -*-
"""Core geometry QC checks for Maya, independent from any UI toolkit.

All checks operate on a list of mesh shape node names (long names) and
return a CheckResult. Nothing here touches Qt so it can be unit-tested or
run headless (mayapy, batch export scripts, CI, ...).
"""

from collections import Counter

import maya.cmds as cmds
import maya.api.OpenMaya as om2


class CheckResult(object):
    """Outcome of a single QC rule.

    status is one of 'pass', 'warning', 'fail'.
    items are the flagged object/component descriptions (for display and
    for driving "select in scene" / fix actions).
    """

    def __init__(self, name, status, items=None, message="", targets=None):
        self.name = name
        self.status = status
        self.items = items or []
        self.message = message
        # Raw object names behind `items`, used by "select" / "fix" actions.
        self.targets = targets if targets is not None else list(self.items)

    @property
    def ok(self):
        return self.status == "pass"

    def flat_targets(self):
        """targets entries may be a single name or a list of names (grouped
        checks, e.g. overlapping objects); flatten to a plain name list."""
        flat = []
        for target in self.targets:
            if isinstance(target, (list, tuple)):
                flat.extend(target)
            else:
                flat.append(target)
        return flat


def get_target_meshes(scope="auto"):
    """Resolve the mesh shapes to check.

    scope: 'selection' forces the current selection, 'scene' forces the
    whole scene, 'auto' uses the selection if non-empty, else the scene.
    """
    selection = cmds.ls(selection=True, long=True) or []
    use_selection = scope == "selection" or (scope == "auto" and selection)

    if use_selection:
        shapes = cmds.listRelatives(
            selection, shapes=True, fullPath=True, type="mesh", noIntermediate=True
        ) or []
        shapes += cmds.ls(selection, long=True, type="mesh") or []
    else:
        shapes = cmds.ls(type="mesh", long=True, noIntermediate=True) or []

    return sorted(set(shapes))


def _dag_path(mesh):
    sel = om2.MSelectionList()
    sel.add(mesh)
    return sel.getDagPath(0)


def _transform_of(mesh):
    parents = cmds.listRelatives(mesh, parent=True, fullPath=True)
    return parents[0] if parents else mesh


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def check_locked_normals(meshes):
    flagged, targets = [], []
    for mesh in meshes:
        num_verts = cmds.polyEvaluate(mesh, vertex=True) or 0
        if not num_verts:
            continue
        vtx_range = "{}.vtx[0:{}]".format(mesh, num_verts - 1)
        locked = cmds.polyNormalPerVertex(vtx_range, query=True, freezeNormal=True) or []
        locked_count = sum(1 for is_locked in locked if is_locked)
        if locked_count:
            flagged.append("{} ({}/{} normales verrouillées)".format(mesh, locked_count, num_verts))
            targets.append(mesh)
    status = "fail" if flagged else "pass"
    return CheckResult(
        "Normales verrouillées", status, flagged, targets=targets,
        message="Toutes les normales doivent être déverrouillées avant publish.",
    )


def check_hard_edges(meshes):
    flagged, targets = [], []
    for mesh in meshes:
        edge_it = om2.MItMeshEdge(_dag_path(mesh))
        total = hard = 0
        while not edge_it.isDone():
            total += 1
            if not edge_it.isSmooth:
                hard += 1
            edge_it.next()
        if hard:
            flagged.append("{} ({}/{} arêtes dures)".format(mesh, hard, total))
            targets.append(mesh)
    status = "warning" if flagged else "pass"
    return CheckResult(
        "Soften / Harden edges", status, flagged, targets=targets,
        message="Arêtes dures détectées : à valider, ou soften si non voulu.",
    )


def check_non_manifold(meshes):
    flagged, targets = [], []
    for mesh in meshes:
        nm_verts = cmds.polyInfo(mesh, nonManifoldVertices=True) or []
        nm_edges = cmds.polyInfo(mesh, nonManifoldEdges=True) or []
        if nm_verts or nm_edges:
            flagged.append("{} ({} vtx, {} edges non-manifold)".format(mesh, len(nm_verts), len(nm_edges)))
            targets.append(mesh)
    status = "fail" if flagged else "pass"
    return CheckResult(
        "Non-manifold geometry", status, flagged, targets=targets,
        message="Géométrie non-manifold interdite au publish.",
    )


def check_lamina_faces(meshes):
    flagged, targets = [], []
    for mesh in meshes:
        lamina = cmds.polyInfo(mesh, laminaFaces=True) or []
        if lamina:
            flagged.append("{} ({} lamina faces)".format(mesh, len(lamina)))
            targets.append(mesh)
    status = "fail" if flagged else "pass"
    return CheckResult(
        "Lamina faces", status, flagged, targets=targets,
        message="Faces lamina interdites au publish.",
    )


def check_uv_present(meshes):
    flagged, targets = [], []
    for mesh in meshes:
        uv_count = cmds.polyEvaluate(mesh, uvcoord=True) or 0
        if not uv_count:
            flagged.append(mesh)
            targets.append(mesh)
    status = "fail" if flagged else "pass"
    return CheckResult(
        "UVs présentes", status, flagged, targets=targets,
        message="Aucune UV trouvée sur cet objet.",
    )


def check_uv_sets(meshes):
    flagged, targets = [], []
    for mesh in meshes:
        uv_sets = cmds.polyUVSet(mesh, query=True, allUVSets=True) or []
        if len(uv_sets) != 1 or uv_sets[0] != "map1":
            label = ", ".join(uv_sets) if uv_sets else "aucun"
            flagged.append("{} (sets: {})".format(mesh, label))
            targets.append(mesh)
    status = "fail" if flagged else "pass"
    return CheckResult(
        'UV set unique "map1"', status, flagged, targets=targets,
        message="Un seul UV set nommé map1 est autorisé au publish.",
    )


def check_overlapping_objects(meshes):
    signatures = {}
    for mesh in meshes:
        bbox = cmds.exactWorldBoundingBox(mesh)
        vtx_count = cmds.polyEvaluate(mesh, vertex=True) or 0
        sig = tuple(round(v, 3) for v in bbox) + (vtx_count,)
        signatures.setdefault(sig, []).append(_transform_of(mesh))

    flagged, targets = [], []
    for transforms in signatures.values():
        if len(transforms) > 1:
            flagged.append("{} (même bounding box + nb de vertices)".format(", ".join(transforms)))
            targets.append(list(transforms))
    status = "warning" if flagged else "pass"
    return CheckResult(
        "Objets superposés / dupliqués", status, flagged, targets=targets,
        message="Heuristique bbox + nb vertices : à confirmer visuellement.",
    )


def check_unique_shape_names(meshes):
    short_names = [m.split("|")[-1] for m in meshes]
    counts = Counter(short_names)
    flagged, targets = [], []
    for mesh, short in zip(meshes, short_names):
        if counts[short] > 1:
            flagged.append("{} (nom '{}' dupliqué {}x)".format(mesh, short, counts[short]))
            targets.append(mesh)
    status = "fail" if flagged else "pass"
    return CheckResult(
        "Noms de shapes uniques", status, sorted(flagged), targets=targets,
        message="Chaque shape doit avoir un nom unique dans la scène.",
    )


CHECKS = [
    ("locked_normals", "Normales verrouillées", check_locked_normals),
    ("hard_edges", "Soften / Harden edges", check_hard_edges),
    ("non_manifold", "Non-manifold geometry", check_non_manifold),
    ("lamina_faces", "Lamina faces", check_lamina_faces),
    ("uv_present", "UVs présentes", check_uv_present),
    ("uv_sets", 'UV set unique "map1"', check_uv_sets),
    ("overlapping", "Objets superposés / dupliqués", check_overlapping_objects),
    ("unique_names", "Noms de shapes uniques", check_unique_shape_names),
]


def run_checks(meshes, enabled_keys=None):
    """Run every check in CHECKS whose key is in enabled_keys (or all)."""
    results = []
    for key, _label, func in CHECKS:
        if enabled_keys is not None and key not in enabled_keys:
            continue
        results.append(func(meshes))
    return results


# ---------------------------------------------------------------------------
# Fixes (only for checks with a safe, non-destructive automatic fix)
# ---------------------------------------------------------------------------

def fix_unlock_normals(meshes):
    for mesh in meshes:
        cmds.polyNormalPerVertex(mesh, unFreezeNormal=True)
    return list(meshes)


def fix_soften_edges(meshes):
    for mesh in meshes:
        cmds.polySoftEdge(mesh, angle=180, constructionHistory=False)
    return list(meshes)


def fix_rename_uvset_to_map1(meshes):
    fixed, skipped = [], []
    for mesh in meshes:
        uv_sets = cmds.polyUVSet(mesh, query=True, allUVSets=True) or []
        if len(uv_sets) == 1:
            if uv_sets[0] != "map1":
                cmds.polyUVSet(mesh, rename=True, uvSet=uv_sets[0], newUVSet="map1")
            fixed.append(mesh)
        else:
            skipped.append(mesh)
    return fixed, skipped


def fix_unique_shape_names(meshes):
    renamed = []
    for mesh in meshes:
        transform = _transform_of(mesh)
        base_name = transform.split("|")[-1] + "Shape"
        renamed.append(cmds.rename(mesh, base_name))
    return renamed
