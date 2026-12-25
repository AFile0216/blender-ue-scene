"""Create an editable Blender material from an explicit map manifest in a background copy."""
import argparse
import json
from pathlib import Path
import sys

import bpy


def load_maps(path):
    info = json.loads(path.read_text(encoding="utf-8-sig"))
    roles = {"BC", "R", "Metallic", "N", "AO", "Curvature", "H"}
    if not isinstance(info.get("files"), dict) or "BC" not in info["files"]:
        raise ValueError("Supply an SP_Maps.json or an explicit files map with BC")
    if set(info["files"]) - roles:
        raise ValueError("Check channels, unpack packed maps before using this helper")
    if "N" in info["files"] and info.get("normalOut") != "OpenGL":
        raise ValueError("Supply a verified OpenGL tangent normal for Blender")
    paths = {k: (path.parent / v).resolve(strict=True) for k, v in info["files"].items()}
    if len(paths) != len(set(paths.values())):
        raise ValueError("One distinct image per role required")
    return paths


def make_material(name, paths):
    if name in bpy.data.materials:
        raise ValueError("Use a new material name to protect existing materials")
    m = bpy.data.materials.new(name)
    if not m.node_tree:
        m.use_nodes = True
    m.use_fake_user = True
    nt = m.node_tree
    shader = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    shader.location = (150, 300)
    out.location = (550, 300)
    uv = nt.nodes.new("ShaderNodeTexCoord")
    uv.location = (-940, 260)
    targets = {"BC": "Base Color", "R": "Roughness", "Metallic": "Metallic"}
    for key, file in paths.items():
        image = bpy.data.images.load(str(file), check_existing=False)
        image.colorspace_settings.name = "sRGB" if key == "BC" else "Non-Color"
        if min(image.size) == 0:
            raise ValueError("Cannot decode " + file.name)
        image.pack()
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.name = key
        tex.label = key if key in targets or key == "N" else key + " | auxiliary - unconnected"
        tex.image = image
        tex.width = 280
        index = ["BC", "R", "Metallic", "N", "AO", "H", "Curvature"].index(key)
        tex.location = (-625, 660 - index * 350)
        nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
        if key in targets:
            nt.links.new(tex.outputs["Color"], shader.inputs[targets[key]])
        elif key == "N":
            normal = nt.nodes.new("ShaderNodeNormalMap")
            normal.location = (-175, -390)
            normal.space = "TANGENT"
            nt.links.new(tex.outputs["Color"], normal.inputs["Color"])
            nt.links.new(normal.outputs["Normal"], shader.inputs["Normal"])
    return m


def main():
    if not bpy.app.background:
        raise RuntimeError("Run this helper in a fresh Blender background process")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--object")
    parser.add_argument("--slot", type=int)
    a = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    dest = a.out.resolve()
    if dest.suffix.lower() != ".blend" or dest.exists() or dest == Path(bpy.data.filepath).resolve():
        raise ValueError("Use a new .blend output path")
    if bool(a.object) != (a.slot is not None):
        parser.error("Use --object and --slot together")
    if a.object:
        obj = bpy.context.scene.objects[a.object]
        if obj.library or obj.type != "MESH" or not obj.data.uv_layers.active:
            raise ValueError("Expected a local mesh with UVs")
        if not 0 <= a.slot < len(obj.material_slots):
            raise ValueError("Choose an existing zero-based slot")
    m = make_material(a.name, load_maps(a.manifest.resolve()))
    if a.object:
        slot = obj.material_slots[a.slot]
        slot.link = "OBJECT"
        slot.material = m
    dest.parent.mkdir(parents=True, exist_ok=True)
    if bpy.ops.wm.save_as_mainfile(filepath=str(dest), relative_remap=True) != {"FINISHED"}:
        raise RuntimeError("Failed to save material")
    print("Packed", m.name, "in", dest)


if __name__ == "__main__":
    main()
