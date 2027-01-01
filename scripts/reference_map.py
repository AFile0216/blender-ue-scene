"""Present manually identified landmarks over an unchanged reference in offline HTML."""
import argparse
import base64
import json
import math
import re
from html import escape
from pathlib import Path
from PIL import Image

TYPES = {"box": ("构件", "#56e2ed"), "point": ("定位", "#ffd266"),
         "line": ("结构", "#ff765b"), "measure": ("量尺", "#a2ef92"),
         "arrow": ("光向", "#ffaf4c")}


def render(source, spec):
    with Image.open(source) as im:
        if im.format not in ("PNG", "JPEG", "WEBP") or im.getexif().get(274, 1) != 1:
            raise ValueError("Use an upright PNG, JPEG or WebP")
        size, mime = im.size, Image.MIME[im.format]
        im.load()
    x0, y0, w, h = spec["frame"]
    if (not all(type(n) is int for n in spec["frame"]) or min(x0, y0) < 0 or
            min(w, h) < 1 or x0+w > size[0] or y0+h > size[1]):
        raise ValueError("Invalid active frame")
    title = escape(spec["title"])
    annotated = "true" if spec.get("annotated") is True else "false"
    seen, shapes, rows = set(), [], []
    fs = max(8, round(w/105))
    for m in spec["marks"]:
        key, kind, xy, state = (m[k] for k in ("id", "type", "xy", "state"))
        if (not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,19}", key) or key in seen
                or kind not in TYPES or not m["note"].strip()
                or state not in ("可见", "估读", "推断", "未知")):
            raise ValueError(f"Invalid mark or duplicate ID: {key}")
        seen.add(key)
        caption, color = TYPES[kind]
        if (not all(type(n) is int for n in xy) or len(xy) % 2 or
                (len(xy) < 4 if kind == "line" else len(xy) != (2 if kind == "point" else 4))):
            raise ValueError(f"Invalid coordinates: {key}")
        x, y = xy[:2]
        points = list(zip(xy[::2], xy[1::2]))
        if kind == "box":
            a, b = xy[2:]
            if min(a, b) <= 0 or x+a > w or y+b > h:
                raise ValueError(f"Invalid box: {key}")
            points = [(x, y)]
        if any(not (0 <= u < w and 0 <= v < h) for u, v in points):
            raise ValueError(f"Outside active frame: {key}")
        label = key
        if kind == "box":
            shape = f'<rect x="{x}" y="{y}" width="{a}" height="{b}"/>'
        elif kind == "point":
            shape = f'<circle cx="{x}" cy="{y}" r="{fs*.34}" fill="{color if state=="可见" else "none"}"/>'
        else:
            shape = f'<polyline points="{" ".join(map(str,xy))}"/>'
            if kind in ("arrow", "measure"):
                u, v = points[-1]
                length = math.hypot(u-x, v-y)
                if not length:
                    raise ValueError(f"Zero length: {key}")
                angle = math.degrees(math.atan2(v-y, u-x))
                if kind == "arrow":
                    shape += f'<path transform="translate({u} {v}) rotate({angle})" d="M-12 -5L0 0L-12 5"/>'
                else:
                    label += f" · {length:.1f} px"
                    for a, b in points:
                        shape += f'<path transform="translate({a} {b}) rotate({angle})" d="M0 -6V6"/>'
        tx, ty = m.get("label", [min(x+6, max(0, w-len(label)*fs*.65)), max(fs+2, y-9)])
        if not all(isinstance(n,(int,float)) and 0 <= n < extent for n,extent in ((tx,w),(ty,h))):
            raise ValueError(f"Outside label: {key}")
        dash = '' if state == '可见' else 'stroke-dasharray="6 5"'
        note = escape(m["note"])
        shapes.append(f'<g class="mark {kind}" id="m-{key}"><title>{key} · {state} · {note}</title>'
                      f'<g fill="none" stroke="{color}" stroke-width="2" {dash}>{shape}</g>'
                      f'<text x="{tx}" y="{ty}" fill="{color}">{label}</text></g>')
        rows.append(f'<tr data-key="{key}" tabindex="0"><td style="color:{color}">{key}</td>'
                    f'<td>{caption} · {state}</td><td>{xy}</td><td>{note}</td></tr>')
    if not rows:
        raise ValueError("No annotations")
    toggles = ''.join(f'<label style="color:{color}"><input type="checkbox" checked data-layer="{k}">{cn}</label>'
                      for k,(cn,color) in TYPES.items() if any(m['type']==k for m in spec['marks']))
    data = base64.b64encode(source.read_bytes()).decode("ascii")
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>{title}</title><style>
*{{box-sizing:border-box}}body{{background:#0b1117;color:#e7eef3;font:15px/1.6 system-ui;margin:0 auto;padding:18px;max-width:1680px}}
h1{{font-size:22px;margin:0}}header,nav{{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}}
nav{{justify-content:flex-start;margin:12px 0}}label,button,tr[data-key]{{cursor:pointer}}
button{{color:inherit;border:1px solid #425666;background:#182932;border-radius:5px;padding:6px 12px}}
svg{{display:block;width:100%;background:#101b24}}text{{font:bold {fs}px system-ui;paint-order:stroke;stroke:#081018;stroke-width:3;stroke-linejoin:round}}
small,header span{{color:#a1bbc8}}section{{overflow:auto}}table{{width:100%;border-collapse:collapse;min-width:640px;text-align:left}}
td,th{{border-bottom:1px solid #26343f;padding:8px}}td:nth-child(-n+2){{white-space:nowrap}}td:nth-child(3){{max-width:30vw;overflow-wrap:anywhere}}
tr:hover,tr:focus{{background:#1b303b}}.dim{{opacity:.1}}.off{{display:none}}
</style><header><h1>{title}</h1><span>{w} × {h} px　/　左上原点　/　{len(rows)} 项</span></header>
<nav><label><input type="checkbox" checked data-layer="photo">参考底图</label>{toggles}
<button id="clear">仅看底图</button><button id="plot">仅看结构图</button><button id="reset">叠加显示</button><small>虚线或空心点表示估读、遮挡或推断</small></nav>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" overflow="hidden">
<image class="photo" x="{-x0}" y="{-y0}" width="{size[0]}" height="{size[1]}" href="data:{mime};base64,{data}"/>
{''.join(shapes)}</svg><small>按编号回查　·　选择表格行以突出对应位置，再次点击恢复。坐标单位为 px。</small>
<section><table><thead><tr><th>编号</th><th>图层与依据</th><th>坐标</th><th>观察与复核方法</th></tr></thead><tbody>{''.join(rows)}</tbody></table></section>
<script>
const all=s=>document.querySelectorAll(s),inputs=all('input');
let active='';
function highlight(key){{active=key;all('.mark').forEach(g=>g.classList.toggle('dim',!!key&&g.id!='m-'+key))}}
function update(){{highlight('');inputs.forEach(i=>all('.'+i.dataset.layer).forEach(g=>g.classList.toggle('off',!i.checked)))}}
inputs.forEach(i=>i.onchange=update);
function mode(view){{inputs.forEach(i=>i.checked=view==='both'||(view==='photo')===(i.dataset.layer==='photo'));update()}}
document.querySelector('#clear').onclick=()=>mode('photo');
document.querySelector('#plot').onclick=()=>mode('plot');
document.querySelector('#reset').onclick=()=>mode('both');
if({annotated})mode('photo');
all('tr[data-key]').forEach(row=>{{row.onclick=()=>{{const key=row.dataset.key;
if(active===key){{if({annotated}&&inputs[0].checked)mode('photo');else highlight('')}}else{{const layer=document.getElementById('m-'+key).classList[1];
document.querySelector('input[data-layer="'+layer+'"]').checked=true;update();highlight(key);
document.querySelector('svg').scrollIntoView({{block:'center'}})}}}};
row.onkeydown=e=>{{if(e.key==='Enter')row.click()}}}});
</script></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("image", "layout", "report"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.report.suffix.lower() != ".html":
        parser.error("Report path must end in .html")
    result = render(args.image, json.loads(args.layout.read_text(encoding="utf-8-sig")))
    with args.report.open("x", encoding="utf-8") as f:
        f.write(result)
