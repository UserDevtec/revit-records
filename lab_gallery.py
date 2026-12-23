"""Package only the synthetic lab pages as one offline HTML file."""

from pathlib import Path
import json, sys

samples = {
    "Baseline": "Compare the two rows. Linked grows from 350 to 780 mm. Detached stays at 350 mm in both rows.",
    "Rotated": "The same ten instances are rotated 30 degrees on a second elevation. Inspect the instance codes.",
    "Nested": "Select Bay, Rack and Seat. The LabCode value travels through both nesting levels. The Linked child keeps its own code.",
    "Linked": "LabDepth controls the extrusion end. Compare both type values with Detached.",
    "Detached": "The geometry link was removed. The parameter and formula still exist.",
    "Manual": "The two LabDouble values equal the calculated results in Linked, but were entered by hand.",
    "Triple": "LabDouble is a test field. Its expression multiplies LabDepth by three.",
    "Half": "The formula divides a length by a scalar.",
    "Sum": "The formula adds two references to the same length.",
    "Difference": "LabOffset is a separate 61 mm length subtracted from LabDepth.",
    "Seat": "A shared furniture family with two sizes.",
    "Cabinet": "A casework family. The template retains a third type with a blank name.",
    "Pump": "Mechanical equipment with an independent instance length and a text code.",
    "Rack": "A shared assembly with two children. One receives its parent's code.",
    "Bay": "A host assembly containing Rack and a non-shared cabinet.",
}


def gallery(root, target):
    pages = {}
    for name in samples:
        folder = root / name
        page = (folder / "index.html").read_text(encoding="utf8")
        stats = json.loads((folder / "coverage.json").read_text())["totals"]
        pages[name] = {
            "page": page.replace(
                '<details class="family">', '<details class="family" open>'
            ),
            "note": samples[name],
            "matches": stats["matched"],
        }
    data = json.dumps(pages).replace("<", "\\u003c")
    html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Family lab | Revit Records</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#153342;font:15px/1.5 system-ui;background:#f1f5f6}
body{display:grid;grid-template-columns:212px 1fr;height:100vh}
aside{padding:24px 14px;overflow:auto;background:#102e3c;color:white}
h1{font-size:23px;margin:0 10px 24px}h2{font-size:11px;color:#83dfcf;letter-spacing:1.6px;margin:20px 10px 7px}
button{color:#e1edf0;background:none;display:block;font:inherit;width:100%;text-align:left;border:none;padding:7px 12px;border-radius:6px;cursor:pointer}
button:hover{background:#234553}button.active{background:#9ee6d7;color:#102e3c;font-weight:650}
main{display:flex;flex-direction:column;min-width:0;min-height:0}header{padding:15px 25px;background:white}
strong{font-size:19px}span{font-size:13px;color:#09675d;margin-left:18px}p{margin:3px 0}
iframe{border:0;width:100%;flex:1}
@media(max-width:700px){body{grid-template-columns:1fr;grid-template-rows:auto 1fr}aside{white-space:nowrap;padding:8px}h1,h2{display:none}button{display:inline-block;width:auto}}
</style>
<aside><h1>Family lab</h1></aside>
<main><header><strong></strong><span></span><p></p></header><iframe title="Offline Revit model" sandbox="allow-scripts"></iframe></main>
<script>
const data=__DATA__,nav=document.querySelector("aside");
for(const [i,name] of Object.keys(data).entries()){
 const group={0:"PROJECTS",3:"PARAMETER TESTS",10:"COMPONENTS"}[i];
 if(group){const h=document.createElement("h2");h.textContent=group;nav.append(h)}
 const b=document.createElement("button");b.textContent=name;nav.append(b);
 b.onclick=()=>{nav.querySelectorAll("button").forEach(x=>x.classList.toggle("active",x===b));
 const item=data[name];document.querySelector("strong").textContent=name;
 document.querySelector("span").textContent=item.matches+" / "+item.matches+" meshes matched C#";
 document.querySelector("p").textContent=item.note;
 document.querySelector("iframe").srcdoc=item.page;};
}
nav.querySelector("button").click();
</script></html>"""
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_text(html.replace("__DATA__", data), encoding="utf8")


if __name__ == "__main__":
    gallery(Path(sys.argv[1]), Path(sys.argv[2]))
