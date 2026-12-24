// Compare the exact browser solver with independent Revit WriteProbe snapshots.
// node tools/validation/family_preview.js report/webgl.html reference-folder
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const [page,folder]=process.argv.slice(2);
const source=fs.readFileSync(page,"utf8");
const payload=name=>JSON.parse(source.split('id="'+name+'">')[1].split('</script>')[0]);
const lines=file=>fs.readFileSync(path.join(folder,file),"utf8").replace(/^\uFEFF/,"").trim().split(/\r?\n/).map(x=>JSON.parse(x));
const scene=payload("scene"),family=payload("info").family;
const script=fs.readFileSync(path.resolve(__dirname,"../../revit_records/reports/templates/family_preview.js"),"utf8");
if(!source.replaceAll("\r\n","\n").includes(script.replaceAll("\r\n","\n")))throw Error("Rebuild the viewer with the current preview engine");
const create=vm.runInNewContext(script+"\ncreateFamilyPreview");
const engine=create(family,scene);
if(!engine)throw Error("No recognized links");
function measure(points,faces){
 const lo=[Infinity,Infinity,Infinity],hi=[-Infinity,-Infinity,-Infinity];
 for(const p of points)for(let j=0;j<3;j++){lo[j]=Math.min(lo[j],p[j]);hi[j]=Math.max(hi[j],p[j])}
 let area=0;
 for(const f of faces)for(let i=2;i<f.length;i++){
  const a=points[f[0]],b=points[f[i-1]],c=points[f[i]];
  const x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2],u=c[0]-a[0],v=c[1]-a[1],w=c[2]-a[2];
  area+=Math.hypot(y*w-z*v,z*u-x*w,x*v-y*u)/2;
 }
 return {bounds:[...lo,...hi],area};
}

function reference(item) {
  const mesh=item.geometry.filter(p=>p.indices?.length);
  if(!mesh.length)return;
  const results=mesh.map(p=>measure(p.vertices_mm,p.indices));
  const bounds=Array.from({length:6},(_,j)=>results.reduce(
    (v,r)=>(j<3?Math.min:Math.max)(v,r.bounds[j]),j<3?Infinity:-Infinity));
  return {bounds,area:results.reduce((a,r)=>a+r.area,0)};
}
const stats={types:0,edits:0,states_matched:0,objects:0,matched:0,missing:0,extra:0,
             visibility:0,visibility_matched:0,max_bounds_mm:0,max_area_error:0};
const issues=[];
for(const state of lines("states.jsonl")){
  if(state.error){issues.push({type:state.type,error:"C# snapshot unavailable"});continue}
  const before=issues.length;
  stats[Object.keys(state.edits_mm).length?"edits":"types"]++;
  let preview;
  try{preview=engine.solve(state.type,state.edits_mm)}
  catch(e){issues.push({state:state.path,error:e.message});continue}
  const ids=new Set();
  const unused=new Set(preview.copies);
  for(const sample of lines(state.path)){
    const id=sample.id,item=sample.data;
    if(sample.error||item?.errors?.some(x=>x.startsWith("geometry ")))issues.push({state:state.path,id,error:"C# geometry error"});
    if(!item)continue;
    const target=reference(item);
    if(!target)continue;
    ids.add(id);stats.objects++;
    let part=preview.parts.get(id),geometry=scene.meshes[id];
    if(!geometry&&item.location?.origin){
      // Revit allocates new IDs during regeneration. Pair generated members
      // by the original symbol and world placement, once per member.
      const candidates=[...unused].filter(copy=>
        scene.candidates.find(r=>r.id===copy.source)?.type_id===item.type_id&&
        copy.origin.every((v,j)=>Math.abs(v-item.location.origin[j])<.001));
      if(candidates.length===1){
        part=candidates[0];geometry=[part.points,part.faces];unused.delete(part)
      }
    }
    if(!geometry){stats.missing++;issues.push({state:state.path,id,error:"Missing geometry"});continue}
    const actual=measure(part?.points||geometry[0],part?.faces||geometry[1]);
    const mm=Math.max(...actual.bounds.map((v,j)=>Math.abs(v-target.bounds[j])));
    const error=Math.abs(actual.area/target.area-1);
    stats.max_bounds_mm=Math.max(stats.max_bounds_mm,mm);
    stats.max_area_error=Math.max(stats.max_area_error,error);
    if(mm<.1&&error<=.01)stats.matched++;
    else issues.push({state:state.path,id,mm,error});
    // The exported flag is local to this instance. A hidden parent's
    // inherited suppression is applied separately by the renderer.
    const flag=item.parameters.find(p=>p.id===-1006205)?.value;
    if(flag===0||flag===1){
      stats.visibility++;
      const saved=scene.candidates.find(r=>r.id===id)?.builtin_parameters?.find(p=>p.id===-1006205)?.value;
      const hidden=part?.ownHidden??(Number(saved)===0);
      if(hidden===(flag===0))stats.visibility_matched++;
      else issues.push({state:state.path,id,error:"Visibility mismatch"})
    }
  }
  for(const copy of unused){
    stats.extra++;issues.push({state:state.path,id:copy.source,error:"Extra array member"})
  }
  for(const r of scene.candidates){
    if(["FamilyInstance","Extrusion"].includes(r.kind)&&!r.construction_operand&&scene.meshes[r.id]&&!ids.has(r.id)){
      stats.extra++;issues.push({state:state.path,id:r.id,error:"Extra geometry"})
    }
  }
  if(issues.length===before)stats.states_matched++;
}
console.log(JSON.stringify({stats,issues},null,2));
if(issues.length)process.exitCode=1;
