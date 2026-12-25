"""Build a NEW single-texture-set Painter project from a UV mesh and local maps.

Requires an idle, dedicated Painter session on the loopback scripting endpoint.
Never closes or resets a project. Files and options are data, not executable code.
"""
import argparse
import base64
import hashlib
import http.client
import inspect
import json
import math
from pathlib import Path
import re
import struct
import time


def painter_job(action, cfg):
    """This function runs inside Painter, not in the host Python."""
    from pathlib import Path
    import substance_painter as sp
    p, t, b, l = sp.project, sp.textureset, sp.baking, sp.layerstack
    if action == "idle":
        return not p.is_open() and not p.is_busy()
    if action == "create":
        if p.is_open() or p.is_busy():
            raise RuntimeError("Use a fresh, idle Painter session")
        settings = p.Settings(default_texture_resolution=cfg["size"],
                              normal_map_format=getattr(p.NormalMapFormat, cfg["normal_in"]))
        p.create(cfg["mesh"], settings=settings)
        return True
    if action == "ready" and (not p.is_open() or p.is_busy() or not p.is_in_edition_state()):
        return False
    if not p.is_open() or Path(p.last_imported_mesh_path()).resolve() != Path(cfg["mesh"]):
        raise RuntimeError("Active mesh changed")
    identity = str(p.get_uuid())
    if action == "ready":
        return identity
    if identity != cfg["project_id"]:
        raise RuntimeError("Active project changed")
    if action == "baked":
        return None if p.is_busy() else getattr(sp, "_scene_bake_status", None)
    if p.is_busy() or not p.is_in_edition_state():
        raise RuntimeError("Painter is not ready")
    sets = t.all_texture_sets()
    if len(sets) != 1 or sets[0].has_uv_tiles():
        raise RuntimeError("This helper expects one non-UDIM texture set")
    ts = sets[0]
    stack = ts.get_stack()
    targets = [t.MeshMapUsage.AO, t.MeshMapUsage.Curvature, t.MeshMapUsage.WorldSpaceNormal, t.MeshMapUsage.Position]
    if action == "bake":
        params = b.BakingParameters.from_texture_set(ts)
        params.set_textureset_enabled(True)
        params.set_enabled_bakers(targets)
        common = params.common()
        b.BakingParameters.set({common["OutputSize"]: (cfg["level"], cfg["level"]),
                                common["LowAsHigh"]: True})
        sp._scene_bake_status = None

        def done(event):
            sp._scene_bake_status = event.status.name
            sp.event.DISPATCHER.disconnect(sp.event.BakingProcessEnded, done)

        sp.event.DISPATCHER.connect_strong(sp.event.BakingProcessEnded, done)
        try:
            sp._scene_bake_handle = b.bake_async(ts)
        except Exception:
            sp.event.DISPATCHER.disconnect(sp.event.BakingProcessEnded, done)
            raise
        return True
    if action == "fill":
        baked = [x.name for x in targets if ts.get_mesh_map_resource(x) is not None]
        if len(baked) != len(targets):
            raise RuntimeError("Not all mesh maps were assigned: " + str(baked))
        ch = t.ChannelType
        if "AO" in cfg["maps"] and ch.AO not in stack.all_channels():
            stack.add_channel(ch.AO, t.ChannelFormat.L16)
        def resource(path, channel):
            res = sp.resource.import_project_resource(path, sp.resource.Usage.TEXTURE,
                                                       name=cfg["name"] + "_" + channel)
            return res.identifier()
        def fill(name, channels):
            layer = l.insert_fill(l.InsertPosition.from_textureset_stack(stack))
            layer.set_name(name)
            layer.active_channels = set(channels)
            return layer
        base = fill("Surface_" + cfg["name"], [getattr(ch, k) for k in cfg["maps"]])
        for k, path in cfg["maps"].items():
            base.set_source(getattr(ch, k), resource(path, k))
        if cfg["mask"]:
            mark = fill("ExternalMask_" + cfg["name"], [ch.BaseColor, ch.Roughness, ch.Metallic])
            mark.set_source(ch.BaseColor, sp.source.Color(*cfg["color"]))
            mark.set_source(ch.Roughness, sp.source.Color(*([cfg["roughness"]]*3)))
            mark.set_source(ch.Metallic, sp.source.Color(0., 0., 0.))
            mark.add_mask(l.MaskBackground.Black)
            fx = l.insert_fill(l.InsertPosition.inside_node(mark, l.NodeStack.Mask))
            fx.set_source(None, resource(cfg["mask"], "ExternalMask"))
        return dict(textureSet=ts.name(), baked=baked, api=sp.__version__)
    if action == "save":
        if p.file_path() or Path(cfg["spp"]).exists():
            raise RuntimeError("Project already saved, refusing to overwrite")
        p.save_as(cfg["spp"])
        return True
    if action == "export":
        if not p.file_path() or Path(p.file_path()).resolve() != Path(cfg["spp"]):
            raise RuntimeError("Unexpected project path")
        maps = []
        for suffix, kind, source, channels in cfg["exports"]:
            maps.append(dict(fileName=cfg["prefix"] + suffix, channels=[
                dict(destChannel=c, srcChannel=c, srcMapType=kind, srcMapName=source) for c in channels]))
        spec = dict(exportPath=cfg["dest"], exportShaderParams=False, defaultExportPreset="SceneSurface",
                    exportPresets=[dict(name="SceneSurface", maps=maps)],
                    exportList=[dict(rootPath=ts.name())],
                    exportParameters=[dict(filter={}, parameters=dict(fileFormat="png", bitDepth="8",
                        sizeLog2=cfg["level"], paddingAlgorithm="infinite", dithering=False))])
        result = sp.export.export_project_textures(spec)
        if result.status != sp.export.ExportStatus.Success:
            raise RuntimeError(str(result.status) + " " + result.message)
        return result.status.name
    raise ValueError("Unknown operation")


def call(action, cfg):
    # One isolated namespace per call. Only this installed job is sent.
    script = inspect.getsource(painter_job) + "\nanswer = painter_job(" + repr(action) + "," + repr(cfg) + ")"
    expr = "(lambda ns: (exec(" + repr(script) + ",ns),ns['answer'])[1])({})"
    body = json.dumps({"python": base64.b64encode(expr.encode()).decode("ascii")})
    conn = http.client.HTTPConnection("127.0.0.1", 60041, timeout=180)
    try:
        conn.request("POST", "/run.json", body, {"Content-Type": "application/json"})
        r = conn.getresponse()
        result = json.loads(r.read())
        if r.status != 200 or (isinstance(result, dict) and "error" in result):
            raise RuntimeError(result)
        return result
    finally:
        conn.close()


def wait(action, cfg, timeout=240):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        time.sleep(.5)
        value = call(action, cfg)
        if value:
            if action == "ready" and cfg.get("project_id", value) != value:
                raise RuntimeError("Active project changed")
            return value
    raise TimeoutError(action + " timed out, inspect the open project before retrying")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mesh", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--name", required=True)
    parser.add_argument("--size", type=int, choices=[512,1024,2048,4096], default=1024)
    parser.add_argument("--normal-in", choices=["OpenGL","DirectX"])
    parser.add_argument("--normal-out", choices=["OpenGL","DirectX"], default="OpenGL")
    keys = ("BaseColor", "Roughness", "Metallic", "Normal", "AO", "Height")
    for key in keys:
        parser.add_argument("--" + key.lower(), type=Path, required=(key == "BaseColor"))
    parser.add_argument("--mask", type=Path)
    parser.add_argument("--color", nargs=3, type=float, help="Mask paint sRGB in 0..1")
    parser.add_argument("--roughness-paint", type=float, default=.48)
    a = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", a.name):
        parser.error("Use a simple project identifier")
    if a.normal and not a.normal_in:
        parser.error("Specify --normal-in for the source normal map")
    if bool(a.mask) != bool(a.color) or any(not 0 <= x <= 1 for x in (a.color or []) + [a.roughness_paint]):
        parser.error("Supply --mask and --color together. Values must be in 0..1")
    maps = {k:getattr(a, k.lower()).resolve(strict=True).as_posix() for k in keys if getattr(a,k.lower())}
    dest = a.out.resolve()
    cfg = dict(name=a.name, size=a.size, level=int(math.log2(a.size)), mesh=a.mesh.resolve(strict=True).as_posix(),
               dest=dest.as_posix(), spp=(dest/(a.name+".spp")).as_posix(), maps=maps, color=a.color,
               roughness=a.roughness_paint, mask=a.mask.resolve(strict=True).as_posix() if a.mask else None,
               normal_in=a.normal_in or a.normal_out, prefix="T_"+a.name+"_")
    exports = [("BC","documentMap","basecolor","RGB"),("R","documentMap","roughness","L"),
               ("Metallic","documentMap","metallic","L"),("N","virtualMap","Normal_"+a.normal_out,"RGB"),
               ("AO","virtualMap","AO_Mixed","L"),("Curvature","meshMap","curvature","L")]
    if a.height:
        exports.append(("H","documentMap","height","L"))
    cfg["exports"] = exports
    sources = dict(maps, Mesh=cfg["mesh"])
    if cfg["mask"]:
        sources["ExternalMask"] = cfg["mask"]
    inputs = {}
    for key, path in sources.items():
        with open(path,"rb") as f:
            inputs[key] = dict(name=Path(path).name, sha256=hashlib.file_digest(f, "sha256").hexdigest())
    if not call("idle", cfg):
        parser.error("An existing Painter document or job is active. Nothing was changed.")
    dest.mkdir(parents=True, exist_ok=False)
    call("create", cfg)
    cfg["project_id"] = wait("ready",cfg)
    print("Project:",cfg["project_id"],flush=True)
    call("bake",cfg)
    status = wait("baked",cfg)
    if status != "Success":
        raise RuntimeError("Bake " + str(status))
    info = call("fill",cfg)
    print(info,flush=True)
    wait("ready",cfg)
    call("save",cfg)
    wait("ready",cfg)
    if not Path(cfg["spp"]).stat().st_size:
        raise RuntimeError("Empty project")
    info["export"] = call("export",cfg)
    files = {}
    for suffix, _, _, _ in exports:
        file = dest/(cfg["prefix"] + suffix + ".png")
        with file.open("rb") as f:
            head=f.read(24)
        if head[:8]!=b"\x89PNG\r\n\x1a\n" or struct.unpack(">II",head[16:24]) != (a.size,a.size):
            raise RuntimeError("Unexpected output: " + file.name)
        files[suffix] = file.name
    info.update(files=files, resolution=a.size, normalIn=cfg["normal_in"], normalOut=a.normal_out,
                sources=inputs, paintRGB=a.color, paintRoughness=a.roughness_paint if a.mask else None)
    (dest/"SP_Maps.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf8")
    print(dest/"SP_Maps.json")


if __name__ == "__main__":
    main()
