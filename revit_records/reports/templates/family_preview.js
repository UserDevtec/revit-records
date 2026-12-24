/* Evaluate only the numeric records emitted by the family decoder.
   Every solve starts at the saved mesh. No expression text is executed. */
function createFamilyPreview(f, scene) {
  if (!f?.parameters?.length) return null;
  const close = (x,y) => Math.abs(x-y) < 0.006;
  const rows = new Map(scene.candidates.map(r=>[r.id,r]));
  const params = new Map(f.parameters.map(p=>[p.id,p]));
  const types = [...new Set(f.parameters.flatMap(p=>p.values.map(v=>v.type)))];
  if (!types.length) return null;
  const table = new Map(types.map(t=>[t,new Map()]));
  const links = new Map(), planes = new Map(f.planes.map(p=>[p.id,p]));
  const dims = (f.dimensions||[]).filter(d=>params.has(d.label_id)&&d.value_mm!=null);
  for (const p of f.parameters) {
    for (const v of p.values) table.get(v.type).set(p.id,v.value_mm??v.value);
    for (const l of p.links) {
      if (!links.has(l.owner)) links.set(l.owner,new Map());
      links.get(l.owner).set(l.id,p.id);
    }
  }
  // Score only evidence found independently of the type table.
  const evidence = dims.map(d=>[d.label_id,d.value_mm]);
  for (const [id,map] of links) {
    const row=rows.get(id);
    if (!row) continue;
    for (const [key,pid] of map) {
      const current = key===-1001800?row.start_offset_mm:key===-1001801?row.end_offset_mm:
        row.instance_parameters?.find(p=>p.id===key)?.value_mm;
      if (current!=null) evidence.push([pid,current]);
    }
  }
  for (const [id,key] of Object.entries(f.type_selectors||{})) {
    const row=rows.get(+id);
    if (row?.type_id!=null) evidence.push([key,row.type_id]);
  }
  const score=t=>evidence.reduce((n,[k,x])=>n+Number(close(table.get(t).get(k),x)),0);
  const ranked=types.map(t=>[t,score(t)]).sort((a,b)=>b[1]-a[1]);
  const initial=ranked[0][0], base=table.get(initial);
  const unique=ranked.length===1||ranked[0][1]>ranked[1][1];
  const numbers = f.parameters.filter(p=>p.values.some(v=>v.value_mm!=null));
  const controls = new Set(), driven=new Set();
  const flag = id=> {
    if (driven.has(id)) return;
    driven.add(id);
    const p=params.get(id);
    if (!p || p.reporting) return;
    if (p.calculation) {
      for (const key of p.inputs||[]) flag(key);
    } else if (!p.formula_present && !p.formula && p.visible!==false &&
               (p.values.some(v=>v.value_mm!=null)||p.values.some(v=>v.boolean!=null))) controls.add(id);
  };
  const fixed=x=>()=>x;
  const read=id=>{flag(id);return values=>values.get(id)};
  const matches=(a,b)=>a!=null&&b!=null&&close(a,b);
  const one=keys=>{const set=new Set(keys);return set.size===1?[...set][0]:undefined};
  // Locate the moving end of an axis-aligned dimension measured from zero.
  const axes=[[],[],[]], planeMoves=new Map();
  for (const d of dims) {
    if (!d.references || d.references.length!==2 || !matches(base.get(d.label_id),d.value_mm)) continue;
    const [a,b]=d.references.map(id=>planes.get(id)||
      (rows.get(id)?.kind==="Level"?{id,start:[NaN,NaN,rows.get(id).elevation_mm],end:[NaN,NaN,rows.get(id).elevation_mm]}:null));
    if (!a||!b) continue;
    for (let j=0;j<3;j++) {
      if (!close(a.start[j],a.end[j])||!close(b.start[j],b.end[j])) continue;
      const x=a.start[j],y=b.start[j];
      if (close(x,0)&&close(y,0)&&close(d.value_mm,0)) {
        // A collapsed offset can still move away from a fixed datum.
        const fixedDatum=id=>dims.filter(q=>q.references?.includes(id)).length>1;
        if(fixedDatum(a.id)===fixedDatum(b.id)||!close(a.cut_vector?.[j],0)) continue;
        const first=fixedDatum(b.id);
        planeMoves.set(first?a.id:b.id,{axis:j,at:0,key:d.label_id,direction:first?-1:1});
        continue;
      }
      if (!close(Math.abs(x-y),d.value_mm)||(!close(x,0)&&!close(y,0))) continue;
      const moving=close(x,0)?b:a,at=moving.start[j];
      const rule={axis:j,at,key:d.label_id,id:moving.id};
      axes[j].push(rule);planeMoves.set(moving.id,rule);
    }
  }
  function coordinate(axis,value) {
    const id=one(axes[axis].filter(r=>close(value,r.at)).map(r=>r.key));
    if (id==null) return;
    const get=read(id);
    return v=>Math.sign(value)*get(v);
  }
  const box=pts=>{
    const a=[Infinity,Infinity,Infinity],b=[-Infinity,-Infinity,-Infinity];
    for (const p of pts) for(let j=0;j<3;j++){a[j]=Math.min(p[j],a[j]);b[j]=Math.max(p[j],b[j])}
    return [a,b];
  };
  const rules=new Map();
  for (const row of scene.candidates) {
    if (!["Extrusion","FamilyInstance"].includes(row.kind)||row.construction_operand) continue;
    const pts=scene.meshes[row.id]?.[0];
    if (!pts?.length) continue;
    const nested=row.kind==="FamilyInstance",map=links.get(row.id)||new Map();
    const [lo,hi]=box(pts), origin=row.origin_mm||[0,0,0];
    const selector=f.type_selectors?.[row.id];
    const local=selector!=null?f.nested_lengths?.[base.get(selector)]:null;
    const bindings=[...map].filter(([key,id])=>key>0&&numbers.includes(params.get(id))&&
      row.instance_parameters?.some(p=>p.id===key&&matches(p.value_mm,base.get(id)))).map(([,id])=>id);
    const bound=x=>one(bindings.filter(id=>matches(base.get(id),x)));
    function symbolValue(x,radial=false) {
      if (!local) return;
      let ids=Object.keys(local).filter(k=>close(local[k],x));
      if(radial&&ids.length>1){
        const doubled=Object.keys(local).filter(k=>close(local[k],2*x));
        const paired=ids.filter(k=>doubled.some(other=>[...table.values()].every(values=>{
          const slots=f.nested_lengths[values.get(selector)];
          return slots&&close(2*slots[k],slots[other]);
        })));
        if(paired.length)ids=paired;
      }
      if (!ids.length) return;
      // Equal lengths are ambiguous unless they stay equal across every symbol.
      for (const values of table.values()) {
        const slots=f.nested_lengths[values.get(selector)];
        if (!slots||ids.some(k=>!matches(slots[k],slots[ids[0]]))) return;
      }
      return v=>f.nested_lengths[v.get(selector)][ids[0]];
    }
    const sign=nested?row.basis_rows?.[2]?.[2]:1;
    const planar=close(Math.abs(sign),1);
    const z=[...new Set(pts.map(p=>p[2]))].sort((a,b)=>sign*(a-b));
    const moves=[null,null,null];
    const changes={id:row.id,pts,origin,moves,visible:map.get(-1006205)};
    if (changes.visible!=null) flag(changes.visible);
    let active=changes.visible!=null;
    if (nested) {
      for(const d of f.dimensions||[]) {
        if (!d.locked||!d.references?.includes(row.id)) continue;
        for(const ref of d.references) {
          const rule=planeMoves.get(ref);
          if (!rule||![origin[rule.axis],(lo[rule.axis]+hi[rule.axis])/2].some(x=>close(x,rule.at))) continue;
          const val=read(rule.key);
          moves[rule.axis]=v=>(rule.direction??Math.sign(rule.at))*val(v)-rule.at;
          active=true;
        }
      }
    }
    if(nested&&row.parent==null){
      // The local extrusion axis is the third column of the instance basis.
      // Change the two end sections only when the linked span matches both.
      for(const j of [0,1]){
        if(!close(Math.abs(row.basis_rows?.[j]?.[2]),1))continue;
        const span=bound(hi[j]-lo[j]);
        if(span==null||!pts.every(p=>close(p[j],lo[j])||close(p[j],hi[j])))continue;
        const begin=coordinate(j,lo[j]);
        if(!begin||!close(lo[j],origin[j]))continue;
        changes.beam={axis:j,begin,length:read(span)};
        active=true;
      }
    }
    if (!nested && planar && z.length===2 && matches(z[0],row.start_offset_mm)&&matches(z[1],row.end_offset_mm)) {
      const start=map.get(-1001800),end=map.get(-1001801);
      if ((start!=null&&matches(base.get(start),z[0]))||(end!=null&&matches(base.get(end),z[1]))) {
        changes.z=[start!=null&&matches(base.get(start),z[0])?read(start):fixed(z[0]),
                   end!=null&&matches(base.get(end),z[1])?read(end):fixed(z[1])];
        active=true;
      }
      if(pts.length===8 && pts.every(p=>[0,1].every(j=>close(p[j],lo[j])||close(p[j],hi[j])))){
        changes.sides=[0,1].map(j=>[coordinate(j,lo[j]),coordinate(j,hi[j])]);
        if(changes.sides.flat().some(Boolean)) active=true;
      }
    }
    const concentric=planar&&[2,3].includes(z.length)&&
      close(lo[0]+hi[0],2*origin[0])&&close(lo[1]+hi[1],2*origin[1])&&
      (!nested||bindings.length||local);
    if(concentric) {
      const radii=pts.map(p=>Math.hypot(p[0]-origin[0],p[1]-origin[1]));
      const sorted=[...radii].sort((a,b)=>a-b),R=sorted.at(-1),r=sorted[0];
      let gap=0,split=0;
      for(let j=1;j<sorted.length;j++) if(sorted[j]-sorted[j-1]>gap){
        gap=sorted[j]-sorted[j-1];split=j
      }
      const two=gap>R*.12 && r>0;
      const inner=two?sorted[split-1]:0;
      const corners=new Set(pts.filter((p,j)=>close(radii[j],R)).map(p=>p.slice(0,2).join(","))).size;
      const hex=corners===6, apothem=hex?R*Math.sqrt(3)/2:R;
      function radius(value) {
        if(nested){
          const id=bound(value*2);
          if(id!=null){const width=read(id);return v=>width(v)/2}
          return symbolValue(value,true);
        }
        const id=one(dims.filter(d=>close(d.value_mm,value)&&matches(base.get(d.label_id),value))
                      .map(d=>d.label_id));
        if(id!=null)return read(id);
      }
      if (R>0 && r>0 && (hex||corners>=8) && (!two||inner<apothem)) {
        const outerFn=radius(apothem),innerFn=two?radius(inner):null;
        if(outerFn||innerFn){
          const corner=pts[radii.indexOf(R)];
          const angle=Math.atan2(corner[1]-origin[1],corner[0]-origin[0]);
          changes.radial={outerFn,innerFn,apothem,inner,hex,angle,inside:radii.map(x=>two&&x<=inner)};
          active=true;
        }
      }
      if(nested) {
        const shift=coordinate(2,origin[2]);
        if(shift){moves[2]=v=>shift(v)-origin[2];active=true}
        const span=(z.at(-1)-z.at(-2))*sign;
        const length=bound(span), depth=length!=null?read(length):symbolValue(span);
        const first=bound((z.at(-2)-origin[2])*sign);
        const head=z.length===3?bound((z[1]-z[0])*sign):null;
        if(depth && (z.length===2||head!=null)) {
          const offset=first!=null?read(first):fixed((z.at(-2)-origin[2])*sign);
          const parts=[v=>origin[2]+sign*offset(v),v=>origin[2]+sign*(offset(v)+depth(v))];
          if (head!=null) {
            const h=read(head);
            parts.unshift(v=>origin[2]+sign*(offset(v)-h(v)));
          }
          changes.z=parts;active=true;
        }
      }
    }
    if (nested&&planar&&!concentric&&z.length>3&&bindings.length===1) {
      // Intersection of a prismatic bracket with a coaxial cylindrical host.
      // Preserve the transverse coordinates of the cut and solve x²+y²=r².
      const diameter=base.get(bindings[0]),radius=diameter/2;
      const cut=pts.map(([x,y])=>Math.abs(Math.hypot(x-origin[0],y-origin[1])-radius)<.05);
      if(radius>0 && cut.filter(Boolean).length>=8 && cut.some(x=>!x) &&
         pts.every(([x,y],j)=>cut[j]?x>origin[0]:x>origin[0]+radius)){
        changes.cut={mask:cut,diameter:read(bindings[0])};active=true;
      }
    }
    if (active) {
      Object.assign(changes,{levels:z,lo,hi,sign});
      rules.set(row.id,changes);
    }
  }
  // A column constrained between two labelled elevations supports a stack
  // of nested caps and beams. Require the linked length and both datums.
  const stacks=[];
  for(const [id,rule] of rules){
    const row=rows.get(id);
    if(row.kind!=="FamilyInstance"||row.parent!=null||rule.levels.length!==2||
       !close(row.basis_rows?.[2]?.[2],1)||!close(rule.origin[2],rule.lo[2]))continue;
    const [low,high]=[rule.lo[2],rule.hi[2]];
    const length=one([...(links.get(id)||[])].filter(([key,pid])=>key>0&&
      matches(base.get(pid),high-low)&&row.instance_parameters?.some(p=>p.id===key&&matches(p.value_mm,high-low))).map(([,pid])=>pid));
    if(length==null||!axes[2].some(r=>close(r.at,low))||!axes[2].some(r=>close(r.at,high)))continue;
    const top=axes[2].filter(r=>r.at>high+.006).sort((a,b)=>a.at-b.at)[0];
    if(!top||!close(top.at-high,low))continue;
    const a=coordinate(2,low),b=coordinate(2,high);
    if(!a||!b)continue;
    rule.z=[a,b];rule.moves[2]=null;
    stacks.push({high,top});
  }
  if(stacks.length>=2&&stacks.every(s=>s.top.key===stacks[0].top.key)){
    const {high,top}=stacks[0],get=read(top.key),cap=coordinate(2,high);
    for (const [id,rule] of rules) {
      if(rows.get(id).parent!=null||rule.origin[2]<high-.006)continue;
      if(close(rule.origin[2],high))rule.moves[2]=v=>cap(v)-high;
      else if(rule.origin[2]>=top.at-.006)rule.moves[2]=v=>get(v)-top.at;
    }
  }
  const arrays=[],counts=new Set();
  for(const a of f.linear_arrays||[]){
    const [first,second]=a.seeds.map(id=>rows.get(id));
    if(!first?.origin_mm||!second?.origin_mm||first.type_id!==second.type_id||
       !rules.has(first.id)||!rules.has(second.id)||base.get(a.count_id)!==2||
       !first.basis_rows?.every((row,j)=>row.every((x,k)=>close(x,second.basis_rows[j][k])))) continue;
    arrays.push(a);
    flag(a.count_id);
    const count=params.get(a.count_id);
    for(const id of count?.inputs?.length?count.inputs:[a.count_id]){
      const p=params.get(id);
      if(p?.storage==="Integer"&&!p.formula_present&&!p.reporting&&!p.formula){
        counts.add(id);controls.add(id);
      }
    }
  }
  if (!rules.size||!controls.size) return null;
  // Propagate placement and visibility through the nested instance hierarchy.
  for (const r of scene.candidates) {
    if(r.parent==null||!scene.meshes[r.id]||rules.has(r.id)) continue;
    rules.set(r.id,{id:r.id,pts:scene.meshes[r.id][0],moves:[],origin:r.origin_mm||[0,0,0]});
  }
  function calculate(values,edits) {
    const changed=new Set(),pending=new Set();
    for(const [key,value] of Object.entries(edits)){
      const id=Number(key);
      if(!controls.has(id)||!Number.isFinite(value)||Math.abs(value)>1e7)throw Error("Invalid preview value");
      if(counts.has(id)&&(!Number.isInteger(value)||value<2||value>100))throw Error("Enter a whole number from 2 to 100.");
      if(params.get(id).values.some(v=>v.boolean!=null)&&value!==0&&value!==1)throw Error("Expected Yes or No");
      values.set(id,value);changed.add(id);
    }
    const done=new Set();
    function visit(id){
      if(done.has(id)||changed.has(id))return;
      if(pending.has(id)||pending.size>128)throw Error("Circular or deep formula dependency");
      const p=params.get(id);
      if(!p?.inputs?.length)return;
      pending.add(id);
      for(const src of p.inputs)visit(src);
      pending.delete(id);done.add(id);
      if(!p.inputs.some(src=>changed.has(src)))return;
      const stack=[];
      for(const [op,n] of p.calculation||[]){
        if(op==="number"){stack.push(n);continue}
        if(op==="ref"){stack.push(values.get(n));continue}
        if(!(n>0&&n<=stack.length))throw Error("Unsupported formula");
        const args=stack.splice(-n),[a,b,c]=args;
        if(!args.every(Number.isFinite))throw Error("Missing numeric input");
        let answer;
        switch(op){
          case "+":answer=a+b;break;case "-":answer=a-b;break;
          case "*":answer=a*b;break;case "/":answer=a/b;break;
          case "neg":answer=-a;break;case "()":answer=a;break;
          case "<":answer=+(a<b);break;case ">":answer=+(a>b);break;
          case "=":answer=+(Math.abs(a-b)<1e-8);break;
          case "if":answer=a?b:c;break;case "not":answer=+!a;break;
          case "and":answer=+args.every(Boolean);break;case "or":answer=+args.some(Boolean);break;
          default:throw Error("Unsupported operation in "+p.name)
        }
        stack.push(answer);
      }
      if(stack.length!==1||!Number.isFinite(stack[0]))throw Error("Cannot recalculate "+p.name);
      values.set(id,stack[0]);changed.add(id);
    }
    for(const id of driven)visit(id);
    // Include independent numeric readouts such as a doubled input length.
    // Omit unsupported readouts rather than showing stale saved values.
    if(changed.size)for(const p of params.values()){
      if(!p.formula||driven.has(p.id))continue;
      try{visit(p.id)}catch{pending.clear();values.delete(p.id)}
    }
    return changed;
  }
  function solve(type,edits={}){
    if(!table.has(type))throw Error("Unknown family type");
    const values=new Map(table.get(type)),changed=calculate(values,edits),parts=new Map(),busy=new Set();
    function build(id) {
      if(parts.has(id))return parts.get(id);
      if(busy.has(id)||busy.size>64)throw Error("Circular instance reference");
      const rule=rules.get(id);
      if(!rule)return;
      busy.add(id);
      const parent=build(rows.get(id)?.parent);
      const delta=[0,1,2].map(j=>(rule.moves[j]?.(values)??0)+(parent?.delta[j]??0));
      const levels=rule.z?.map(fn=>fn(values));
      if(levels?.some((x,i)=>!Number.isFinite(x)||i>0&&(x-levels[i-1])*rule.sign<=0.0001))
        throw Error("The end must be beyond the start. Check the length and thickness.");
      const radial=rule.radial;
      const outer=radial?.outerFn?.(values)??radial?.apothem;
      const inner=radial?.innerFn?.(values)??radial?.inner;
      if(radial&&(!(outer>inner)||inner<0||radial.inner&&inner===0))
        throw Error("The outside must be larger than the opening.");
      const sides=rule.sides?.map((pair,j)=>pair.map((fn,k)=>fn?fn(values):(k?rule.hi:rule.lo)[j]));
      if(sides?.some(([x,y])=>!(y>x)))throw Error("Profile widths must be positive.");
      const beam=rule.beam;
      if(beam&&!(beam.length(values)>0))throw Error("Beam lengths must be positive.");
      let points=rule.pts.map((point,i)=>{
        const p=point.slice();
        if(beam){
          const j=beam.axis;
          p[j]=beam.begin(values)+(close(point[j],rule.lo[j])?0:beam.length(values));
        }
        if(rule.cut?.mask[i]){
          const r=rule.cut.diameter(values)/2, y=p[1]-rule.origin[1];
          if(!(r>Math.abs(y))||rule.origin[0]+r>=rule.hi[0])throw Error("Diameter outside the supported cut range");
          p[0]=rule.origin[0]+Math.sqrt(r*r-y*y);
        }
        if(levels)p[2]=levels[rule.levels.indexOf(point[2])];
        if(sides)for(let j=0;j<2;j++)p[j]=sides[j][close(point[j],rule.lo[j])?0:1];
        if(radial){
          const ratio=radial.inside[i]?inner/radial.inner:outer/radial.apothem;
          for(let j=0;j<2;j++)p[j]=rule.origin[j]+(point[j]-rule.origin[j])*ratio;
        }
        for(let j=0;j<3;j++){
          p[j]+=delta[j];
          if(!Number.isFinite(p[j])||Math.abs(p[j])>1e9)throw Error("Value outside the supported geometry range");
        }
        return p;
      });
      let faces;
      if(radial?.inner && rule.levels.length===2){
        // Recreate a closed annulus with independent inner and outer contours.
        // Moving the old cap triangulation can invert triangles at a new ratio.
        const [bottom,top]=[...(levels||rule.levels)].sort((a,b)=>a-b);
        const {angle,hex}=radial, step=Math.PI/12;
        points=[];faces=[];
        for(let i=0;i<24;i++){
          const a=angle+i*step,ro=hex?outer/Math.cos((i%4-2)*step):outer;
          for(const z of [bottom,top])for(const r of [ro,inner])
            points.push([rule.origin[0]+delta[0]+r*Math.cos(a),rule.origin[1]+delta[1]+r*Math.sin(a),z+delta[2]]);
          const k=4*i,j=(k+4)%96;
          faces.push([k,j,j+2,k+2],[k+1,k+3,j+3,j+1],[k+2,j+2,j+3,k+3],[k,k+1,j+1,j]);
        }
      }
      const ownHidden=values.get(rule.visible)===0;
      const part={points,faces,delta,ownHidden,hidden:!!parent?.hidden||ownHidden};
      parts.set(id,part);busy.delete(id);return part
    }
    for(const id of rules.keys())build(id);
    const copies=[];
    let allocated=0;
    for(const a of arrays){
      const count=values.get(a.count_id),[first,second]=a.seeds;
      const source=parts.get(first),target=parts.get(second);
      allocated+=(count-2)*source.points.length;
      if(!Number.isInteger(count)||count<2||count>100||allocated>1000000)
        throw Error("Array outside the supported preview range.");
      const start=rows.get(first).origin_mm.map((x,j)=>x+source.delta[j]);
      const pitch=rows.get(second).origin_mm.map((x,j)=>x+target.delta[j]-start[j]);
      for(let n=2;n<count;n++){
        copies.push({source:first,index:n+1,origin:start.map((x,j)=>x+n*pitch[j]),
          points:source.points.map(p=>p.map((x,j)=>x+n*pitch[j])),hidden:source.hidden,
          faces:source.faces||scene.meshes[first][1]});
      }
    }
    return {parts,values,changed,copies}
  }
  return {types,initial,unique,controls,counts,solve};
}
