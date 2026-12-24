"""Self-contained vector preview. All content comes from the reader."""

import json
from html import escape
from pathlib import Path
from math import dist, degrees, cos, sin, ceil, floor


def xy(p):
    return f"{p[0]:.4f},{-p[1]:.4f}"


def outline(edges):
    pending = list(edges)
    result = []
    while pending:
        e = pending.pop()
        start, end = e["a"], e["b"]
        result.append("M" + xy(start) + " L" + xy(end))
        while dist(start, end) > 0.001:
            for j, q in enumerate(pending):
                if dist(end, q["a"]) < 0.001:
                    end = q["b"]
                elif dist(end, q["b"]) < 0.001:
                    end = q["a"]
                else:
                    continue
                pending.pop(j)
                result.append("L" + xy(end))
                break
            else:
                return ""
        result.append("Z")
    return " ".join(result)


def hatch_lines(i, path, edges, grids, scale, color):
    """Clip each family of parallel lines to the region in drafting coordinates."""
    parts = [
        f'<clipPath id="clip{i}"><path clip-rule="evenodd" d="{path}"/></clipPath><g clip-path="url(#clip{i})" stroke="{color}" stroke-width="{.24*scale}">'
    ]
    for grid in grids:
        angle = grid["angle"]
        c, s = cos(angle), sin(angle)
        ox, oy = [v * scale for v in grid["origin"]]
        step = grid["spacing"] * scale
        if step < 0.01 or not edges:
            continue
        uv = [
            ((x - ox) * c + (y - oy) * s, (y - oy) * c - (x - ox) * s)
            for e in edges
            for x, y, z in (e["a"], e["b"])
        ]
        u, v = zip(*uv)
        low, high = ceil(min(v) / step), floor(max(v) / step)
        if high - low > 3000:
            continue
        dash = [abs(d) * scale for d in grid["segments"]]
        dash_attr = (
            ' stroke-dasharray="' + " ".join(map(str, dash)) + '"'
            if sum(dash) > 0
            else ""
        )
        parts.append(
            f'<g transform="translate({ox} {-oy}) rotate({-degrees(angle)})"{dash_attr}>'
        )
        for index in range(low, high + 1):
            shift = min(u) - index * grid["shift"] * scale
            parts.append(
                f'<path d="M{min(u)} {-index*step}H{max(u)}" stroke-dashoffset="{shift}"/>'
            )
        parts.append("</g>")
    return "".join(parts) + "</g>"


def note_markup(row):
    text = row["text"]
    flags = row.get("runs", [])
    if len(flags) != len(text):
        return escape(text)
    result = []
    start = 0
    for end in range(1, len(text) + 1):
        mask = flags[start]
        if end < len(text) and mask == flags[end]:
            continue
        attrs = (
            (' font-weight="bold"' if mask & 1 else "")
            + (' font-style="italic"' if mask & 2 else "")
            + (' text-decoration="underline"' if mask & 4 else "")
        )
        result.append(f"<tspan{attrs}>{escape(text[start:end])}</tspan>")
        start = end
    return "".join(result)


def drawing(view):
    scale = view["scale"]
    rows = {r["id"]: r for r in view["items"]}
    pts = []
    body = []
    for kind in (
        "FilledRegion",
        "DetailLine",
        "DetailArc",
        "LinearDimension",
        "TextNote",
    ):
        for i, r in rows.items():
            if r["kind"] != kind:
                continue
            shape = ""
            if kind == "FilledRegion":
                edges = [rows[j]["edge"] for j in r["edges"] if j in rows]
                path = outline(edges)
                color = r.get("color", "#dde3ea")
                grids = r.get("grids", [])
                fill = "#fafbfc" if grids else color
                shape = f'<path fill="{fill}" fill-rule="evenodd" d="{path}"/>'
                if grids:
                    shape += hatch_lines(i, path, edges, grids, scale, color)
            elif "edge" in r:
                e = r["edge"]
                a, b, m = e["a"], e["b"], e["mid"]
                pts.extend([a, b, m])
                if "sketch_id" in r:
                    continue
                if kind == "DetailLine":
                    shape = f'<path d="M{xy(a)} L{xy(b)}"/>'
                else:
                    radius = dist(a, b) / 2
                    sweep = int(
                        (b[0] - a[0]) * (m[1] - a[1]) - (b[1] - a[1]) * (m[0] - a[0])
                        > 0
                    )
                    if (
                        abs(dist(a, m) - dist(b, m)) < 0.001
                        and abs(dist(a, m) ** 2 - 2 * radius**2) < 0.01
                    ):
                        shape = f'<path d="M{xy(a)} A{radius} {radius} 0 0 {sweep} {xy(b)}"/>'
            elif kind == "TextNote":
                x, y, _ = r["at"]
                pts.extend([(x, y), (x + len(r["text"]) * 1.55 * scale, y - 4 * scale)])
                for l in r["leaders"]:
                    pts.extend([l["end"], l["elbow"]])
                    shape += f'<path stroke-width=".85" d="M{x-3} {-y+1.4*scale} L{xy(l["elbow"])} L{xy(l["end"])}"/><circle cx="{l["end"][0]}" cy="{-l["end"][1]}" r="2" fill="#204b5c"/>'
                size = r.get("height", 2.5) * scale
                family = escape(r.get("font", "Arial"), quote=True)
                shape += f'<text x="{x}" y="{-y+size}" font-family="{family},Arial,sans-serif" font-size="{size}">{note_markup(r)}</text>'
            else:
                if r.get("automatic"):
                    continue
                a, b = r["a"], r["b"]
                pts.extend([a, b])
                shape = f'<path d="M{xy(a)} L{xy(b)}"/>'
                for p in (a, b):
                    shape += f'<path d="M{xy(p)} m-5 5 l10 -10"/>'
                shape += f'<text x="{(a[0]+b[0])/2}" y="{-(a[1]+b[1])/2-5}" text-anchor="middle" font-size="{2.5*scale}">{r["mm"]:g}</text>'
            if "weight" in r:
                # The stored pen number is exact. The on-screen width is an approximation.
                shape = f'<g stroke-width="{scale*(.10+.066*r["weight"])}">{shape}</g>'
            title = escape(f"{kind}  /  {i}  " + r.get("name", ""))
            body.append(f'<g data-id="{i}"><title>{title}</title>{shape}</g>')
    if not pts:
        return ""
    left, right = map(lambda fn: fn(p[0] for p in pts), (min, max))
    low, high = map(lambda fn: fn(p[1] for p in pts), (min, max))
    pad = max(60, 5 * scale)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{left-pad} {-high-pad} {right-left+2*pad} {high-low+2*pad}" fill="none" stroke="#273847" stroke-width="1.45">'
        '<style>text{fill:#162f40;stroke:none;white-space:pre}</style>'
        + "".join(body)
        + "</svg>"
    )


def write(out, views):
    data = json.dumps(views, ensure_ascii=False, allow_nan=False)
    (out / "drafting.json").write_text(data, encoding="utf8")
    page = (
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Construction details</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#e8eef1;color:#183748;font:14px system-ui}header,nav{display:flex;align-items:center;gap:8px;flex-wrap:wrap}header{background:#fff;padding:12px 18px;border-bottom:1px solid #cad6db}strong{margin-right:16px}button{border:1px solid #d5dfe4;background:white;border-radius:6px;padding:8px 12px;color:inherit;cursor:pointer}button.active{background:#115967;color:white}main{display:grid;grid-template-columns:1fr 280px;height:calc(100vh - 60px)}article{overflow:auto;padding:16px}section{display:none;background:white;max-width:100%;margin:auto;box-shadow:0 2px 6px #17314219}section.active{display:block}svg{display:block;width:100%;height:auto}text{fill:#162f40;stroke:none;white-space:pre}g:hover,g.chosen{stroke:#007f96;stroke-width:3;cursor:pointer}g:hover text,g.chosen text{fill:#007f96}aside{background:white;padding:18px;overflow:auto;line-height:1.55}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}#tools{margin-left:auto}small{color:#516c7d}@media(max-width:760px){main{display:block}article{max-height:70vh}aside{height:auto}}@media print{header,aside{display:none}main,article{display:block;height:auto;overflow:visible;padding:0}section,section.active{display:block;box-shadow:none;break-after:page;max-width:100%!important;width:100%!important}}
body{min-height:100dvh;display:flex;flex-direction:column}main{flex:1;height:auto;min-height:0}nav{gap:4px}nav button{padding:7px 9px}#tools{display:flex;gap:4px}aside{max-height:100dvh}#constraints{margin:16px 0 8px;display:block;width:100%;text-align:left;background:#e8f4f4;color:#145867}#constraints[aria-expanded=true]{background:#145867;color:white}#measures{width:100%;margin-bottom:10px;font:inherit;border:1px solid #b5c5ce;border-radius:4px}#measures option{padding:5px}g[data-id]:hover,g.chosen{stroke:#007f96}g g:hover{stroke-width:inherit}g[data-id]:hover text{fill:#007f96}
@media(min-width:761px){body{height:100dvh}main{overflow:hidden}}
@media print{body{display:block;height:auto}main{overflow:visible}.inspection{display:none}}
</style>
<header><strong>Revit Records / Details</strong><nav></nav><div id="tools"><button id="minus">−</button> <button id="fit">Fit</button> <button id="plus">+</button> <button onclick="print()">Print</button></div></header>
<main><article>"""
        + "".join("<section>" + drawing(v) + "</section>" for v in views)
        + """</article><aside><b id="name"></b><p id="stats"></p><small>Reconstructed from RVT records. Select an object to inspect its fields in mm. Pen indices come from the file. Display widths, font layout and dimension symbols are approximate. Print fits the page. For study only.</small><button id="constraints" aria-expanded="false" aria-controls="measures"></button><small id="related"></small><select id="measures" size="6" aria-label="Automatic dimensions" hidden></select><pre></pre></aside></main>
<script type="application/json" id="info">"""
        + json.dumps({"study": {v["name"]: v["id"] for v in views}}).replace(
            "<", r"\u003c"
        )
        + """</script><script>const views="""
        + data.replace("<", r"\u003c")
        + """;
const $=s=>document.querySelector(s),pages=[...document.querySelectorAll("section")];let current=0,zoom=1;
if(self!==top)document.querySelector("#tools button:last-child").hidden=true;
function resize(f){zoom=Math.max(.4,Math.min(6,f));pages[current].style.maxWidth="none";pages[current].style.width=zoom*100+"%"}
const list=$("#measures"),toggle=$("#constraints");
function clearSelection(){
  $(".chosen")?.classList.remove("chosen");
  document.querySelectorAll(".inspection").forEach(g=>g.remove());
  $("pre").textContent="";
}
function inspect(row){
  clearSelection();
  $("pre").textContent=JSON.stringify(row,(k,v)=>typeof v==="number"?+v.toFixed(5):v,2);
  const page=pages[current];
  if(!row.automatic){page.querySelector('[data-id="'+row.id+'"]')?.classList.add("chosen");return}
  const svg=page.querySelector("svg"),ns="http://www.w3.org/2000/svg";
  function mark(a,b){
    const l=document.createElementNS(ns,"line");
    for(const [k,v] of Object.entries({x1:a[0],y1:-a[1],x2:b[0],y2:-b[1],stroke:"#d54d18","stroke-width":5,"stroke-linecap":"round",class:"inspection","pointer-events":"none"}))l.setAttribute(k,v);
    svg.append(l)
  }
  for(const id of new Set(row.refs)){
    const e=views[current].items.find(r=>r.id===id)?.edge;
    if(e)mark(e.a,e.b)
  }
}
function measures(rows,ids=new Set()){
  const linked=r=>r.refs.some(id=>ids.has(id));
  rows.sort((a,b)=>Number(linked(b))-Number(linked(a)));
  const count=rows.filter(linked).length;
  list.replaceChildren();
  rows.forEach(r=>list.add(new Option((linked(r)?"* ":"")+Number(r.mm.toFixed(3))+" mm  /  #"+r.id+(r.locked?"  locked":""),String(r.id))));
  toggle.textContent="Automatic dimensions ("+rows.length+")";
  $("#related").textContent=count?count+" linked to selection, marked *":"";
  toggle.disabled=!rows.length;
  list.hidden=true;
  toggle.setAttribute("aria-expanded","false");
  list.onchange=()=>{const r=rows[list.selectedIndex];if(r)inspect(r)};
}
toggle.onclick=()=>{
  list.hidden=!list.hidden;
  toggle.setAttribute("aria-expanded",String(!list.hidden));
  if(!list.hidden){list.selectedIndex=0;list.onchange()}else clearSelection()
};
function show(i){current=i;clearSelection();measures(views[i].items.filter(r=>r.automatic));pages.forEach((s,j)=>{s.classList.toggle("active",i===j);$("nav").children[j].classList.toggle("active",i===j)});const v=views[i];$("#name").textContent=v.name;$("#stats").textContent="Source 1:"+v.scale+" · "+v.items.length+" records · "+v.unsupported.length+" flagged";$("pre").textContent="";resize(1);$("article").scrollTo(0,0)}
views.forEach((v,i)=>{const b=document.createElement("button");b.textContent=v.name;b.onclick=()=>{show(i);window.routeSample?.({title:v.name})};$("nav").append(b)});
$("article").onclick=e=>{
  const g=e.target.closest("g[data-id]");if(!g)return;
  const r=views[current].items.find(r=>r.id===Number(g.dataset.id));
  const ids=new Set(r.edges||[r.id]);
  measures(views[current].items.filter(m=>m.automatic),ids);
  inspect(r)
};
$("#plus").onclick=()=>resize(zoom*1.35);$("#minus").onclick=()=>resize(zoom/1.35);$("#fit").onclick=()=>resize(1);show(Math.max(0,views.findIndex(v=>v.name===window.siteRoute?.title)))</script></html>"""
    )
    (out / "drafting.html").write_text(page, encoding="utf8")
