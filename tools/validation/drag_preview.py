"""Exercise standalone family reference grips with real browser pointer events.

Run python -m tools.validation.drag_preview viewer/webgl.html reference-folder
on a locally generated page. Supply one editable input per C# edit state.
The browser receives only the gesture target, never the reference geometry.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright


# Convert requested edit to mouse travel using the orthographic camera. Avoid
# calling the inverse projection or solver under test to simulate the gesture.
GESTURE = """([id,end,target])=>{
 const driver=referenceEdit.drivers.get(id+":"+end);
 const field=document.querySelector('[data-parameter="'+driver.key+'"]');
 const change=target-field.valueAsNumber;
 let delta;
 if(driver.motion)delta=driver.motion.map(x=>x*change);
 else{
   const line=info.family.lines.find(l=>l.id===id);
   const p=(end?line.end:line.start).map((x,i)=>x-driver.mid[i]);
   const t=change*driver.sign*Math.PI/180,c=Math.cos(t),s=Math.sin(t);
   delta=[(c-1)*p[0]-s*p[1],s*p[0]+(c-1)*p[1],0];
 }
 const [x,y,z]=delta;
 const scale=Math.min(cv.clientWidth,cv.clientHeight)*zoom*referenceFrame/(2*radius);
 return [scale*(Math.cos(az)*x+Math.sin(az)*y),
  scale*(Math.sin(az)*Math.sin(tilt)*x-Math.cos(az)*Math.sin(tilt)*y-Math.cos(tilt)*z)];
}"""

SNAPSHOT = """()=>{
 const s=referenceState;
 if(!s)throw Error("Drag produced no preview");
 return JSON.stringify({values:[...s.values],traces:[...s.traces],copies:s.copies,
   parts:[...s.parts].map(([id,p])=>[id,{...p,points:scene.meshes[id][0],faces:scene.meshes[id][1]}])});
}"""


def frame(page):
    page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))")


def drag(page, key, target, index):
    choices = page.evaluate("""key=>[...referenceEdit.drivers.values()]
        .filter(d=>d.key===key).map(d=>[d.id,d.end])""", key)
    if not choices:
        raise ValueError(f"No drag handle for {key}")
    ident, end = choices[index % len(choices)]
    page.select_option("#refDimension", value=f"ref:{ident}")
    page.click("#top" if end >= 0 else "#iso")
    frame(page)
    grip = page.locator(f'[data-drag-ref="{ident}"][data-end="{end}"]')
    box = grip.bounding_box()
    if not box:
        raise AssertionError(f"Grip {ident} missing")
    x, y = box["x"]+box["width"]/2, box["y"]+box["height"]/2
    dx, dy = page.evaluate(GESTURE, [ident, end, target])
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+dx, y+dy, steps=4)
    frame(page)
    if not page.locator("#refReadout").is_visible():
        raise AssertionError(f"Grip {ident} did not start a preview")
    page.mouse.up()
    frame(page)
    actual = float(page.locator(f'[data-parameter="{key}"]').input_value())
    if abs(actual-target) > .001:
        raise AssertionError(f"Grip {ident} produced {actual}, expected {target}")


def check(browser, viewer, folder):
    page = browser.new_page(viewport={"width": 1560, "height": 1060})
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", lambda route: route.continue_()
               if route.request.url == viewer.as_uri() else route.abort())
    page.goto(viewer.as_uri(), timeout=30000)
    page.check("#refShow")
    states = (folder/"states.jsonl").read_text(encoding="utf-8-sig").splitlines()
    with tempfile.TemporaryDirectory() as tmp:
        for index, line in enumerate(states):
            state = json.loads(line)
            if state.get("error") or len(state["edits_mm"]) != 1:
                raise ValueError("Expected single-input edit snapshots")
            if page.input_value("#flexType") != state["type"]:
                raise ValueError("The browser and reference type differ")
            (key, value), = state["edits_mm"].items()
            drag(page, int(key), value, index)
            snapshot = page.evaluate(SNAPSHOT)
            (Path(tmp)/f"{index}.json").write_text(snapshot, encoding="utf8")
            page.click("#flexRestore")
            frame(page)
        if errors:
            raise AssertionError(errors)
        subprocess.run(["node", str(Path(__file__).with_name("family_preview.js")),
                        str(viewer), str(folder), tmp], check=True)
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.environ.get("PLAYWRIGHT_CHANNEL"),
                                     args=["--enable-unsafe-swiftshader"])
        check(browser, Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
        browser.close()
