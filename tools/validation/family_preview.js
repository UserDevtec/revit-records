// Compare the exact browser solver with independent Revit WriteProbe snapshots.
// node tools/validation/family_preview.js report/webgl.html reference-folder
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const [page,folder,browserSnapshots]=process.argv.slice(2);
const source=fs.readFileSync(page,"utf8");
const payload=name=>JSON.parse(source.split('id="'+name+'">')[1].split('</script>')[0]);
const lines=file=>fs.readFileSync(path.join(folder,file),"utf8").replace(/^\uFEFF/,"").trim().split(/\r?\n/).filter(Boolean).map(x=>JSON.parse(x));
const scene=payload("scene"),family=payload("info").family;
const script=fs.readFileSync(path.resolve(__dirname,"../../revit_records/reports/templates/family_preview.js"),"utf8");
if(!source.replaceAll("\r\n","\n").includes(script.replaceAll("\r\n","\n")))throw Error("Rebuild the viewer with the current preview engine");
const create=vm.runInNewContext(script+"\ncreateFamilyPreview");
const engine=create(family,scene);
const operands=new Set(scene.candidates.filter(r=>r.construction_operand).map(r=>r.id));
for(const cut of Object.values(family?.combinations||{}))
  for(const id of [cut.solid,...cut.cutters])operands.add(id);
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

// Independently trace the planar top cap of each tessellation. Interior
// triangulation edges cancel, leaving the outside boundary and each hole.
function boundaries(mesh,top) {
  const edges=new Map(),vertices=new Map(),adj=new Map();
  function key(p){
    const k=p.slice(0,2).map(x=>Math.round(x*1000)).join(",");
    vertices.set(k,p);
    return k;
  }
  for(const [pts,faces] of mesh)for(const face of faces){
    const points=face.map(i=>pts[i]);
    if(!points.every(p=>Math.abs(p[2]-top)<.0005))continue;
    const loop=points.map(key);
    loop.forEach((a,i)=>{
      const b=loop[(i+1)%loop.length];
      if(a===b)return;
      const id=[a,b].sort().join("/");
      if(!edges.delete(id))edges.set(id,[a,b]);
    });
  }
  for(const [a,b] of edges.values()){
    for(const k of [a,b])if(!adj.has(k))adj.set(k,[]);
    adj.get(a).push(b);adj.get(b).push(a);
  }
  const rings=[];
  while(adj.size){
    const pending=[adj.keys().next().value],points=[];
    while(pending.length){
      const k=pending.pop();
      if(!adj.has(k))continue;
      if(adj.get(k).length!==2)throw Error("Non-manifold cap");
      points.push(vertices.get(k));pending.push(...adj.get(k));adj.delete(k);
    }
    rings.push(measure(points,[]).bounds);
  }
  return rings.sort((a,b)=>(b[3]-b[0])-(a[3]-a[0])).slice(1);
}
function compareCaps(actual,expected){
  if(actual.length!==expected.length)return false;
  const rest=actual.slice();
  for(const ring of expected){
    const i=rest.findIndex(a=>[0,1,3,4].every(j=>Math.abs(a[j]-ring[j])<.1));
    if(i===-1)return false;
    rest.splice(i,1);
  }
  return true;
}
function reference(item) {
  if(item.metrics)return item.metrics;
  const mesh=item.geometry.filter(p=>p.indices?.length);
  if(!mesh.length)return;
  const results=mesh.map(p=>measure(p.vertices_mm,p.indices));
  const bounds=Array.from({length:6},(_,j)=>results.reduce(
    (v,r)=>(j<3?Math.min:Math.max)(v,r.bounds[j]),j<3?Infinity:-Infinity));
  return {bounds,area:results.reduce((a,r)=>a+r.area,0)};
}
const stats={types:0,edits:0,states_matched:0,objects:0,matched:0,missing:0,extra:0,
             caps:0,caps_matched:0,holes:0,
             visibility:0,visibility_matched:0,max_bounds_mm:0,max_area_error:0};
const issues=[];
const datumStats={states:0,planes:0,lines:0,dimensions:0,moved:0,matched:0,moved_matched:0,failures:[]};
const formulaStats={checked:0,matched:0,failures:[]};
function checkDatums(state,preview){
  datumStats.states++;
  const native=JSON.parse(fs.readFileSync(path.join(folder,state.datums),"utf8").replace(/^\uFEFF/,""));
  // Compare regenerated readouts as well as labelled dimensions. Revit
  // exports raw doubles in feet and radians, whereas the viewer uses mm.
  for(const param of native.parameters||[]){
    if(!param.formula)continue;
    const value=param.values.find(v=>v.type===state.type)?.value;
    if(!Number.isFinite(value))continue;
    const mm=param.data_type?.startsWith("autodesk.spec.aec:length-");
    const actual=preview.values?.get(param.id),expected=mm?value*304.8:value;
    formulaStats.checked++;
    if(Math.abs(actual-expected)<(mm ? .01:.00001))formulaStats.matched++;
    else formulaStats.failures.push({state:state.path,id:param.id,expected,actual});
  }
  for(const kind of ["planes","lines","dimensions"]){
    const stored=new Map(family[kind].map(r=>[r.id,r]));
    for(const target of native[kind]){
      const id=target.id,r=stored.get(id);
      let actual,expected,saved;
      if(kind==="dimensions"){
        const key=r?.builtin_label_id??r?.label_id;
        if(target.value==null)continue;
        if(key===-1||key==null){
          if(target.label_id>0)datumStats.failures.push({state:state.path,kind,id,error:"Missing dimension label"});
          continue;
        }
        const unit=r.kind==="Angular"?1:304.8;
        expected=[target.value*unit];saved=[r.value*unit];
        actual=[preview.values?.get(key)??NaN];
        if(r.kind==="Linear"&&r.references?.length===2){
          const [a,b]=r.references;
          const p=preview.traces?.get(a)?.[0],q=preview.traces?.get(b)?.[0],n=engine?.normals.get(a);
          if(p&&q&&n){
            actual.push(Math.abs(n.reduce((sum,x,j)=>sum+x*(p[j]-q[j]),0)));
            expected.push(expected[0]);saved.push(saved[0]);
          }
        }
      }else{
        expected=[...target.start,...target.end];
        saved=r?[...r.start,...r.end]:[];
        actual=preview.traces?.get(id)?.flat()??[];
      }
      const distance=pts=>Math.max(...expected.map((x,j)=>Math.abs(x-pts[j])));
      const moved=distance(saved)>.005;
      const error=distance(actual);
      datumStats[kind]++;
      if(moved)datumStats.moved++;
      if(error<(r?.kind==="Angular" ? .00001 : .01)){
        datumStats.matched++;
        if(moved)datumStats.moved_matched++;
      }else datumStats.failures.push({state:state.path,kind,id,error});
    }
  }
}
const states=lines("states.jsonl");
if(!states.length)issues.push({error:"No reference states"});
for(const [index,state] of states.entries()){
  if(state.error){issues.push({type:state.type,error:"C# snapshot unavailable"});continue}
  const before=issues.length;
  stats[Object.keys(state.edits_mm).length?"edits":"types"]++;
  let preview;
  try{
    if(browserSnapshots){
      preview=JSON.parse(fs.readFileSync(path.join(browserSnapshots,index+".json"),"utf8"));
      for(const field of ["parts","traces","values"])preview[field]=new Map(preview[field]);
    }else preview=engine?engine.solve(state.type,state.edits_mm):{parts:new Map(),copies:[]};
  }
  catch(e){issues.push({state:state.path,error:e.message});continue}
  const ids=new Set();
  if(state.datums){
    const n=datumStats.failures.length,beforeFormulas=formulaStats.failures.length;
    checkDatums(state,preview);
    if(beforeFormulas!==formulaStats.failures.length)issues.push({state:state.path,error:"Formula mismatch"});
    if(n!==datumStats.failures.length)issues.push({state:state.path,error:"Reference mismatch"});
  }
  const unused=new Set(preview.copies);
  for(const sample of lines(state.path)){
    const id=sample.id,item=sample.data;
    if(sample.error||item?.errors?.some(x=>x.startsWith("geometry ")))issues.push({state:state.path,id,error:"C# geometry error"});
    if(!item||item.is_void||operands.has(id))continue;
    const target=reference(item);
    if(!target)continue;
    ids.add(id);stats.objects++;
    let part=preview.parts.get(id),geometry=scene.meshes[id];
    if(!geometry&&item.location?.origin){
      // Revit allocates new IDs during regeneration. Pair generated members
      // by the original symbol and world placement, once per member.
      const candidates=[...unused].filter(copy=>
        (copy.type_id??scene.candidates.find(r=>r.id===copy.source)?.type_id)===item.type_id&&
        copy.origin.every((v,j)=>Math.abs(v-item.location.origin[j])<.001));
      if(candidates.length===1){
        part=candidates[0];geometry=[part.points,part.faces];unused.delete(part)
      }
    }
    if(!geometry||part?.suppressed){stats.missing++;issues.push({state:state.path,id,error:"Missing geometry"});continue}
    const actual=measure(part?.points||geometry[0],part?.faces||geometry[1]);
    if(part?.contours&&item.geometry.length){
      stats.caps++;
      try{
        const axis=part.axis??2;
        const orient=pts=>axis===2?pts:pts.map(([x,y,z])=>axis===0?[y,z,x]:[x,z,y]);
        const rings=boundaries(item.geometry.filter(g=>g.indices?.length).map(g=>[orient(g.vertices_mm),g.indices]),target.bounds[3+axis]);
        stats.holes+=rings.length;
        const output=boundaries([[orient(part.points),part.faces]],actual.bounds[3+axis]);
        if(compareCaps(output,rings))stats.caps_matched++;
        else issues.push({state:state.path,id,error:"Opening mismatch",expected:rings,actual:output});
      }catch(e){issues.push({state:state.path,id,error:e.message})}
    }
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
    if(preview.parts.get(r.id)?.suppressed)continue;
    if(["FamilyInstance","Extrusion","GeomCombination"].includes(r.kind)&&!operands.has(r.id)&&scene.meshes[r.id]&&!ids.has(r.id)){
      stats.extra++;issues.push({state:state.path,id:r.id,error:"Extra geometry"})
    }
  }
  if(!ids.size)issues.push({state:state.path,error:"No measurable objects"});
  if(issues.length===before)stats.states_matched++;
}
console.log(JSON.stringify({stats,issues,datumStats,formulaStats,controls:engine?[...engine.controls]:[],mode:engine?"interactive":"static"},null,2));
if(issues.length||datumStats.failures.length)process.exitCode=1;
