importScripts("pyodide.js");
self.onmessage = async ({data:{file,reference,permissions=[]}}) => {
  const status = message => postMessage({message});
  try {
    status("Loading the reader…");
    const [py, bundle] = await Promise.all([
      loadPyodide({indexURL:new URL(".",location.href).href}),
      fetch("reader.zip",{cache:"no-cache"}).then(r=>r.arrayBuffer())
    ]);
    py.unpackArchive(bundle,"zip");
    const suffix = file.name.toLowerCase().endsWith(".rfa") ? ".rfa" : ".rvt";
    py.FS.writeFile("input"+suffix,new Uint8Array(await file.arrayBuffer()),{canOwn:true});
    for(const entry of permissions){
      if(!/^(users|worksetperms)\.dat$/i.test(entry.name))throw Error("Unexpected permission file");
      py.FS.writeFile(entry.name.toLowerCase(),new Uint8Array(await entry.arrayBuffer()));
    }
    py.globals.set("suffix",suffix);
    py.globals.set("filename",file.name);
    status("Reading geometry and parameters…");
    py.runPython(`
from pathlib import Path
from reader import run
run(Path("input"+suffix), Path("report"), filename, backup=Path(".") if Path("users.dat").exists() else None)
`);
    if(reference){
      status("Checking steel reference IDs…");
      py.FS.writeFile("reference.jsonl",new Uint8Array(await reference.arrayBuffer()),{canOwn:true});
      try{
        py.runPython("from revit_records.reports.steel import attach\nattach(Path('report/webgl.html'),Path('reference.jsonl'))");
      }catch{
        postMessage({error:"No matching steel geometry. Use the Fine view JSONL from this model, or open the model alone."});
        return;
      }
    }
    status("Preparing the 3D view…");
    const page = py.FS.readFile("report/webgl.html");
    const details=py.FS.analyzePath("report/drafting.html").exists ? py.FS.readFile("report/drafting.html") : null;
    postMessage({page,details},details?[page.buffer,details.buffer]:[page.buffer]);
  } catch(e) {
    console.error(e);
    if(permissions.length){
      postMessage({error:"Could not load the model with these permissions. Use a matching single-user backup or open the RVT alone."});
      return;
    }
    postMessage({error:"Could not read the file. Check its version or try the desktop reader for larger models."});
  }
};
