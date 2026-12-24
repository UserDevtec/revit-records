"""Exercise standalone family reference grips with real browser pointer events.

Run python -m tools.validation.drag_preview viewer/webgl.html reference-folder [--prefer-linked]
on a locally generated page. Each edit state can include multiple lengths.
For a controlled pair of roots whose sum is known, pass --paired-sum=200
to start from the opposite input and exercise the solution buttons and undo.
The browser receives only the gesture target, never the reference geometry.
"""

import json
import math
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
 if(driver.offset)delta=driver.offset(target);
 else if(driver.motion)delta=driver.motion.map(x=>x*change);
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


def drag(page, key, target, index, prefer_linked=False):
    choices = page.evaluate("""key=>[...referenceEdit.choices.values()]
        .filter(list=>list.some(d=>d.key===key)).map(list=>{
          const d=list.find(d=>d.key===key);
          return [d.id,d.end,list.length,d.angular?Math.hypot(...d.motion):0];
        })""", key)
    # A small flange angle can move a trace by less than a screen pixel.
    # Choose the most sensitive of its equivalent reference planes.
    sensitivity = max((c[3] for c in choices), default=0)
    choices = [c[:3] for c in choices if c[3] >= sensitivity * .9]
    if prefer_linked:
        choices = ([c for c in choices if c[2] > 1] or
                   [c for c in choices if c[1] >= 0] or choices)
    else:
        choices = [c for c in choices if c[2] == 1] or choices
    if not choices:
        raise ValueError(f"No drag handle for {key}")
    ident, end, count = choices[index % len(choices)]
    page.select_option("#refDimension", value=f"ref:{ident}")
    if count > 1:
        page.select_option("#refDriver", value=str(key))
    page.click("#top" if end >= 0 else "#iso")
    frame(page)
    grip = page.locator(f'[data-drag-ref="{ident}"][data-end="{end}"]')
    box = grip.bounding_box()
    if not box:
        raise AssertionError(f"Grip {ident} missing")
    x, y = box["x"]+box["width"]/2, box["y"]+box["height"]/2
    dx, dy = page.evaluate(GESTURE, [ident, end, target])
    fine = (end < 0 or page.evaluate("k=>!!referenceEdit.drivers.get(k)?.motion", f"{ident}:{end}")) and math.hypot(dx, dy) < 4
    if fine:
        page.keyboard.down("Shift")
        dx *= 10
        dy *= 10
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+dx, y+dy, steps=4)
    frame(page)
    if not page.locator("#refReadout").is_visible():
        raise AssertionError(f"Grip {ident} did not start a preview")
    page.mouse.up()
    if fine:
        page.keyboard.up("Shift")
    frame(page)
    actual = float(page.locator(f'[data-parameter="{key}"]').input_value())
    if abs(actual-target) > .001:
        raise AssertionError(f"Grip {ident} produced {actual}, expected {target}")
    return dict(reference=ident, end=end, available=count, input=key, target=target, fine=fine)


def choose_solution(page, key, target, paired_sum):
    """Use a known fixture symmetry independent of the browser's search."""
    # Apply the saved type's visibility flags before choosing a plane.
    page.click("#flexApply")
    frame(page)
    ident = page.evaluate("""key=>{
        const options=[...referenceEdit.choices.values()].flat()
          .filter(d=>d.key===key&&d.solutions&&d.end===-1);
        // Prefer visible geometry when a hidden array member lies beyond the frame.
        return (options.find(d=>{
          const p=info.family.planes.find(p=>p.id===d.id);
          return p.start.every((x,j)=>Math.abs(x-p.end[j])>.001||Math.abs(p.cut_vector[j])>.001||
            (x>=datumBox[0][j]-.01&&x<=datumBox[1][j]+.01));
        })||options[0])?.id;
    }""", key)
    if ident is None:
        raise ValueError(f"No nonlinear plane for {key}")
    page.select_option("#refDimension", value=f"ref:{ident}")
    if page.is_visible("#refDriver"):
        page.select_option("#refDriver", value=str(key))
    field = page.locator(f'[data-parameter="{key}"]')
    other = paired_sum - target
    if page.evaluate("k=>info.family.parameters.find(p=>p.id===k)?.values.some(v=>v.degrees!=null)", key):
        other %= 360
    field.fill(str(other))
    page.click("#flexApply")
    frame(page)
    def trace():
        return page.evaluate("id=>referenceState.traces.get(id).flat()", ident)
    original = trace()
    if other == target:
        if page.is_visible("#refSolutions") or not page.locator(f'[data-drag-ref="{ident}"]').count():
            raise AssertionError("Expected one solution and a grip at the turning point")
    else:
        matches = page.locator("#refSolutions button").evaluate_all(
            "(buttons,t)=>buttons.map(b=>+b.dataset.solution).findIndex(x=>Math.abs(x-t)<1e-5)", target)
        if matches < 0:
            raise AssertionError(f"Missing second solution for {ident} at {target}")
        page.locator("#refSolutions button").nth(matches).click()
        frame(page)
        if math.dist(original, trace()) > .0001:
            raise AssertionError("Reference position changed between solutions")
    return dict(reference=ident, input=key, target=target, other=other)


def check(browser, viewer, folder, prefer_linked=False, paired_sum=None):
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
        gestures = []
        for index, line in enumerate(states):
            state = json.loads(line)
            if state.get("error") or not state["edits_mm"]:
                raise ValueError("Expected a valid C# edit snapshot")
            if page.input_value("#flexType") != state["type"]:
                raise ValueError("The browser and reference type differ")
            for key, value in state["edits_mm"].items():
                if paired_sum is not None:
                    if len(state["edits_mm"]) != 1:
                        raise ValueError("Expected a single paired input")
                    gesture = choose_solution(page, int(key), value, paired_sum)
                else:
                    gesture = drag(page, int(key), value, index, prefer_linked)
                gestures.append(dict(gesture, state=index))
            # A later edit to a shared datum must preserve earlier inputs.
            for key, value in state["edits_mm"].items():
                actual = float(page.locator(f'[data-parameter="{int(key)}"]').input_value())
                if abs(actual-value) > .001:
                    raise AssertionError(f"Earlier input {key} drifted to {actual}")
            snapshot = page.evaluate(SNAPSHOT)
            (Path(tmp)/f"{index}.json").write_text(snapshot, encoding="utf8")
            if paired_sum is not None and gesture["other"] != gesture["target"]:
                page.click("#refUndo")
                if abs(float(page.input_value(f'[data-parameter="{key}"]'))-gesture["other"]) > .001:
                    raise AssertionError("Undo failed to restore the prior solution")
            page.click("#flexRestore")
            frame(page)
        if errors:
            raise AssertionError(errors)
        run = subprocess.run(["node", str(Path(__file__).with_name("family_preview.js")),
                              str(viewer), str(folder), tmp], stdout=subprocess.PIPE)
        report = json.loads(run.stdout)
        report["gestures"] = gestures
        print(json.dumps(report, indent=2))
        run.check_returncode()
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.environ.get("PLAYWRIGHT_CHANNEL"),
                                     args=["--enable-unsafe-swiftshader"])
        check(browser, Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(),
              "--prefer-linked" in sys.argv[3:],
              next((float(s.split("=")[1]) for s in sys.argv[3:] if s.startswith("--paired-sum=")), None))
        browser.close()
