"""OpenCV diagnostics for concept-art fidelity: silhouette overlay and Lab tone/temperature comparison.

Called by ck_compare.py after the original report is written. Adds files only; never changes
the original outputs, stdout or exit code.
"""
import json
import os
from pathlib import Path

import numpy as np

try:
    import cv2
except Exception:  # OpenCV missing or broken: the original comparison still runs.
    cv2 = None

FILES = {
    "edges": "CK_Edges_{tag}.png",
    "luma": "CK_LumaDiff_{tag}.png",
    "warmcool": "CK_WarmCoolDiff_{tag}.png",
    "diagnosis": "CK_Diagnosis_{tag}.png",
}
REPORT = "CK_OpenCV.json"

# Hint thresholds. Display-referred Lab units (L* 0..100, a*/b* about -128..127).
T_DL = 4.0          # mean L* difference worth reporting
T_SHADOW = 0.06     # shadow / highlight share difference
T_DB = 3.0          # b* difference (warm/cool)
T_DA = 3.0          # a* difference (red/green)
T_SHIFT_PCT = 1.0   # silhouette centroid shift, % of width/height
T_EDGE_IOU = 0.55   # tolerant edge overlap below this is reported
T_EDGE_COVER = 0.60 # share of reference edges matched by the render


def _font(size):
    from PIL import ImageFont
    candidates = [
        r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simsun.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/System/Library/Fonts/PingFang.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _save(path, rgb):
    from PIL import Image
    Image.fromarray(np.ascontiguousarray(rgb)).save(path)


def _edges(rgb):
    """Large-shape edges from the Lab gradient after smoothing away brush strokes and fine texture.

    The threshold is relative to the image's own strong gradients (99th percentile), so a darker
    render keeps the same silhouettes instead of losing them.
    """
    h, w = rgb.shape[:2]
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    smooth = cv2.GaussianBlur(lab, (0, 0), max(1.5, min(h, w) * 0.008))
    gx = cv2.Sobel(smooth, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(smooth, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.sqrt((gx ** 2 + gy ** 2).sum(axis=2))
    top = float(mag.max())
    if top < 4.0:
        return np.zeros((h, w), np.uint8)
    m8 = np.clip(mag / top * 255, 0, 255).astype(np.uint8)
    hi = float(np.clip(0.27 * np.percentile(m8, 99), 12, 80))
    edges = cv2.Canny(m8, hi * 0.4, hi)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(edges, 8)
    keep = np.zeros_like(edges)
    min_len = max(10, int(round(min(h, w) * 0.015)))
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] >= min_len:
            keep[labels == i] = 255
    return keep


def _tolerance(h, w):
    return max(2, int(round(min(h, w) * 0.006)))


def _edge_scores(ref_e, ren_e, tol):
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * tol + 1, 2 * tol + 1))
    ref_b, ren_b = ref_e > 0, ren_e > 0
    n_ref, n_ren = int(ref_b.sum()), int(ren_b.sum())
    if n_ref == 0 and n_ren == 0:
        return dict(edgeIoU=None, refCovered=None, renderMatched=None)
    ref_d = cv2.dilate(ref_e, kernel) > 0
    ren_d = cv2.dilate(ren_e, kernel) > 0
    covered = float((ref_b & ren_d).sum() / n_ref) if n_ref else 0.0
    matched = float((ren_b & ref_d).sum() / n_ren) if n_ren else 0.0
    union = int((ref_d | ren_d).sum())
    inter = int(((ref_b & ren_d) | (ren_b & ref_d)).sum())
    total = n_ref + n_ren
    iou = ((ref_b & ren_d).sum() + (ren_b & ref_d).sum()) / total if total else 0.0
    dt_ren = cv2.distanceTransform((~ren_b).astype(np.uint8), cv2.DIST_L2, 3) if n_ren else None
    dt_ref = cv2.distanceTransform((~ref_b).astype(np.uint8), cv2.DIST_L2, 3) if n_ref else None
    chamfer = []
    if dt_ren is not None and n_ref:
        chamfer.append(float(dt_ren[ref_b].mean()))
    if dt_ref is not None and n_ren:
        chamfer.append(float(dt_ref[ren_b].mean()))
    return dict(edgeIoU=round(iou, 4), refCovered=round(covered, 4), renderMatched=round(matched, 4),
                chamferPx=round(float(np.mean(chamfer)), 2) if chamfer else None)


def _centroid(mask):
    ys, xs = np.nonzero(mask)
    if len(xs) < 20:
        return None
    return float(xs.mean()), float(ys.mean())


def _shift(ref_e, ren_e):
    a, b = _centroid(ref_e > 0), _centroid(ren_e > 0)
    if a is None or b is None:
        return None
    h, w = ref_e.shape
    dx, dy = b[0] - a[0], b[1] - a[1]
    out = dict(dxPx=round(dx, 1), dyPx=round(dy, 1),
               dxPct=round(dx / w * 100, 2), dyPct=round(dy / h * 100, 2))
    try:
        win = cv2.createHanningWindow((w, h), cv2.CV_32F)
        (sx, sy), resp = cv2.phaseCorrelate(ref_e.astype(np.float32), ren_e.astype(np.float32), win)
        if np.isfinite(sx) and np.isfinite(sy):
            out["phaseShiftPx"] = [round(float(sx), 1), round(float(sy), 1)]
            out["phaseResponse"] = round(float(resp), 3)
    except cv2.error:
        pass
    return out


def _overlay(base_rgb, ref_e, ren_e):
    gray = cv2.cvtColor(base_rgb, cv2.COLOR_RGB2GRAY)
    canvas = np.repeat((gray * 0.35 + 20).astype(np.uint8)[:, :, None], 3, axis=2)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    r = cv2.dilate(ref_e, k) > 0
    n = cv2.dilate(ren_e, k) > 0
    canvas[r & ~n] = (40, 220, 200)     # 原画独有：青
    canvas[n & ~r] = (240, 50, 150)     # 渲染独有：品红
    canvas[r & n] = (255, 245, 150)     # 重合：浅黄
    return canvas


def _lab(rgb):
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    return (lab[:, :, 0] * (100.0 / 255.0), lab[:, :, 1] - 128.0, lab[:, :, 2] - 128.0,
            hsv[:, :, 1].astype(np.float32) / 255.0)


def _tone(vals, box):
    L, a, b, S = vals
    x, y, w, h = box
    l = L[y:y + h, x:x + w]
    return dict(L=round(float(l.mean()), 2),
                shadow=round(float((l < 20).mean()), 4),
                highlight=round(float((l > 80).mean()), 4),
                a=round(float(a[y:y + h, x:x + w].mean()), 2),
                b=round(float(b[y:y + h, x:x + w].mean()), 2),
                S=round(float(S[y:y + h, x:x + w].mean()), 4))


def _regions(w, h, named):
    xs = [round(i * w / 3) for i in range(4)]
    ys = [round(i * h / 3) for i in range(4)]
    grid = []
    for r, rn in enumerate(("上", "中", "下")):
        for c, cn in enumerate(("左", "中", "右")):
            grid.append((f"{rn}{cn}", [xs[c], ys[r], xs[c + 1] - xs[c], ys[r + 1] - ys[r]]))
    bands = [(name, [0, ys[i], w, ys[i + 1] - ys[i]])
             for i, name in enumerate(("上条带", "中条带", "下条带"))]
    extra = [(name, list(box)) for name, box in named]
    return grid, bands, extra


def _diverging(diff, limit, neg_rgb, pos_rgb, base_rgb):
    """Negative -> neg colour, positive -> pos colour, over a dimmed grayscale of the render."""
    gray = cv2.cvtColor(base_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    bg = np.repeat((gray * 0.45 + 0.08)[:, :, None], 3, axis=2)
    t = np.clip(diff / limit, -1, 1)
    mag = np.abs(t)[:, :, None]
    colour = np.where(t[:, :, None] < 0, np.array(neg_rgb, np.float32), np.array(pos_rgb, np.float32)) / 255.0
    out = bg * (1 - mag) + colour * mag
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


def _draw_grid(rgb, w, h, scale):
    img = rgb.copy()
    for i in (1, 2):
        x = int(round(i * w / 3) * scale)
        y = int(round(i * h / 3) * scale)
        cv2.line(img, (x, 0), (x, img.shape[0] - 1), (255, 255, 255), 1)
        cv2.line(img, (0, y), (img.shape[1] - 1, y), (255, 255, 255), 1)
    return img


def _region_hints(name, ref, ren):
    hints = []
    dL = ren["L"] - ref["L"]
    dShadow = ren["shadow"] - ref["shadow"]
    dHigh = ren["highlight"] - ref["highlight"]
    db = ren["b"] - ref["b"]
    da = ren["a"] - ref["a"]
    if dL <= -T_DL:
        hints.append(f"{name}：渲染比原画暗（L* {dL:+.1f}）" +
                     ("，暗部占比明显升高，暗部可能压得过死，检查补光/环境光/曝光" if dShadow >= T_SHADOW else "，可提高该区域受光或曝光"))
    elif dL >= T_DL:
        hints.append(f"{name}：渲染比原画亮（L* {dL:+.1f}）" +
                     ("，高光占比升高，检查是否过曝或亮区过大" if dHigh >= T_SHADOW else "，可压低该区域亮度"))
    elif dShadow >= T_SHADOW:
        hints.append(f"{name}：整体亮度接近，但暗部占比升高 {dShadow * 100:+.0f}%，暗部层次可能丢失")
    if db <= -T_DB:
        hints.append(f"{name}：比原画偏冷（b* {db:+.1f}，偏蓝），可加暖或减弱冷光")
    elif db >= T_DB:
        weaker = ref["b"] < 0 and ren["b"] <= 0 and abs(ren["b"]) < abs(ref["b"])
        hints.append(f"{name}：比原画偏暖（b* {db:+.1f}" + ("，蓝色减弱、向中性靠近）" if weaker else "，偏黄）") +
                     "，可降暖或补冷色环境光")
    if da <= -T_DA:
        hints.append(f"{name}：比原画偏绿（a* {da:+.1f}）")
    elif da >= T_DA:
        hints.append(f"{name}：比原画偏红/品红（a* {da:+.1f}）")
    return hints


def _edge_hints(scores, shift, cells):
    hints = []
    if shift:
        if shift.get("phaseResponse", 0) >= 0.3 and "phaseShiftPx" in shift:
            h, w = shift["_size"]
            sx, sy = shift["phaseShiftPx"]
            shift = dict(shift, dxPx=sx, dyPx=sy, dxPct=round(sx / w * 100, 2), dyPct=round(sy / h * 100, 2))
        if abs(shift["dxPct"]) >= T_SHIFT_PCT:
            hints.append(f"剪影重心比原画偏{'右' if shift['dxPx'] > 0 else '左'} {abs(shift['dxPx']):.0f}px"
                         f"（{abs(shift['dxPct']):.1f}% 宽），先查相机/构图和主体位置")
        if abs(shift["dyPct"]) >= T_SHIFT_PCT:
            hints.append(f"剪影重心比原画偏{'下' if shift['dyPx'] > 0 else '上'} {abs(shift['dyPx']):.0f}px"
                         f"（{abs(shift['dyPct']):.1f}% 高），先查相机俯仰、地平线和主体高度")
    if scores.get("edgeIoU") is not None and scores["edgeIoU"] < T_EDGE_IOU:
        hints.append(f"轮廓重合度偏低（容差内 Edge IoU {scores['edgeIoU']:.2f}），对照剪影叠加图检查大形")
    elif scores.get("refCovered") is not None and scores["refCovered"] < T_EDGE_COVER:
        hints.append(f"原画轮廓只有 {scores['refCovered'] * 100:.0f}% 在渲染中对上，检查缺失或错位的形体")
    weak = [c for c in cells if c["refCovered"] is not None and c["refPixels"] >= 40 and c["refCovered"] < 0.45]
    weak.sort(key=lambda c: c["refCovered"])
    for c in weak[:3]:
        move = ""
        if c.get("dxPx") is not None:
            parts = []
            if abs(c["dxPx"]) >= 3:
                parts.append(f"偏{'右' if c['dxPx'] > 0 else '左'} {abs(c['dxPx']):.0f}px")
            if abs(c["dyPx"]) >= 3:
                parts.append(f"偏{'下' if c['dyPx'] > 0 else '上'} {abs(c['dyPx']):.0f}px")
            move = "，该区轮廓重心" + "、".join(parts) if parts else ""
        hints.append(f"{c['name']}：原画轮廓仅 {c['refCovered'] * 100:.0f}% 对上{move}")
    return hints


def _tone_hints(tone):
    """Full frame, then bands, then notes regions, then only grid cells that deviate from the full frame."""
    hints = []
    full = tone["full"][0]
    hints += _region_hints("全画面", full["left"], full["right"])
    for row in tone["bands"] + tone["regions"]:
        hints += _region_hints(row["name"], row["left"], row["right"])
    local = []
    for row in tone["grid"]:
        d = row["delta"]
        score = abs(d["L"] - full["delta"]["L"]) / T_DL + abs(d["b"] - full["delta"]["b"]) / T_DB
        if abs(d["L"] - full["delta"]["L"]) >= T_DL or abs(d["b"] - full["delta"]["b"]) >= T_DB:
            local.append((score, row))
    local.sort(key=lambda item: -item[0])
    for _, row in local[:3]:
        d = row["delta"]
        hints.append(f"{row['name']}：与全画面不同，局部 L* {d['L']:+.1f}（全画面 {full['delta']['L']:+.1f}），"
                     f"b* {d['b']:+.1f}（全画面 {full['delta']['b']:+.1f}），优先检查这一格的灯光")
    return hints


def _panel(rgb, width):
    h, w = rgb.shape[:2]
    scale = width / w
    size = (width, max(1, int(round(h * scale))))
    interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    return cv2.resize(rgb, size, interpolation=interp), scale


def _compose(path, panels, lines, title):
    from PIL import Image, ImageDraw
    width = 520
    gap, head, cap = 12, 44, 30
    tiles = []
    for label, img in panels:
        p, _ = _panel(img, width)
        tiles.append((label, p))
    cols = 3
    rows = (len(tiles) + cols - 1) // cols
    th = max(t.shape[0] for _, t in tiles)
    font_t, font_c, font_b = _font(24), _font(19), _font(18)
    text_h = 16 + len(lines) * 26 + 12
    W = cols * width + (cols + 1) * gap
    H = head + rows * (cap + th + gap) + text_h
    canvas = Image.new("RGB", (W, H), (24, 24, 28))
    draw = ImageDraw.Draw(canvas)
    draw.text((gap, 10), title, fill=(240, 240, 240), font=font_t)
    for i, (label, t) in enumerate(tiles):
        r, c = divmod(i, cols)
        x = gap + c * (width + gap)
        y = head + r * (cap + th + gap)
        draw.text((x, y + 4), label, fill=(220, 220, 220), font=font_c)
        canvas.paste(Image.fromarray(np.ascontiguousarray(t)), (x, y + cap))
    y = head + rows * (cap + th + gap) + 8
    for line, colour in lines:
        draw.text((gap, y), line, fill=colour, font=font_b)
        y += 26
    canvas.save(path)


def analyse_pair(left, right, left_name, right_name, named_regions, out, tag):
    h, w = left.shape[:2]
    tol = _tolerance(h, w)
    ref_e, ren_e = _edges(left), _edges(right)
    scores = _edge_scores(ref_e, ren_e, tol)
    shift = _shift(ref_e, ren_e)
    if shift is not None:
        shift["_size"] = [h, w]
    grid, bands, extra = _regions(w, h, named_regions)
    cells = []
    for name, box in grid:
        x, y, rw, rh = box
        s = _edge_scores(ref_e[y:y + rh, x:x + rw], ren_e[y:y + rh, x:x + rw], tol)
        cs = _shift(ref_e[y:y + rh, x:x + rw], ren_e[y:y + rh, x:x + rw])
        cells.append(dict(name=name, box=box, refPixels=int((ref_e[y:y + rh, x:x + rw] > 0).sum()),
                          refCovered=s.get("refCovered"), edgeIoU=s.get("edgeIoU"),
                          dxPx=cs["dxPx"] if cs else None, dyPx=cs["dyPx"] if cs else None))
    lv, rv = _lab(left), _lab(right)
    tone = {}
    for key, regions in (("full", [("全画面", [0, 0, w, h])]), ("grid", grid), ("bands", bands), ("regions", extra)):
        rows = []
        for name, box in regions:
            a, b = _tone(lv, box), _tone(rv, box)
            delta = {k: round(b[k] - a[k], 4) for k in a}
            rows.append(dict(name=name, box=box, left=a, right=b, delta=delta))
        tone[key] = rows
    hints = _edge_hints(scores, shift, cells) + _tone_hints(tone)
    if left_name != "Ref":
        hints = [t.replace("原画", left_name).replace("渲染", right_name) for t in hints]
    if not hints:
        hints.append("未发现超过提示阈值的构图、明暗或冷暖偏差；仍需人工判断焦点、情绪与材质。")

    overlay = _overlay(right, ref_e, ren_e)
    dL = rv[0] - lv[0]
    db = rv[2] - lv[2]
    luma = _diverging(dL, 30.0, (40, 90, 255), (255, 70, 40), right)       # 蓝=渲染更暗，红=渲染更亮
    warm = _diverging(db, 20.0, (40, 120, 255), (255, 170, 30), right)     # 蓝=渲染偏冷，橙=渲染偏暖
    files = {k: v.format(tag=tag) for k, v in FILES.items()}
    _save(out / files["edges"], overlay)
    scale = min(1.0, 1040 / w)
    small = lambda img: cv2.resize(img, (int(round(w * scale)), int(round(h * scale))), interpolation=cv2.INTER_AREA)
    _save(out / files["luma"], _draw_grid(small(luma), w, h, scale))
    _save(out / files["warmcool"], _draw_grid(small(warm), w, h, scale))

    g = tone["full"][0]
    summary = (f"全画面：L* {g['left']['L']:.1f} → {g['right']['L']:.1f}（{g['delta']['L']:+.1f}），"
               f"暗部占比 {g['left']['shadow'] * 100:.0f}% → {g['right']['shadow'] * 100:.0f}%，"
               f"b* {g['left']['b']:+.1f} → {g['right']['b']:+.1f}（{g['delta']['b']:+.1f}），"
               f"a* {g['delta']['a']:+.1f}")
    edge_line = "轮廓：" + (f"容差 {tol}px 内 Edge IoU {scores['edgeIoU']:.2f}，原画轮廓对上 {scores['refCovered'] * 100:.0f}%"
                          if scores.get("edgeIoU") is not None else "未检测到可用轮廓")
    if shift:
        if shift.get("phaseResponse", 0) >= 0.3 and "phaseShiftPx" in shift:
            edge_line += f"，整体平移 dx {shift['phaseShiftPx'][0]:+.0f}px / dy {shift['phaseShiftPx'][1]:+.0f}px（相位相关）"
        else:
            edge_line += f"，轮廓重心偏移 dx {shift['dxPx']:+.0f}px / dy {shift['dyPx']:+.0f}px"
    shown = hints[:12]
    lines = [(summary, (235, 235, 235)), (edge_line, (235, 235, 235))]
    lines += [("· " + t, (255, 214, 120)) for t in shown]
    if len(hints) > len(shown):
        lines.append((f"…另有 {len(hints) - len(shown)} 条，见 {REPORT}", (180, 180, 180)))
    lines.append(("图例：剪影叠加 青=仅原画 品红=仅渲染 浅黄=重合；亮度差 蓝=渲染更暗 红=更亮；冷暖差 蓝=渲染偏冷 橙=偏暖",
                  (170, 170, 170)))
    _compose(out / files["diagnosis"],
             [(f"{left_name}（左图）", left), (f"{right_name}（右图）", right),
              ("剪影/轮廓叠加", overlay),
              ("亮度差 L*（右 − 左）", _draw_grid(luma, w, h, 1.0)),
              ("冷暖差 b*（右 − 左）", _draw_grid(warm, w, h, 1.0))],
             lines, f"原画还原诊断 · {left_name} ↔ {right_name}")
    if shift is not None:
        shift.pop("_size", None)
    return dict(left=left_name, right=right_name, tolerancePx=tol, edges=dict(scores, shift=shift, cells=cells),
                tone=tone, hints=hints, files=files)


def run(frames, names, notes, out):
    """Write OpenCV diagnostics next to the original report. Returns the report dict or None."""
    if cv2 is None:
        return None
    named = list((notes or {}).get("regions", {}).items())
    pairs = []
    tags = ["Ref_A", "A_B"]
    for i in range(len(frames) - 1):
        pairs.append(analyse_pair(frames[i], frames[i + 1], names[i], names[i + 1], named, Path(out), tags[i]))
    lines = []
    for pair in pairs:
        lines.append(f"[OpenCV 诊断 {pair['left']} ↔ {pair['right']}] {pair['files']['diagnosis']}")
        lines += ["  - " + hint for hint in pair["hints"]]
    (Path(out) / "CK_OpenCV_Hints.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    report = dict(opencv=cv2.__version__,
                  note="诊断提示用于指导下一轮迭代，不是通过/不通过判定；原画透视夸张时以大构图、大明暗和冷暖为准。",
                  pairs=pairs)
    (Path(out) / REPORT).write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return report
