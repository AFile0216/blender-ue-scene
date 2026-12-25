"""Render selected SBSAR outputs via Adobe sbsrender into a new directory."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess


def run(exe, *args):
    p = subprocess.run([exe, *args], capture_output=True, timeout=600)
    if p.returncode:
        raise RuntimeError((p.stderr + p.stdout)[-1800:].decode("utf8", "replace"))
    return p.stdout.decode("utf8", "replace")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--exe", default=os.getenv("SBSRENDER") or shutil.which("sbsrender"))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--name", default="Material")
    p.add_argument("--size", type=int, choices=[256, 512, 1024, 2048, 4096, 8192], default=1024)
    p.add_argument("--graph")
    p.add_argument("--preset")
    p.add_argument("--set", action="append", default=[], metavar="PARAM@VALUE")
    p.add_argument("--image", action="append", default=[], metavar="INPUT@FILE")
    p.add_argument("--outputs", nargs="+", required=True)
    a = p.parse_args()
    if not a.exe or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", a.name):
        p.error("Specify --exe or SBSRENDER, and a safe ASCII --name")
    archive = a.archive.resolve(strict=True)
    if archive.suffix.lower() != ".sbsar":
        p.error("Expected a published .sbsar")
    info = run(a.exe, "info", str(archive))
    graphs = dict(re.findall(r"(?ms)^GRAPH-URL\s+(\S+)(.*?)(?=^GRAPH-URL|\Z)", info))
    if a.graph is None and len(graphs) == 1:
        a.graph = next(iter(graphs))
    if a.graph not in graphs:
        p.error("Choose --graph from " + str(list(graphs)))
    block = graphs[a.graph]
    outputs = re.findall(r"(?m)^\s*OUTPUT\s+(\S+)", block)
    inputs = re.findall(r"(?m)^\s*INPUT\s+(\S+)", block)
    if len(set(a.outputs)) != len(a.outputs) or any(
            x not in outputs or not re.fullmatch(r"[A-Za-z0-9_-]+", x) for x in a.outputs):
        p.error("Select unique supported outputs from " + str(outputs))
    dest = a.out.resolve()
    args = ["render", "--input", str(archive), "--input-graph", a.graph,
            "--output-path", str(dest), "--output-name", a.name + "_{outputNodeName}",
            "--output-format", "png"]
    if a.preset:
        if a.preset not in [l.strip()[7:] for l in block.splitlines() if l.strip().startswith("PRESET ")]:
            p.error("Unknown preset. Check sbsrender info.")
        args += ["--use-preset", a.preset]
    level = int(math.log2(a.size))
    if "$outputsize" in inputs:
        args += ["--set-value", f"$outputsize@{level},{level}"]
    for flag, params in [("--set-value", a.set), ("--set-entry", a.image)]:
        for arg in params:
            key, _, val = arg.partition("@")
            if key not in inputs or not val or key == "$outputsize":
                p.error("Unknown or invalid parameter " + key)
            if flag == "--set-entry":
                val = str(Path(val).resolve(strict=True))
            args += [flag, key + "@" + val]
    for key in a.outputs:
        args += ["--input-graph-output", key]
    dest.mkdir(parents=True, exist_ok=False)
    run(a.exe, *args)
    files = {}
    for key in a.outputs:
        item = dest / f"{a.name}_{key}.png"
        with item.open("rb") as f:
            header = f.read(24)
        if header[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">II", header[16:24]) != (a.size, a.size):
            raise ValueError(f"Check graph size or output format: {item}")
        files[key] = item.name
    with archive.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    manifest = dict(source=archive.name, sourceSHA256=digest,
                    graph=a.graph, preset=a.preset, size=a.size, parameters=a.set,
                    imageInputs={s.split("@",1)[0]:Path(s.split("@",1)[1]).name for s in a.image}, files=files)
    (dest / "SD_Maps.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf8")
    print(dest / "SD_Maps.json")


if __name__ == "__main__":
    main()
