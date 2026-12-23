importScripts("pyodide.js");
self.onmessage = async ({data:file}) => {
  const status = message => postMessage({message});
  try {
    status("Loading the reader…");
    const [py, bundle] = await Promise.all([
      loadPyodide({indexURL:new URL(".",location.href).href}),
      fetch("reader.zip").then(r=>r.arrayBuffer())
    ]);
    py.unpackArchive(bundle,"zip");
    const suffix = file.name.toLowerCase().endsWith(".rfa") ? ".rfa" : ".rvt";
    py.FS.writeFile("input"+suffix,new Uint8Array(await file.arrayBuffer()),{canOwn:true});
    py.globals.set("suffix",suffix);
    py.globals.set("filename",file.name);
    status("Reading geometry and parameters…");
    py.runPython(`
from pathlib import Path
from reader import run
run(Path("input"+suffix), Path("report"), filename)
`);
    status("Preparing the 3D view…");
    const page = py.FS.readFile("report/webgl.html");
    postMessage({page},[page.buffer]);
  } catch(e) {
    console.error(e);
    postMessage({error:"Could not read the file. Check its version or try the desktop reader for larger models."});
  }
};
