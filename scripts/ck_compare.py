"""Build a local Color Key comparison from existing, aligned sRGB captures."""
import argparse
import base64
from io import BytesIO
import json
import sys
from math import dist
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms

try:
    import ck_opencv
except Exception:
    ck_opencv = None

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "ck-review.html"
s = np.arange(256, dtype=np.float32) / 255
LINEAR = np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4)


def read_frame(path, size=None, mask=False):
    blob = path.read_bytes()
    with Image.open(BytesIO(blob)) as im:
        if size and im.size != size:
            raise ValueError(f"{path.name} has size {im.size}, expected {size}. No resizing.")
        if getattr(im, "n_frames", 1) != 1 or im.getexif().get(274, 1) != 1:
            raise ValueError(f"{path.name}: export a single upright image first")
        if mask:
            if im.format != "PNG" or im.mode not in ("1", "L") or "transparency" in im.info:
                raise ValueError("Expected a binary grayscale PNG mask")
            values = np.asarray(im.convert("L"))
            if not np.isin(values, [0, 255]).all() or values.min() == values.max():
                raise ValueError("Mask needs both black (protected) and white (permitted) pixels")
            return values == 255, blob
        if im.format not in ("PNG", "JPEG") or im.mode not in ("RGB", "RGBA"):
            raise ValueError(f"{path.name}: expected sRGB RGB PNG or JPEG")
        if im.format == "PNG" and blob[24] != 8:
            raise ValueError("Export 8-bit sRGB review frames first")
        if "transparency" in im.info or (im.mode == "RGBA" and im.getextrema()[3][0] != 255):
            raise ValueError("Review frames must be opaque")
        if "icc_profile" in im.info:
            profile = ImageCms.ImageCmsProfile(BytesIO(im.info["icc_profile"]))
            if "srgb" not in ImageCms.getProfileDescription(profile).lower():
                raise ValueError(f"{path.name}: convert profile to sRGB before comparison")
        elif abs(im.info.get("gamma", 0.45455) - 0.45455) > .005:
            raise ValueError(f"{path.name}: check PNG gamma and export sRGB")
        return np.asarray(im.convert("RGB")), blob


def read_notes(file, w, h, count):
    note = json.loads(file.read_text(encoding="utf-8-sig")) if file else {}
    text_fields = ("title", "intent", "locked", "changes")
    if not isinstance(note, dict) or set(note) - {"regions", "anchors", "checks", *text_fields}:
        raise ValueError("Invalid notes keys, see ck-compare.md")
    for k in text_fields:
        if not isinstance(note.get(k, ""), str):
            raise ValueError(k + " must be text")
    for k in ("regions", "anchors"):
        if not isinstance(note.get(k, {}), dict):
            raise ValueError(k + " must be an object")
    for name, r in note.get("regions", {}).items():
        if not isinstance(r, list) or len(r) != 4 or not all(type(i) is int for i in r):
            raise ValueError(f"{name}: expected integer [x,y,width,height]")
        x, y, rw, rh = r
        if min(x, y) < 0 or min(rw, rh) <= 0 or x+rw > w or y+rh > h:
            raise ValueError(f"{name}: region out of bounds")
    for name, points in note.get("anchors", {}).items():
        if not isinstance(points, list) or len(points) != count:
            raise ValueError(f"{name}: give one point per image in reference, A, B order")
        for point in points:
            if (not isinstance(point, list) or len(point) != 2 or
                    not all(type(i) in (int, float) for i in point) or
                    not (0 <= point[0] < w and 0 <= point[1] < h)):
                raise ValueError(f"{name}: invalid anchor")
    checks = note.get("checks", [])
    if not isinstance(checks, list):
        raise ValueError("checks must be an array")
    frames = ("A", "B") if count == 3 else ("A",)
    for index, check in enumerate(checks):
        if not isinstance(check, dict) or set(check) - {"frame", "region", "issue", "test", "result"}:
            raise ValueError(f"checks[{index}]: invalid review fields")
        if check.get("frame") not in frames or "issue" not in check:
            raise ValueError(f"checks[{index}]: give a supplied frame ({' or '.join(frames)}) and issue")
        if not all(isinstance(value, str) and value.strip() for value in check.values()):
            raise ValueError(f"checks[{index}]: expected nonempty text")
        if "region" in check and check["region"] not in note.get("regions", {}):
            raise ValueError(f"checks[{index}]: unknown region")
    return note


def sample(rgb):
    # Bin display-linear relative luminance to limit peak memory on large shots.
    h = np.zeros(4097, np.int64)
    sums = np.zeros(3, np.float64)
    pixels = rgb.shape[0] * rgb.shape[1]
    for start in range(0, rgb.shape[0], 128):
        tile = rgb[start:start+128]
        sums += tile.sum(axis=(0, 1), dtype=np.float64)
        y = sum(k * LINEAR[tile[:, :, i]] for i, k in enumerate((.2126, .7152, .0722)))
        h += np.bincount(np.rint(y.ravel() * 4096).astype(np.int32), minlength=len(h))
    pct = np.searchsorted(h.cumsum(), np.ceil(pixels * np.array([.1, .5, .9]))) / 4096
    return {"meanRGB": np.rint(sums / pixels).astype(int).tolist(),
            "Y10_50_90": pct.round(5).tolist()}


def difference(a, b):
    d = np.empty(a.shape[:2], dtype=np.uint8)
    for start in range(0, a.shape[0], 128):
        sl = slice(start, start + 128)
        d[sl] = np.abs(a[sl].astype(np.int16) - b[sl]).max(axis=2)
    return d


def stats(d, tolerance):
    hist = np.bincount(d.ravel(), minlength=256)
    return {"pixels": int(d.size), "changed": int(hist[tolerance+1:].sum()),
            "p95": int(np.searchsorted(hist.cumsum(), np.ceil(.95 * d.size))),
            "max": int(d.max())}


def data_url(blob):
    mime = "png" if blob.startswith(b"\x89PNG") else "jpeg"
    return "data:image/" + mime + ";base64," + base64.b64encode(blob).decode("ascii")


def light_views(entries, size, has_variant):
    """Validate explicitly supplied diagnostic captures outside the measured pairs."""
    views, urls, seen = [], [], set()
    for frame, label, file in entries:
        label = label.strip()
        if frame not in ("A", "B") or (frame == "B" and not has_variant):
            raise ValueError("--light-view needs frame A, or B with --variant")
        if not label or (frame, label) in seen:
            raise ValueError("Give each light view a distinct nonempty label per frame")
        seen.add((frame, label))
        path = Path(file)
        _, blob = read_frame(path, size)
        views.append(dict(frame=frame, label=label, file=path.name))
        urls.append(data_url(blob))
    return views, urls


def build(args):
    if args.mask and not args.variant:
        raise ValueError("--mask requires --variant")
    if args.out.exists():
        raise ValueError("Use a fresh output directory to preserve previous comparisons")
    paths = [args.reference, args.match] + ([args.variant] if args.variant else [])
    a, blob = read_frame(paths[0])
    h, w = a.shape[:2]
    frames, urls = [a], [data_url(blob)]
    for path in paths[1:]:
        im, blob = read_frame(path, (w, h))
        frames.append(im)
        urls.append(data_url(blob))
    mask, mask_url = None, None
    if args.mask:
        mask, blob = read_frame(args.mask, (w, h), mask=True)
        mask_url = data_url(blob)
    notes = read_notes(args.notes, w, h, len(frames))
    regions = [(None, [0, 0, w, h]), *notes.get("regions", {}).items()]
    report = dict(size=[w, h], tolerance=args.tolerance, files=[p.name for p in paths],
                  mask=args.mask.name if args.mask else None, notes=notes, pairs=[])
    if args.baseline:
        report["baseline"] = True
    views, diagnostics = light_views(args.light_view, (w, h), bool(args.variant))
    if views:
        report["lightViews"] = views
    samples = [[sample(f[y:y+rh, x:x+rw]) for f in frames] for _, (x, y, rw, rh) in regions]
    for i in range(len(frames) - 1):
        d = difference(frames[i], frames[i+1])
        pair = dict(left=i, right=i+1, regions=[], anchors=[])
        for j, (name, box) in enumerate(regions):
            x, y, rw, rh = box
            pair["regions"].append(dict(name=name, box=box, samples=samples[j][i:i+2],
                                        delta=stats(d[y:y+rh, x:x+rw], args.tolerance)))
        for name, coords in notes.get("anchors", {}).items():
            p, q = coords[i:i+2]
            pair["anchors"].append(dict(name=name, dx=q[0]-p[0], dy=q[1]-p[1], px=round(dist(p, q), 3)))
        if i == 1 and mask is not None:
            pair["allowed"] = stats(d[mask], args.tolerance)
            pair["protected"] = stats(d[~mask], args.tolerance)
            if pair["protected"]["changed"]:
                # Spatial evidence for the artist, even when one pixel is hard to see.
                peak = np.where(mask, 0, d).argmax()
                pair["protected"]["peakXY"] = [int(peak % w), int(peak // w)]
        report["pairs"].append(pair)
    summary = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    payload = json.dumps(dict(report=report, frames=urls, mask=mask_url, diagnostics=diagnostics), ensure_ascii=False,
                         allow_nan=False).replace("<", r"\u003c")
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("/*CK_DATA*/") != 1:
        raise ValueError("Invalid review template")
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out/"CK_Metrics.json").write_text(summary, encoding="utf-8")
    (args.out/"CK_Review.html").write_text(template.replace("/*CK_DATA*/", payload), encoding="utf-8")
    print(args.out/"CK_Review.html")
    if "protected" in report["pairs"][-1]:
        p = report["pairs"][-1]["protected"]
        print(f"Protected pixels above tolerance: {p['changed']}/{p['pixels']}. Review before approval.")
    elif args.variant:
        print("No mask: protected area not verified.")
    if ck_opencv is not None:
        try:
            labels = ["Baseline" if getattr(args, "baseline", False) else "Ref", "A"] + (["B"] if args.variant else [])
            ck_opencv.run(frames, labels, notes, args.out)
        except Exception as ex:  # Diagnostics must never break the original comparison.
            print(f"OpenCV diagnostics skipped: {ex}", file=sys.stderr)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference", type=Path)
    p.add_argument("match", type=Path)
    p.add_argument("--baseline", action="store_true",
                   help="Label the first frame as an earlier render instead of a reference")
    p.add_argument("--light-view", nargs=3, action="append", default=[], metavar=("FRAME", "LABEL", "FILE"),
                   help="Attach a same-camera diagnostic image to A or B. Repeat for other views.")
    p.add_argument("--variant", type=Path)
    p.add_argument("--mask", type=Path)
    p.add_argument("--notes", type=Path)
    p.add_argument("--tolerance", type=int, default=0, metavar="0..254")
    p.add_argument("--out", type=Path, required=True)
    opt = p.parse_args()
    if not 0 <= opt.tolerance <= 254:
        p.error("Tolerance must be 0..254")
    try:
        build(opt)
    except (OSError, ValueError, ImageCms.PyCMSError) as ex:
        p.error(str(ex))
