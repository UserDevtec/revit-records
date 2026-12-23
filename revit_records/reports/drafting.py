"""Self-contained vector preview. All content comes from the reader."""

import json
from html import escape
from pathlib import Path
from math import dist, degrees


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
                path = outline([rows[j]["edge"] for j in r["edges"] if j in rows])
                color = r.get("color", "#dde3ea")
                if r.get("spacing", 0) > 0:
                    s = r["spacing"] * scale
                    shape = f'<pattern id="p{i}" width="{s}" height="{s}" patternUnits="userSpaceOnUse" patternTransform="rotate({-degrees(r["angle"])})"><rect width="{s}" height="{s}" fill="#f7f8fa" stroke="none"/><path d="M0 0H{s}" stroke="{color}" stroke-width="3"/></pattern>'
                    color = f"url(#p{i})"
                shape += f'<path fill="{color}" fill-rule="evenodd" d="{path}"/>'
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
                shape += f'<text x="{x}" y="{-y+2.5*scale}" font-size="{2.5*scale}">{escape(r["text"])}</text>'
            else:
                a, b = r["a"], r["b"]
                pts.extend([a, b])
                shape = f'<path d="M{xy(a)} L{xy(b)}"/>'
                for p in (a, b):
                    shape += f'<path d="M{xy(p)} m-5 5 l10 -10"/>'
                shape += f'<text x="{(a[0]+b[0])/2}" y="{-(a[1]+b[1])/2-5}" text-anchor="middle" font-size="{2.5*scale}">{r["mm"]:g}</text>'
            title = escape(f"{kind}  /  {i}  " + r.get("name", ""))
            body.append(f'<g data-id="{i}"><title>{title}</title>{shape}</g>')
    if not pts:
        return ""
    left, right = map(lambda fn: fn(p[0] for p in pts), (min, max))
    low, high = map(lambda fn: fn(p[1] for p in pts), (min, max))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{left-60} {-high-60} {right-left+120} {high-low+120}" fill="none" stroke="#273847" stroke-width="1.45">'
        + "".join(body)
        + "</svg>"
    )


def write(out, views):
    data = json.dumps(views, ensure_ascii=False, allow_nan=False)
    (out / "drafting.json").write_text(data, encoding="utf8")
    page = (
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Construction details</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#e8eef1;color:#183748;font:14px system-ui}header,nav{display:flex;align-items:center;gap:8px;flex-wrap:wrap}header{background:#fff;padding:12px 18px;border-bottom:1px solid #cad6db}strong{margin-right:16px}button{border:1px solid #d5dfe4;background:white;border-radius:6px;padding:8px 12px;color:inherit;cursor:pointer}button.active{background:#115967;color:white}main{display:grid;grid-template-columns:1fr 280px;height:calc(100vh - 60px)}article{overflow:auto;padding:16px}section{display:none;background:white;max-width:100%;margin:auto;box-shadow:0 2px 6px #17314219}section.active{display:block}svg{display:block;width:100%;height:auto}text{fill:#162f40;stroke:none;font-family:Arial,sans-serif;white-space:pre}g:hover,g.chosen{stroke:#007f96;stroke-width:3;cursor:pointer}g:hover text,g.chosen text{fill:#007f96}aside{background:white;padding:18px;overflow:auto;line-height:1.55}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}#tools{margin-left:auto}small{color:#516c7d}@media(max-width:760px){main{display:block}article{max-height:70vh}aside{height:auto}}@media print{header,aside{display:none}main,article{display:block;height:auto;overflow:visible;padding:0}section,section.active{display:block;box-shadow:none;break-after:page;max-width:100%!important;width:100%!important}}
</style>
<header><strong>Revit Records / Details</strong><nav></nav><div id="tools"><button id="minus">−</button> <button id="fit">Fit</button> <button id="plus">+</button> <button onclick="print()">Print</button></div></header>
<main><article>"""
        + "".join("<section>" + drawing(v) + "</section>" for v in views)
        + """</article><aside><b id="name"></b><p id="stats"></p><small>Reconstructed from RVT records. Select an object to inspect its fields in mm. Text layout, dimension graphics and line weights are approximate. Print fits the page. For study only.</small><pre></pre></aside></main>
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
function show(i){current=i;pages.forEach((s,j)=>{s.classList.toggle("active",i===j);$("nav").children[j].classList.toggle("active",i===j)});const v=views[i];$("#name").textContent=v.name;$("#stats").textContent="Source 1:"+v.scale+" · "+v.items.length+" records · "+v.unsupported.length+" flagged";$("pre").textContent="";resize(1);$("article").scrollTo(0,0)}
views.forEach((v,i)=>{const b=document.createElement("button");b.textContent=v.name;b.onclick=()=>{show(i);window.routeSample?.({title:v.name})};$("nav").append(b)});
$("article").onclick=e=>{const g=e.target.closest("g[data-id]");if(!g)return;$(".chosen")?.classList.remove("chosen");g.classList.add("chosen");$("pre").textContent=JSON.stringify(views[current].items.find(r=>r.id===Number(g.dataset.id)),(k,v)=>typeof v==="number"?+v.toFixed(5):v,2)};
$("#plus").onclick=()=>resize(zoom*1.35);$("#minus").onclick=()=>resize(zoom/1.35);$("#fit").onclick=()=>resize(1);show(Math.max(0,views.findIndex(v=>v.name===window.siteRoute?.title)))</script></html>"""
    )
    (out / "drafting.html").write_text(page, encoding="utf8")
