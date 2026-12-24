const {readFileSync}=require("node:fs");
const path=require("node:path"),vm=require("node:vm");
const test=require("node:test");
const assert=require("node:assert/strict");
const engine=readFileSync(path.join(__dirname,"../revit_records/reports/templates/family_preview.js"),"utf8");
const create=vm.runInNewContext(engine+"\ncreateFamilyPreview");
const viewer=readFileSync(path.join(__dirname,"../revit_records/reports/templates/webgl.html"),"utf8");
const patch=vm.runInNewContext(viewer.slice(viewer.indexOf("function planePatch("),
  viewer.indexOf("const planeVAO="))+"\nplanePatch");

test("plane patches respect the trace, oblique cut and moved offset",()=>{
  const box=[[-10,-10,-10],[10,10,10]];
  for(const z of [0,5]){
    const face=patch([20,2,z],[30,2,z],[4,1,1],box);
    for(const [x,y,h] of face.corners){
      assert.ok(Math.abs((h-z)-(y-2))<1e-8);
      assert.ok(Math.abs(x)>10);
    }
    assert.ok(Math.abs(Math.abs(face.at)-Math.abs(z-2)/Math.sqrt(2))<1e-8);
  }
  const full=patch([20,2,0],[30,2,0],[0,0,1],box,true);
  assert.deepEqual(Array.from(full.corners,p=>p[0]),[20,30,30,20]);
  assert.equal(patch([0,0,0],[0,0,0],[0,1,0],box),undefined);
  assert.equal(patch([0,0,0],[0,1,0],[0,2,0],box),undefined);
});
const length=(id,a,b)=>({id,links:[],values:[{type:"A",value_mm:a},{type:"B",value_mm:b}]});
const projectDrag=vm.runInNewContext(viewer.slice(viewer.indexOf("function referenceProjection("),
  viewer.indexOf("let referenceEdit="))+"\nreferenceProjection");

test("drag projection removes camera tilt and rejects an edge-on rotation",()=>{
  const project=([x,y,z])=>[200+2*x+y,150+x-y-z];
  const linear=projectDrag({motion:[-.5,0,0]},project);
  assert.equal(linear.change(-23,-11.5),23);
  const angle={mid:[4,0,0],sign:-1};
  const turn=projectDrag(angle,project,[4,10,0]);
  assert.equal(turn.change(10,20),90);
  assert.equal(projectDrag(angle,([x,y,z])=>[x,z],[4,10,0]),undefined);
  assert.equal(projectDrag({motion:[0,0,1]},([x,y])=>[x,y]),undefined);
});

test("the same outer hole plane can move through pitch or diameter without guessing",()=>{
  const pitch=length(1,260,350),diameter=length(2,42,48),outside=length(3,302,398);
  Object.assign(outside,{inputs:[1,2],calculation:[["ref",1],["ref",2],["+",2]]});
  const f={parameters:[pitch,diameter,outside],planes:[-151,151].map((x,i)=>({
    id:10+i,start:[x,0,0],end:[x,1,0],cut_vector:[0,0,1]})),
    dimensions:[{id:20,kind:"Linear",references:[10,11],label_id:3,value_mm:302}]};
  const scene={candidates:[],meshes:{}},solver=create(f,scene);
  assert.equal(solver.referenceDrivers().size,0);
  const options=solver.referenceOptions();
  assert.deepEqual(Array.from(options.get("11:-1"),d=>[d.key,d.motion[0]]),[[1,.5],[2,.5]]);
  const a=solver.solve("A",{1:270}),b=solver.solve("A",{2:52});
  assert.equal(a.values.get(2),42);
  assert.equal(b.values.get(1),260);
  for(const s of [a,b]){
    assert.equal(s.traces.get(10)[0][0],-156);
    assert.equal(s.traces.get(11)[0][0],156);
  }
  outside.calculation[2]=["*",2];
  assert.equal(create(f,scene).referenceOptions().size,0);
});

test("a line endpoint locked to three planes offers three independent directions",()=>{
  const planes=[],dimensions=[],parameters=[];
  for(let j=0;j<3;j++){
    const pair=[10+2*j,11+2*j],offset=20+j*10;
    for(let i=0;i<2;i++){
      const start=[0,0,0],cut_vector=[0,0,0];
      start[j]=i*offset;
      const end=start.slice();end[(j+1)%3]=10;cut_vector[(j+2)%3]=1;
      planes.push({id:pair[i],start,end,cut_vector});
    }
    parameters.push(length(1+j,offset,offset+5));
    dimensions.push({id:20+j,kind:"Linear",references:pair,label_id:1+j,value_mm:offset},
      {id:30+j,kind:"Constraint",references:[pair[1],40],locked:true});
  }
  const lines=[{id:40,start:[0,30,40],end:[20,30,40]}];
  const solver=create({planes,lines,dimensions,parameters},{candidates:[],meshes:{}});
  assert.deepEqual(Array.from(solver.referenceOptions().get("40:1"),d=>d.key),[1,2,3]);
  assert.deepEqual(Array.from(solver.referenceOptions().get("40:0"),d=>d.key),[2,3]);
  const moved=solver.solve("B",{3:55}).traces.get(40);
  assert.deepEqual([...moved[0]],[0,35,55]);
  assert.deepEqual([...moved[1]],[25,35,55]);
});

test("paired offsets share one editable diameter with a bounded working range",()=>{
  const diameter=length(1,100,150),effective=length(2,100,150),half=length(3,50,75);
  Object.assign(effective,{inputs:[1],calculation:[["ref",1],["number",100],["<",2],["number",100],
    ["ref",1],["number",160],[">",2],["number",160],["ref",1],["if",3],["if",3]]});
  Object.assign(half,{inputs:[2],calculation:[["ref",2],["number",2],["/",2]]});
  const f={parameters:[diameter,effective,half],planes:[0,-50,50].map((x,i)=>({
    id:10+i,start:[x,0,0],end:[x,10,0],cut_vector:[0,0,1]})),
    dimensions:[11,12].map(id=>({id:id+10,kind:"Linear",references:[10,id],label_id:3,value_mm:50}))};
  const solver=create(f,{candidates:[],meshes:{}});
  const drivers=solver.referenceDrivers();
  assert.equal(drivers.has("10:-1"),false);
  assert.equal(drivers.get("11:-1").key,1);
  assert.deepEqual([...drivers.get("11:-1").range],[100,160]);
  assert.equal(drivers.get("11:-1").motion[0],-.5);
  assert.equal(drivers.get("12:-1").motion[0],.5);
  const moved=solver.solve("A",{1:154});
  assert.equal(moved.traces.get(11)[0][0],-77);
  assert.equal(moved.traces.get(12)[0][0],77);
  half.inputs.push(1);
  assert.equal(create(f,{candidates:[],meshes:{}}).referenceDrivers().size,0);
});
test("a diagonal projects to a locked rail endpoint and either input can be recovered",()=>{
  const lengthParam=length(-1001306,400,300);
  Object.assign(lengthParam,{inputs:[1,2],formula:"sqrt(D^2-H^2)",calculation:[
    ["ref",1],["number",2],["^",2],["ref",2],["number",2],["^",2],["-",2],["sqrt",1]]});
  const f={parameters:[length(1,500,500),length(2,300,400)],builtin_controls:[lengthParam],
    planes:[0,400].map((x,i)=>({id:10+i,start:[x,0,0],end:[x,10,0],cut_vector:[0,0,1]})),
    lines:[{id:12,start:[0,0,0],end:[400,0,0]}],
    dimensions:[{id:20,kind:"Linear",references:[10,11],builtin_label_id:-1001306,value_mm:400},
      {kind:"Constraint",references:[11,12],locked:true}]};
  const solver=create(f,{candidates:[],meshes:{}});
  const [diagonal,rise]=solver.referenceOptions().get("12:1");
  const input=(driver,mm)=>driver.invert(mm/driver.motion[0]);
  assert.ok(Math.abs(input(diagonal,120)-Math.hypot(520,300))<.0001);
  assert.ok(Math.abs(input(rise,-100)-400)<.0001);
  assert.throws(()=>input(rise,110),/continuous/);
  assert.throws(()=>solver.solve("A",{1:299}),/domain/);
  const updated=solver.solve("A",{2:400});
  const next=solver.referenceOptions(updated.values).get("11:-1")[0];
  assert.ok(Math.abs(input(next,100)-Math.hypot(400,400))<.0001);
  assert.equal(updated.traces.get(12)[1][0],300);
});

test("oblique endpoint locks hold in both orders and reject conflicting planes",()=>{
  const planes=[0,20].map((x,i)=>({id:10+i,start:[x,0,0],end:[x,5,0],cut_vector:[0,0,1]}));
  planes.push({id:12,start:[0,20,0],end:[20,0,0],cut_vector:[0,0,1]});
  const f={planes,parameters:[length(1,20,35)],lines:[{id:14,start:[0,0,0],end:[20,0,0]}],
    dimensions:[{kind:"Linear",references:[10,11],label_id:1,value_mm:20},
      ...[11,12].map(id=>({kind:"Constraint",references:[id,14],locked:true}))]};
  const solve=()=>create(f,{candidates:[],meshes:{}}).solve("B").traces.get(14)[1];
  for(let i=0;i<2;i++){
    const [x,y]=solve();
    assert.ok(Math.abs(x-35)<1e-8&&Math.abs(y+15)<1e-8);
    f.dimensions.reverse();
  }
  planes.push({...planes[1],id:15});
  f.dimensions.push({kind:"Constraint",references:[15,14],locked:true});
  assert.throws(solve,/Incompatible endpoint/);
});

test("a trig-driven plane converts drag travel to degrees on its local branch",()=>{
  const angle={id:1,links:[],values:[{type:"A",value:Math.PI/6,degrees:30}]};
  const projected={id:2,links:[],values:[{type:"A",value_mm:50}],inputs:[1],
    calculation:[["ref",1],["sin",1],["number",100],["*",2]]};
  const solver=create({parameters:[angle,projected],planes:[0,50].map((x,i)=>({
    id:10+i,start:[x,0,0],end:[x,1,0],cut_vector:[0,0,1]})),
    dimensions:[{kind:"Linear",references:[10,11],label_id:2,value_mm:50}]},
    {candidates:[],meshes:{}});
  const driver=solver.referenceDrivers().get("11:-1");
  assert.ok(driver.angular);
  assert.deepEqual([...driver.solutions()].map(x=>Math.round(x)),[30,150]);
  const atZero=solver.referenceDrivers(solver.solve("A",{1:0}).values).get("11:-1");
  assert.deepEqual([...atZero.solutions()].map(x=>Math.round(x)),[0,180]);
  assert.ok(Math.abs(driver.invert((Math.sqrt(7500)-50)/driver.motion[0])-60)<.0001);
  assert.throws(()=>driver.invert(60/driver.motion[0]),/continuous/);
});

test("a coupled chain honours its anchored side and rejects a conflicting loop",()=>{
  // The outer pair happens to be symmetric in the saved state. An anchored
  // span on the left fixes which side can actually move.
  const f={parameters:[length(1,100,125),length(2,50,50),length(3,50,75)],
    planes:[-50,0,50].map((x,i)=>({id:i+10,start:[x,0,0],end:[x,1,0],cut_vector:[0,0,1]})),
    dimensions:[[10,12,100],[10,11,50],[11,12,50]].map(([a,b,value_mm],i)=>({
      id:40+i,kind:"Linear",references:[a,b],value_mm,label_id:i+1}))};
  for(let k=0;k<2;k++){
    const engine=create(f,{candidates:[],meshes:{}});
    const v=engine.solve("B");
    assert.equal(v.traces.get(10)[0][0],-50);
    assert.equal(v.traces.get(12)[0][0],75);
    assert.throws(()=>engine.solve("A",{3:80}),/Conflicting/);
    f.dimensions.reverse();
  }
});

test("two travel values hold a rail endpoint while a coupled dimension moves",()=>{
  const travel=length(1,80,120);
  const reach=Object.assign(length(2,104,104),{inputs:[1],calculation:[
    ["ref",1],["number",100],["-",2],["number",2],["^",2],
    ["number",100],["/",2],["number",100],["+",2]]});
  const seat=Object.assign(length(3,40,60),{inputs:[1],calculation:[
    ["ref",1],["number",2],["/",2]]});
  const f={parameters:[travel,reach,seat],
    planes:[0,104,40].map((x,i)=>({id:i+10,start:[x,0,0],end:[x,1,0],cut_vector:[0,0,1]})),
    lines:[{id:15,start:[0,0,0],end:[104,0,0]}],
    dimensions:[{kind:"Constraint",locked:true,references:[11,15]},
      ...[104,40].map((value_mm,i)=>({id:40+i,kind:"Linear",references:[10,11+i],value_mm,label_id:2+i}))]};
  const engine=create(f,{candidates:[],meshes:{}});
  const solutions=engine.referenceDrivers().get("15:1").solutions();
  assert.deepEqual([...solutions],[80,120]);
  const second=engine.solve("A",{1:solutions[1]});
  assert.equal(second.traces.get(15)[1][0],104);
  assert.equal(second.traces.get(12)[0][0],60);
  const turn=engine.solve("A",{1:100});
  const grip=engine.referenceDrivers(turn.values).get("15:1");
  assert.deepEqual([...grip.solutions()],[100]);
  assert.ok(Math.abs(grip.invert(4/grip.motion[0])-120)<1e-4);
  // A second lock moves the endpoint in y. Equal x is no longer enough.
  f.planes.push({id:16,start:[0,0,0],end:[30,0,0],cut_vector:[0,0,1]},
    {id:17,start:[0,40,0],end:[30,40,0],cut_vector:[0,0,1]});
  f.lines[0].end[1]=40;
  f.dimensions.push({kind:"Linear",references:[16,17],label_id:3,value_mm:40},
                    {kind:"Constraint",locked:true,references:[15,17]});
  const locked=create(f,{candidates:[],meshes:{}});
  assert.deepEqual([...locked.referenceDrivers().get("15:1").solutions()],[80]);
});

const box=[[0,0,0],[0,2,0],[2,2,0],[2,0,0],[0,0,6],[0,2,6],[2,2,6],[2,0,6]];

test("nested symbol selection composes placements and preserves shared children",()=>{
  const basis=[[1,0,0],[0,1,0],[0,0,1]],mesh=[box,[[0,1,2]]];
  const selector={id:1,storage:"ElementId",links:[],values:[{type:"A",value:10},{type:"B",value:11}]};
  const visible={id:2,storage:"Integer",links:[{owner:5,id:-1006205}],
    values:["A","B"].map(type=>({type,value:1,boolean:true}))};
  const row={kind:"FamilyInstance",id:5,type_id:10,origin_mm:[2,0,1],basis_rows:basis};
  const scene={candidates:[row,{...row,id:6,parent:5,type_id:20}],meshes:{5:mesh,6:mesh}};
  const child={id:12,basis:[[0,-1,0],[1,0,0],[0,0,1]],origin:[10,5,0],
    children:[{id:13,basis,origin:[2,3,4]}]};
  const solver=create({parameters:[selector,visible],planes:[],dimensions:[],type_selectors:{5:1},
    line_symbols:{10:mesh,11:[[],[]]},symbol_children:{11:[child]},
    child_symbols:{12:{mesh},13:{mesh}}},scene);
  const b=solver.solve("B");
  assert.ok(b.parts.get(5).suppressed);
  assert.equal(b.parts.get(6).hidden,false);
  assert.deepEqual([...b.copies[1].origin],[9,7,5]);
  assert.equal(b.copies[1].type_id,13);
  const off=solver.solve("B",{2:0});
  assert.ok(off.parts.get(6).hidden&&off.copies.every(c=>c.hidden));
  assert.equal(solver.solve("A").copies.length,0);
});

test("type and formula changes always start from the original mesh",()=>{
  const width=length(1,3,7),height=length(2,6,14);
  Object.assign(height,{formula:"Width * 2",inputs:[1],calculation:[["ref",1],["number",2],["*",2]],
                        links:[{owner:9,id:-1001801}]});
  const scene={candidates:[{id:9,kind:"Extrusion",start_offset_mm:0,end_offset_mm:6}],meshes:{9:[box,[]]}};
  const solver=create({parameters:[width,height],planes:[]},scene);
  assert.equal(solver.initial,"A");
  assert.equal(solver.solve("B").parts.get(9).points[4][2],14);
  assert.equal(solver.solve("B",{1:8.5}).parts.get(9).points[4][2],17);
  assert.throws(()=>solver.solve("A",{2:4}),/Invalid/);
  assert.throws(()=>solver.solve("A",{1:-2}),/end/);
  assert.equal(solver.solve("A").parts.get(9).points[4][2],6);
  assert.equal(box[4][2],6);
});

test("rebuild both contours of a perforated disc",()=>{
  const h=length(1,6,10),inside=length(2,3,4),outside=length(3,8,7);
  h.links=[{owner:9,id:-1001801}];
  const points=[];
  for(const z of [0,6])for(const r of [3,8])for(let i=0;i<24;i++){
    points.push([r*Math.cos(i*Math.PI/12),r*Math.sin(i*Math.PI/12),z])
  }
  const scene={candidates:[{id:9,kind:"Extrusion",start_offset_mm:0,end_offset_mm:6}],meshes:{9:[points,[]]}};
  const solver=create({parameters:[h,inside,outside],planes:[],
    dimensions:[{label_id:2,value_mm:3},{label_id:3,value_mm:8}]},scene);
  const part=solver.solve("B").parts.get(9);
  assert.equal(part.faces.length,96);
  assert.equal(part.points.length,96);
  for(const [i,[x,y,z]] of part.points.entries()){
    assert.ok(Math.abs(Math.hypot(x,y)-(i%2?4:7))<1e-8);
    assert.equal(z,i%4<2?0:10);
  }
  assert.throws(()=>solver.solve("B",{2:10}),/opening/);
});

test("a linear array uses the updated seed spacing and checks its count",()=>{
  const pitch=length(1,10,20),count={id:2,storage:"Integer",links:[],values:[{type:"A",value:2},{type:"B",value:3}]};
  const shown={id:3,links:[{owner:11,id:-1006205}],values:[{type:"A",value:1,boolean:true},{type:"B",value:1,boolean:true}]};
  const row=(id,z)=>({id,kind:"FamilyInstance",origin_mm:[0,0,z],type_id:90,basis_rows:[[1,0,0],[0,1,0],[0,0,1]]});
  const scene={candidates:[row(11,0),row(12,10)],meshes:{11:[box,[]],12:[box.map(([x,y,z])=>[x,y,z+10]),[]]}};
  const solver=create({parameters:[pitch,count,shown],planes:[0,10].map((z,i)=>({id:41+i,start:[0,0,z],end:[10,0,z]})),
    dimensions:[{label_id:1,value_mm:10,references:[41,42]},{locked:true,references:[12,42]}],
    linear_arrays:[{seeds:[11,12],count_id:2}]},scene);
  const state=solver.solve("B",{1:25});
  assert.equal(state.copies.length,1);
  assert.equal(state.copies[0].origin[2],50);
  assert.equal(state.copies[0].points[4][2],56);
  assert.throws(()=>solver.solve("B",{2:1e6}),/whole number/);
  assert.equal(solver.solve("A").copies.length,0);
});

test("switched cutters rebuild a closed mesh and honour the two spacing planes",()=>{
  const width=length(1,100,120),height=length(2,70,80),depth=length(3,10,20);
  const spacing=length(4,50,60),diameter=length(5,12,16);
  depth.links=[{owner:20,id:-1001801}];
  const toggle={id:6,storage:"Integer",values:[{type:"A",value:1,boolean:true},{type:"B",value:0,boolean:false}],
    links:[21,22].map(owner=>({owner,id:-1155218}))};
  const planes=[],dimensions=[];
  function span(j,id,value){
    for(const n of [-1,1]){
      const start=[-100,-100,0],end=[100,100,0];
      start[j]=end[j]=n*value/2;
      planes.push({id:planes.length+30,start,end});
    }
    dimensions.push({kind:"Linear",references:planes.slice(-2).map(p=>p.id),label_id:id,value_mm:value});
  }
  span(0,1,100);span(1,2,70);span(0,4,50);
  const outline=[[-50,-35],[50,-35],[50,35],[-50,35]];
  const sections={20:{curves:[],loops:[outline.map(at=>({at}))]}};
  for(const [id,x] of [[21,-25],[22,25]]){
    sections[id]={curves:[id+30],loops:[[-1,1].map(s=>({at:[x+s*6,0],radius:6,center:[x,0],sweep:Math.PI}))]};
    dimensions.push({kind:"Radial",label_id:5,references:[id+30],value_mm:12});
  }
  const f={parameters:[width,height,depth,spacing,diameter,toggle],planes,dimensions,sections,
    combinations:{10:{solid:20,cutters:[21,22]}}};
  const scene={candidates:[{id:10,kind:"GeomCombination"}],meshes:{10:[outline.flatMap(p=>[[...p,0],[...p,10]]),[]]}};
  const engine=create(f,scene);
  const part=engine.solve("A",{4:64,5:14}).parts.get(10);
  assert.equal(JSON.stringify(part.holes),"[[-32,0,7],[32,0,7]]");
  const edges=new Map();
  for(const face of part.faces)face.forEach((v,i)=>{
    const other=face[(i+1)%face.length],key=[v,other].sort().join("/");
    edges.set(key,(edges.get(key)||0)+1);
  });
  assert.ok([...edges.values()].every(n=>n===2));
  assert.equal(engine.solve("B").parts.get(10).holes.length,0);
  const cut=engine.solve("A",{4:94}).parts.get(10);
  assert.equal(cut.holes.length,0);
  assert.ok(cut.contours[0].some(([x,y])=>Math.abs(x-41)<.1&&Math.abs(y)<1));
  assert.throws(()=>engine.solve("A",{5:60}),/edge|Overlapping/);
  assert.throws(()=>engine.solve("A",{6:1.5}),/whole/);
  assert.equal(engine.solve("A").parts.get(10).holes.length,2);
  sections[21].span=[1,10];
  assert.equal(create(f,scene),null);
});

test("a host offset moves a nested cylinder and component visibility suppresses it",()=>{
  const host=length(1,-10,-20),depth=length(2,10,10);
  host.links=[{owner:30,id:-1001364}];
  depth.links=[{owner:30,id:50}];
  const toggle={id:3,storage:"Integer",links:[{owner:30,id:51}],
    values:[{type:"A",value:1,boolean:true},{type:"B",value:0,boolean:false}]};
  const pts=Array.from({length:24},(_,j)=>[Math.cos(j*Math.PI/6),Math.sin(j*Math.PI/6),j<12?-10:0]);
  const scene={candidates:[{id:30,kind:"FamilyInstance",origin_mm:[0,0,-10],basis_rows:[[1,0,0],[0,1,0],[0,0,1]],
    instance_parameters:[{id:50,value_mm:10},{id:51,group:"group:visibility-1.0",name:"Show part",value:1}]}],meshes:{30:[pts,[]]}};
  const engine=create({parameters:[host,depth,toggle],planes:[]},scene);
  assert.equal(engine.solve("B").parts.get(30).suppressed,true);
  assert.equal(engine.solve("A",{1:-26}).parts.get(30).points[0][2],-26);
});

test("the built-in length drives the locked line end and the next plane",()=>{
  const span=length(-1001306,100,170);
  const plane=(id,x)=>({id,start:[x,-10,0],end:[x,10,0],cut_vector:[0,0,1]});
  const f={parameters:[],builtin_controls:[span],planes:[plane(1,0),plane(2,100),plane(3,120)],
    lines:[{id:4,start:[0,0,0],end:[100,0,0]}],
    dimensions:[
      {id:5,kind:"Linear",references:[1,2],builtin_label_id:span.id,label_id:-1,value_mm:100},
      {id:6,kind:"Linear",references:[2,3],label_id:-1,value_mm:20,locked:true},
      {id:7,kind:"Constraint",references:[2,4],locked:true}]};
  const engine=create(f,{candidates:[],meshes:{}});
  assert.equal(engine.initial,"A");
  assert.equal(engine.referenceDrivers().get("4:1").key,-1001306);
  assert.equal(engine.referenceDrivers().has("4:0"),false);
  assert.equal(engine.solve("B").traces.get(4)[1][0],170);
  const edited=engine.solve("B",{"-1001306":235});
  assert.equal(edited.traces.get(3)[0][0],255);
  assert.equal(edited.traces.get(4)[0][0],0);
  assert.equal(f.lines[0].end[0],100);
});

test("the angular control rotates only the hosted instance and accepts degrees",()=>{
  const f={planes:[{id:1,start:[10,5,0],end:[10,-5,0],cut_vector:[0,0,1]}],
    lines:[{id:2,start:[10,-3,0],end:[10,3,0]}],line_hosts:{4:2},
    dimensions:[{id:3,kind:"Angular",references:[2,1],label_id:6,value:0}],
    parameters:[{id:6,links:[],values:[{type:"At rest",value:0,degrees:0},
      {type:"Turn",value:Math.PI/2,degrees:90}]}]};
  const scene={candidates:[4,5].map(id=>({id,kind:"FamilyInstance"})),meshes:{4:[[[10,2,0]],[]],5:[[[10,2,0]],[]]}};
  const engine=create(f,scene);
  const state=engine.solve("Turn");
  assert.equal(engine.referenceDrivers().get("2:0").sign,-1);
  assert.equal(engine.referenceDrivers().get("2:1").key,6);
  assert.equal(state.parts.has(5),false);
  assert.equal(state.parts.get(4).points[0][0],12);
  assert.equal(state.traces.get(2)[1][0],13);
  assert.equal(engine.solve("At rest",{6:270}).parts.get(4).points[0][0],8);
  assert.throws(()=>engine.solve("Turn",{6:360}),/angle/);
  assert.equal(engine.solve("At rest").parts.get(4).points[0][0],10);
});
