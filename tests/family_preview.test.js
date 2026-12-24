const {readFileSync}=require("node:fs");
const path=require("node:path"),vm=require("node:vm");
const test=require("node:test");
const assert=require("node:assert/strict");
const engine=readFileSync(path.join(__dirname,"../revit_records/reports/templates/family_preview.js"),"utf8");
const create=vm.runInNewContext(engine+"\ncreateFamilyPreview");
const length=(id,a,b)=>({id,links:[],values:[{type:"A",value_mm:a},{type:"B",value_mm:b}]});
const box=[[0,0,0],[0,2,0],[2,2,0],[2,0,0],[0,0,6],[0,2,6],[2,2,6],[2,0,6]];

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
