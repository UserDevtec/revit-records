// Triangulate closed contours by even/odd scan strips. Split the horizontal
// seams at every incident vertex so adjacent strips share identical edges.
// The uncancelled edges are the outer wall and the walls of the openings.
function extrudeSection(loops,low,high) {
  const edges=[],events=new Map(),points=[],faces=[],ids=new Map(),rim=new Map();
  const round=x=>Math.round(x*1e7)/1e7;
  if(!(high>low)||!Number.isFinite(high-low))throw Error("Check extrusion depth.");
  for(const loop of loops){
    if(loop.length<3)throw Error("Empty contour");
    const path=loop.map(p=>p.map(round));
    for(let i=0;i<path.length;i++){
      const [x,y]=path[i],[u,v]=path[(i+1)%path.length];
      if(!Number.isFinite(x+y)||Math.max(Math.abs(x),Math.abs(y))>1e8)
        throw Error("Invalid profile coordinate");
      if(!events.has(y))events.set(y,new Set());
      events.get(y).add(x);
      if(v!==y)edges.push({min:Math.min(y,v),max:Math.max(y,v),at:t=>round(x+(t-y)*(u-x)/(v-y))});
    }
  }
  if(edges.length>1800)throw Error("Section too complex for live preview");
  const levels=[...events.keys()].sort((a,b)=>a-b);
  function vertex(x,y){
    const key=x+","+y;
    if(!ids.has(key)){
      if(points.length>160000)throw Error("Section mesh limit exceeded");
      ids.set(key,points.length);points.push([x,y,low],[x,y,high]);
    }
    return ids.get(key);
  }
  for(let n=1;n<levels.length;n++){
    const a=levels[n-1],b=levels[n],m=(a+b)/2;
    const active=edges.filter(e=>e.min<m&&e.max>m).sort((p,q)=>p.at(m)-q.at(m));
    if(active.length%2)throw Error("Open profile");
    function seam(y,left,right){
      const x=left.at(y),u=right.at(y);
      if(u<x)throw Error("Intersecting profile edges");
      return [...new Set([x,...[...events.get(y)].filter(k=>k>x&&k<u),u])]
        .sort((i,j)=>i-j).map(t=>vertex(t,y));
    }
    for(let i=0;i<active.length;i+=2){
      const left=active[i],right=active[i+1];
      const poly=[...seam(a,left,right),...seam(b,left,right).reverse()];
      if(poly.length<3)continue;
      const mid=vertex((left.at(m)+right.at(m))/2,m);
      for(let j=0;j<poly.length;j++){
        const s=poly[j],t=poly[(j+1)%poly.length];
        faces.push([mid,t,s],[mid+1,s+1,t+1]);
        if(!rim.delete(t+","+s))rim.set(s+","+t,[s,t]);
      }
    }
  }
  if(!faces.length)throw Error("No solid remains");
  for(const [a,b] of rim.values())faces.push([a,b,b+1,a+1]);
  return {points,faces};
}

/* Evaluate only the numeric records emitted by the family decoder.
   Every solve starts at the saved mesh. No expression text is executed. */
function createFamilyPreview(f, scene) {
  if (!f?.parameters?.length&&!f?.builtin_controls?.length) return null;
  const close = (x,y) => Math.abs(x-y) < 0.006;
  const rows = new Map(scene.candidates.map(r=>[r.id,r]));
  const params = new Map([...f.parameters,...(f.builtin_controls||[])].map(p=>[p.id,p]));
  const types = [...new Set([...params.values()].flatMap(p=>p.values.map(v=>v.type)))];
  if (!types.length) return null;
  const table = new Map(types.map(t=>[t,new Map()]));
  const links = new Map(), planes = new Map(f.planes.map(p=>[p.id,p]));
  const dims = (f.dimensions||[]).map(d=>d.builtin_label_id?{...d,label_id:d.builtin_label_id}:d)
    .filter(d=>params.has(d.label_id)&&d.value_mm!=null);
  for (const p of params.values()) {
    for (const v of p.values) table.get(v.type).set(p.id,v.value_mm??v.value);
    for (const l of p.links) {
      if (!links.has(l.owner)) links.set(l.owner,new Map());
      links.get(l.owner).set(l.id,p.id);
    }
  }
  // Score only evidence found independently of the type table.
  const evidence = dims.map(d=>[d.label_id,d.value_mm]);
  for(const d of f.dimensions||[])if(d.kind==="Angular"&&d.value!=null&&params.has(d.label_id))
    evidence.push([d.label_id,d.value]);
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
               (p.values.some(v=>v.value_mm!=null||v.degrees!=null)||p.storage==="Integer"||p.values.some(v=>v.boolean!=null))) controls.add(id);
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
  // A reference plane's drawn endpoints describe a trace. Its normal is
  // perpendicular to both the trace and the stored in-plane cut vector.
  const dot=(a,b)=>a.reduce((s,x,j)=>s+x*b[j],0);
  const minus=(a,b)=>a.map((x,j)=>x-b[j]);
  const unit=a=>a.map(x=>x/Math.hypot(...a));
  const cross=([x,y,z],[u,v,w])=>[y*w-z*v,z*u-x*w,x*v-y*u];
  const normals=new Map(),origins=new Map();
  for(const p of planes.values()){
    if(!p.cut_vector)continue;
    const normal=unit(cross(minus(p.end,p.start),p.cut_vector));
    if(normal.every(Number.isFinite)){normals.set(p.id,normal);origins.set(p.id,p.start)}
  }
  for(const row of rows.values())if(row.kind==="Level"&&Number.isFinite(row.elevation_mm)){
    normals.set(row.id,[0,0,1]);origins.set(row.id,[0,0,row.elevation_mm]);
  }
  const spans=[],angleLines=new Map(),locks=new Map();
  for(const d of f.dimensions||[]){
    if(d.references?.length!==2)continue;
    const [a,b]=d.references,key=d.builtin_label_id??d.label_id;
    if(d.locked&&d.kind==="Constraint"){
      for(const [x,y] of [[a,b],[b,a]])if(planes.has(y)){
        if(!locks.has(x))locks.set(x,[]);
        locks.get(x).push(y);
      }
    }
    if(d.kind==="Angular"&&params.get(key)?.values.some(v=>v.degrees!=null)){
      const line=(f.lines||[]).find(l=>l.id===a||l.id===b);
      if(!line||!close(line.start[2],line.end[2])||!matches(base.get(key),d.value))continue;
      const plane=planes.get(line.id===a?b:a);
      const mid=line.start.map((x,j)=>(x+line.end[j])/2);
      const normal=normals.get(plane?.id);
      if(!normal||!close(normal[2],0)||!close(dot(minus(mid,plane.start),normal),0))continue;
      const sign=a===line.id?-1:1;
      const get=read(key);
      angleLines.set(line.id,{mid,key,sign,turn:v=>sign*(get(v)-d.value)});
    }
    if(d.kind!=="Linear"||(!d.locked&&!params.has(key))||!normals.has(a)||!normals.has(b))continue;
    const normal=normals.get(a),x=dot(origins.get(a),normal),y=dot(origins.get(b),normal);
    if(Math.abs(dot(normal,normals.get(b)))<.999999||!matches(Math.abs(y-x),d.value_mm))continue;
    const labelled=params.has(key);
    if(labelled&&!matches(base.get(key),d.value_mm))continue;
    if(labelled)flag(key);
    spans.push({a,b,key,normal,x,y,dimension:d.id,saved:d.value_mm,labelled});
  }
  const rotate=(p,mid,t)=>{
    const x=p[0]-mid[0],y=p[1]-mid[1],s=Math.sin(t),c=Math.cos(t);
    return [mid[0]+c*x-s*y,mid[1]+s*x+c*y,p[2]];
  };
  function solveReferences(values){
    const traces=new Map(),delta=new Map(),measures=new Map();
    const zero=[0,0,0];
    const remaining=[],centred=[];
    function pin(id,n,distance){
      if(delta.has(id)&&!close(dot(delta.get(id),n),distance))
        throw Error("Conflicting reference dimensions.");
      if(!delta.has(id))delta.set(id,n.map(x=>x*distance));
    }
    for(const span of spans){
      const {a,b,normal:n,x,y,key,labelled,saved}=span;
      const dist=labelled?values.get(key):saved;
      if(!(dist>=0&&Number.isFinite(dist)))throw Error("Check reference plane spacing.");
      measures.set(span.dimension,dist);
      const change=(dist-saved)*(Math.sign(y-x)||1);
      if(close(x,0)&&close(y,0)){
        const moving=planeMoves.get(a)||planeMoves.get(b);
        if(moving&&moving.key===key){
          const id=planeMoves.has(a)?a:b;
          pin(id,[0,1,2].map(j=>+(j===moving.axis)),moving.direction*dist);
        }
        continue;
      }
      if(close(x,0))pin(a,n,0);
      if(close(y,0))pin(b,n,0);
      const edge={a,b,n,change};
      remaining.push(edge);
      if(close(x,-y)&&labelled)centred.push(edge);
    }
    // A chain of parallel planes is a graph of signed differences. Resolve
    // anchored components first. Symmetry is only a fallback for a free pair.
    const adjacency=new Map();
    for(const {a,b,n,change} of remaining){
      for(const [from,to,amount] of [[a,b,change],[b,a,-change]]){
        if(!adjacency.has(from))adjacency.set(from,[]);
        adjacency.get(from).push({to,n,amount});
      }
    }
    function propagate(queue){
      for(let i=0;i<queue.length;i++){
        const id=queue[i];
        for(const {to,n,amount} of adjacency.get(id)||[]){
          const next=dot(delta.get(id),n)+amount;
          if(!delta.has(to))queue.push(to);
          pin(to,n,next);
        }
      }
    }
    propagate([...delta.keys()]);
    for(const {a,n,change} of centred)if(!delta.has(a)){
      pin(a,n,-change/2);
      propagate([a]);
    }
    for(const p of planes.values()){
      const move=delta.get(p.id)||zero;
      traces.set(p.id,[p.start,p.end].map(pt=>pt.map((x,j)=>x+move[j])));
    }
    for(const l of f.lines||[]){
      const motion=angleLines.get(l.id);
      const points=[l.start,l.end].map(pt=>{
        if(motion)return rotate(pt,motion.mid,motion.turn(values));
        // Resolve all incident plane equations together. Reprojecting onto
        // a second oblique plane would otherwise break the first lock.
        const result=pt.slice(),basis=[];
        for(const ref of locks.get(l.id)||[]){
          const n=normals.get(ref);
          if(!n||!close(dot(minus(pt,origins.get(ref)),n),0))continue;
          const shift=dot(minus(delta.get(ref)||zero,minus(result,pt)),n);
          const free=n.slice();
          for(const direction of basis){
            const along=dot(free,direction);
            for(let j=0;j<3;j++)free[j]-=along*direction[j];
          }
          if(Math.hypot(...free)<1e-7){
            if(!close(shift,0))throw Error("Incompatible endpoint locks.");
            continue;
          }
          const direction=unit(free),travel=shift/dot(n,direction);
          for(let j=0;j<3;j++)result[j]+=direction[j]*travel;
          basis.push(direction);
        }
        return result;
      });
      traces.set(l.id,points);
    }
    return {traces,measures};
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
  // Bind saved profile coordinates to labelled planes. A dimension spanning
  // two opposing datums controls half the span on each side of the origin.
  const stations=axes.map(list=>list.map(r=>({...r,factor:Math.sign(r.at)})));
  for(const d of dims){
    if(d.kind!=="Linear"||d.references?.length!==2||!matches(base.get(d.label_id),d.value_mm))continue;
    const [a,b]=d.references.map(id=>planes.get(id));
    if(!a||!b)continue;
    for(let j=0;j<3;j++){
      const x=a.start[j],y=b.start[j];
      if(!close(x,a.end[j])||!close(y,b.end[j])||!close(x+y,0)||close(x,0)||!close(Math.abs(x-y),d.value_mm))continue;
      for(const at of [x,y])stations[j].push({at,key:d.label_id,factor:Math.sign(at)/2});
    }
  }
  function station(j,x){
    if(close(x,0))return fixed(0);
    const candidates=stations[j].filter(s=>close(s.at,x));
    if(!candidates.length)return;
    const first=candidates[0];
    if(candidates.some(s=>s.key!==first.key&&[...table.values()].some(t=>
       !close(s.factor*t.get(s.key),first.factor*t.get(first.key)))))return;
    const get=read(first.key);
    return v=>first.factor*get(v);
  }
  const tau=Math.PI*2;
  const circle=(x,y,r,n=24)=>Array.from({length:n},(_,i)=>
    [x+r*Math.cos(i*tau/n),y+r*Math.sin(i*tau/n)]);
  function radialLabel(section,r){
    const found=dims.filter(d=>d.kind==="Radial"&&d.references?.some(q=>section.curves.includes(q))&&
      matches(d.value_mm,base.get(d.label_id))&&(close(r,d.value_mm)||close(2*r,d.value_mm)));
    const direct=found.filter(d=>close(r,d.value_mm));
    const id=one((direct.length?direct:found).map(d=>d.label_id));
    if(id==null)return;
    const get=read(id),factor=close(base.get(id),r)?1:.5;
    return v=>factor*get(v);
  }
  function outline(section,loop){
    const arcs=loop.filter(e=>e.center);
    if(loop.length===2&&arcs.length===2&&arcs.every(e=>close(Math.abs(e.sweep),Math.PI))){
      const {center:[x,y],radius:r}=loop[0],radius=radialLabel(section,r);
      if(!radius)return;
      const cx=station(0,x),cy=station(1,y);
      return v=>{
        const R=radius(v);
        if(!(R>0))throw Error("Radius must be positive");
        // Two half-arcs, with a chord deviation of 1/16 inch at larger radii.
        const n=Math.max(12,Math.ceil(Math.PI/(2*Math.acos(1-Math.min(1,1.5875/R)))));
        if(n>400)throw Error("Circular section exceeds the preview limit");
        return circle(cx?cx(v):x,cy?cy(v):y,R,2*n);
      };
    }
    // Rounded rectangles have tangent points, not necessarily dimensions
    // at those points. Reconstruct them from the extents and bend radius.
    if(loop.length===8&&arcs.length===4&&arcs.every(e=>close(e.radius,arcs[0].radius)&&close(Math.abs(e.sweep),tau/4))){
      const [lo,hi]=box(loop.map(e=>[...e.at,0]));
      const sides=[0,1].map(j=>[station(j,lo[j]),station(j,hi[j])]);
      const radius=radialLabel(section,arcs[0].radius);
      if(!radius||sides.flat().some(fn=>!fn))return;
      return v=>{
        const [[x,u],[y,w]]=sides.map(pair=>pair.map(fn=>fn(v))),r=radius(v);
        if(!(r>0&&u-x>=2*r&&w-y>=2*r))throw Error("Corner radius exceeds the available width");
        return [[u-r,w-r],[x+r,w-r],[x+r,y+r],[u-r,y+r]].flatMap(([a,b],j)=>
          Array.from({length:7},(_,k)=>[a+r*Math.cos((6*j+k)*tau/24),b+r*Math.sin((6*j+k)*tau/24)]));
      };
    }
    const coords=loop.map(e=>e.at.map((x,j)=>station(j,x)));
    if(coords.flat().some(fn=>!fn))return;
    return v=>{
      const path=coords.map(pair=>pair.map(fn=>fn(v)));
      return path.flatMap(([x,y],i)=>{
        const sweep=loop[i].sweep;
        if(!sweep)return [[x,y]];
        // Reconstruct the arc from two constrained endpoints and its signed turn.
        const [u,w]=path[(i+1)%path.length],h=.5/Math.tan(sweep/2);
        const a=(x+u)/2-h*(w-y),b=(y+w)/2+h*(u-x);
        const count=Math.max(2,Math.round(24*Math.abs(sweep)/tau));
        return Array.from({length:count},(_,k)=>{
          const c=Math.cos(k*sweep/count),s=Math.sin(k*sweep/count);
          return [a+(x-a)*c-(y-b)*s,b+(x-a)*s+(y-b)*c];
        });
      });
    };
  }
  // A cutter can be constrained by its tangent instead of its centre.
  // Resolve the locked sketch reference before using coincident coordinates.
  function cutterAxis(cut,j,x,r,radius){
    for(const lock of f.dimensions||[]){
      if(!lock.locked||!lock.references?.some(q=>cut.curves.includes(q)))continue;
      for(const id of lock.references){
        const plane=planes.get(id);
        if(!plane||!close(plane.start[j],plane.end[j]))continue;
        const at=plane.start[j],side=Math.round((x-at)/r);
        if(Math.abs(side)>1||!close(at+side*r,x))continue;
        for(const d of dims){
          if(d.kind!=="Linear"||!d.references?.includes(id)||d.references.length!==2)continue;
          const other=planes.get(d.references.find(k=>k!==id));
          if(!other||!close(other.start[j],other.end[j]))continue;
          const from=other.start[j],sign=Math.sign(at-from);
          if(!sign||!close(Math.abs(at-from),base.get(d.label_id)))continue;
          const start=station(j,from);
          if(!start)continue;
          const offset=read(d.label_id);
          return v=>start(v)+sign*offset(v)+side*radius(v);
        }
      }
    }
    return station(j,x)||fixed(x);
  }
  // Replace each intercepted arc on a circular plate by the inward arc
  // of the through cutter. Keep the four quadrant extrema of surviving arcs.
  function trimDisc(ring,cuts,union=false){
    const [lo,hi]=box(ring.map(p=>[...p,0]));
    const x=(lo[0]+hi[0])/2,y=(lo[1]+hi[1])/2,R=(hi[0]-lo[0])/2;
    const intervals=cuts.map(([u,w,r])=>{
      const a=u-x,b=w-y,d=Math.hypot(a,b),t=Math.atan2(b,a);
      if(!(d>Math.abs(R-r)&&d<R+r))throw Error("Unsupported disc intersection");
      const half=Math.acos((R*R+d*d-r*r)/(2*R*d));
      const inner=Math.acos((r*r+d*d-R*R)/(2*r*d));
      return {u,w,r,t,start:t-half,end:t+half,inner};
    }).sort((a,b)=>a.start-b.start);
    const path=[];
    function arc(u,w,r,t,turn,n){
      for(let j=0;j<n;j++){
        const a=t+turn*j/n;
        path.push([u+r*Math.cos(a),w+r*Math.sin(a)]);
      }
    }
    intervals.forEach(({u,w,r,t,end,inner},i)=>{
      const turn=(union?tau:0)-2*inner;
      arc(u,w,r,t+Math.PI+inner,turn,Math.max(3,Math.ceil(24*Math.abs(turn)/tau)));
      const stop=intervals[i+1]?.start??intervals[0].start+tau;
      if(stop<=end)throw Error("Intersecting rim cuts");
      // The two semicircles have seams at 0 and pi. Sample the leading
      // half arc of each sweep with its extra end division.
      let a=end;
      while(a<stop-1e-10){
        const seam=(Math.floor(a/Math.PI+1e-10)+1)*Math.PI;
        const b=Math.min(stop,seam);
        const n=Math.ceil(24*(b-a)/tau)+Number(Math.sin((a+b)/2)>0);
        arc(x,y,R,a,b-a,Math.max(2,n));
        a=b;
      }
    });
    return path;
  }
  function verticalSection(row,section,pts){
    const j=section.axis,axes=[0,1,2].filter(k=>k!==j);
    const [lo,hi]=box(pts);
    if(!section.span)return;
    const reverse=matches(-section.span[1],lo[j])&&matches(-section.span[0],hi[j]);
    if((!reverse&&(!matches(section.span[0],lo[j])||!matches(section.span[1],hi[j])))||
       !pts.every(p=>close(p[j],lo[j])||close(p[j],hi[j])))return;
    const map=links.get(row.id),a=map?.get(-1001800),b=map?.get(-1001801);
    let start=matches(base.get(a),lo[j])?read(a):fixed(lo[j]);
    let end=matches(base.get(b),hi[j])?read(b):null;
    if(!end&&reverse&&a==null&&b==null&&section.loops.length>1)end=fixed(hi[j]);
    if(!end){
      const lock=(locks.get(row.id)||[]).find(id=>planeMoves.get(id)?.axis===j&&close(planeMoves.get(id).at,hi[j]));
      if(lock==null)return;
      end=read(planeMoves.get(lock).key);
    }
    const paths=[];
    for(const loop of section.loops){
      if(paths.length&&loop.length===4&&loop.filter(e=>e.center).length===2&&
          loop.filter(e=>e.center).every(e=>close(Math.abs(e.sweep),Math.PI)&&!radialLabel(section,e.radius))){
        // A fixed slot comprises two straight runs and two half-arcs.
        // Preserve the saved slot while its supporting outside edges move.
        const path=loop.flatMap(e=>{
          if(!e.center)return [e.at];
          const [x,y]=e.center,a=Math.atan2(e.at[1]-y,e.at[0]-x);
          return Array.from({length:12},(_,k)=>{
            const t=a+e.sweep*k/12;
            return [x+e.radius*Math.cos(t),y+e.radius*Math.sin(t)];
          });
        });
        paths.push(fixed(path));continue;
      }
      if(loop.length===2&&loop.every(p=>p.center&&close(Math.abs(p.sweep),Math.PI)&&p.center.every(x=>close(x,0)))){
        const radius=radialLabel(section,loop[0].radius);
        if(!radius)return;
        paths.push(v=>{
          const r=radius(v);
          if(!(r>0&&r<1e5))throw Error("Check profile radius.");
          const n=Math.max(12,Math.ceil(Math.PI/(2*Math.acos(1-Math.min(1,1.5875/r)))));
          return circle(0,0,r,2*n);
        });
        continue;
      }
      const coords=loop.map((e,i)=>{
        const previous=loop[(i+loop.length-1)%loop.length],arc=e.center?e:previous;
        if(arc.center&&arc.center.every(x=>close(x,0))){
          const radius=radialLabel(section,arc.radius);
          if(!radius)return [];
          return e.at.map(x=>v=>radius(v)*x/arc.radius);
        }
        // The labels of two coincident planes may diverge after an edit.
        // Follow the curve's own locks rather than matching by length alone.
        return e.at.map((x,k)=>{
          const refs=[...(locks.get(e.curve)||[]),...(locks.get(previous.curve)||[])];
          const key=one(refs.map(id=>planeMoves.get(id)).filter(r=>r?.axis===axes[k]&&close(x,r.at)).map(r=>r.key));
          if(key==null)return station(axes[k],x);
          const get=read(key);
          return v=>Math.sign(x)*get(v);
        });
      });
      if(coords.some(pair=>pair.length!==2||pair.some(fn=>!fn))||loop.some(e=>e.center&&!e.center.every(x=>close(x,0))))return;
      paths.push(v=>loop.flatMap((e,i)=>{
        const [x,y]=coords[i].map(fn=>fn(v));
        if(!e.center)return [[x,y]];
        return Array.from({length:6},(_,k)=>{
          const a=k*e.sweep/6,c=Math.cos(a),s=Math.sin(a);
          return [x*c-y*s,x*s+y*c];
        });
      }));
    }
    const visible=map?.get(-1006205);
    if(visible!=null)flag(visible);
    return {id:row.id,visible,moves:[],section(v){
      const contours=paths.map(fn=>fn(v));
      if(contours.length>1){
        const [min,max]=box(contours[0].map(p=>[...p,0]));
        if(contours.slice(1).some(l=>l.some(p=>p.some((x,k)=>x<=min[k]||x>=max[k]))))
          throw Error("Opening exceeds the outside profile.");
      }
      const mesh=extrudeSection(contours,start(v),end(v));
      mesh.points=mesh.points.map(([x,y,z])=>j===0?[z,x,y]:[x,z,y]);
      if(j===1)mesh.faces.forEach(face=>face.reverse());
      return {...mesh,contours,axis:j,holes:[]};
    }};
  }
  // A through cut can break out through one straight side of an alternate
  // profile. Insert the exact intersections and the arc inside the plate.
  // Leave cuts across corners or more than one edge unsupported.
  function notch(path,x,y,r){
    let cross,area=0;
    for(let i=0;i<path.length;i++){
      const [a,b]=path[i],[u,w]=path[(i+1)%path.length];
      area+=a*w-b*u;
      const length=Math.hypot(u-a,w-b);
      if(!length)continue;
      const dx=(u-a)/length,dy=(w-b)/length;
      const mid=(x-a)*dx+(y-b)*dy,d=(y-b)*dx-(x-a)*dy;
      if(Math.abs(d)>=r)continue;
      const half=Math.sqrt(r*r-d*d);
      if(mid+half<0||mid-half>length)continue;
      if(cross||mid-half<=0||mid+half>=length)return;
      cross={i,dx,dy,d,half};
    }
    if(!cross||!area)return;
    const {i,dx,dy,d,half}=cross,sign=Math.sign(area);
    const start=Math.atan2(-half*dy-d*dx,-half*dx+d*dy);
    const turn=-2*sign*Math.acos(-sign*d/r);
    const n=Math.max(4,Math.ceil(24*Math.abs(turn)/tau));
    const arc=Array.from({length:n+1},(_,k)=>{
      const t=start+turn*k/n;
      return [x+r*Math.cos(t),y+r*Math.sin(t)];
    });
    return [...path.slice(0,i+1),...arc,...path.slice(i+1)];
  }
  function sectionRule(row,pts){
    const group=f.combinations?.[row.id],solid=group?.solid??row.id;
    const section=f.sections?.[solid];
    if(!section||(!group&&!section.loops.some(l=>l.some(e=>e.center))))return;
    if(section.axis!=null&&section.axis!==2)return group?undefined:verticalSection(row,section,pts);
    const [lo,hi]=box(pts);
    if(!pts.every(p=>close(p[2],lo[2])||close(p[2],hi[2])))return;
    if(section.span&&(!close(section.span[0],lo[2])||!close(section.span[1],hi[2])))return;
    const end=links.get(solid)?.get(-1001801);
    const height=matches(base.get(end),hi[2])?read(end):station(2,hi[2]);
    if(!height||!close(lo[2],0))return;
    const paths=section.loops.map(loop=>outline(section,loop));
    if(paths.some(fn=>!fn))return;
    const cutters=[];
    for(const id of group?.cutters||[]){
      const cut=f.sections[id];
      if(!cut)return;
      if(cut.span&&(cut.span[0]>lo[2]+.006||cut.span[1]<hi[2]-.006))return;
      const toggle=links.get(id)?.get(-1155218);
      if(toggle!=null)flag(toggle);
      for(const loop of cut.loops){
        if(loop.length!==2||!loop.every(e=>e.center&&close(Math.abs(e.sweep),Math.PI)))return;
        const {center:[x,y],radius:r}=loop[0];
        const radius=radialLabel(cut,r)||fixed(r);
        const cx=cutterAxis(cut,0,x,r,radius),cy=cutterAxis(cut,1,y,r,radius);
        cutters.push({toggle,cx,cy,radius});
      }
    }
    const visible=links.get(row.id)?.get(-1006205);
    if(visible!=null)flag(visible);
    return {id:row.id,visible,moves:[],section(v){
      const loops=paths.map(fn=>fn(v)),holes=[],rim=[];
      const [min,max]=box(loops[0].map(p=>[...p,0]));
      for(const cut of cutters){
        if(v.get(cut.toggle)===0)continue;
        const x=cut.cx(v),y=cut.cy(v),r=cut.radius(v);
        if(!(r>0))throw Error("Hole diameter must be positive");
        if(holes.some(([a,b,t])=>close(x,a)&&close(y,b)&&close(r,t)))continue;
        if(x+r<=min[0]||x-r>=max[0]||y+r<=min[1]||y-r>=max[1])continue;
        if([...holes,...rim].some(([a,b,t])=>Math.hypot(x-a,y-b)<=r+t))
          throw Error("Overlapping holes. Check the diameter and spacing.");
        const ring=circle(x,y,r);
        if(section.loops[0].length===2){
          const R=(max[0]-min[0])/2,d=Math.hypot(x-(min[0]+max[0])/2,y-(min[1]+max[1])/2);
          if(d>=R+r)continue;
          if(d+r>=R){rim.push([x,y,r]);continue}
        }
        if(!ring.every(([u,w])=>{
          let inside=false;
          loops[0].forEach(([a,b],i)=>{
            const [c,d]=loops[0][(i+1)%loops[0].length];
            if((b>w)!==(d>w)&&u<a+(c-a)*(w-b)/(d-b))inside=!inside;
          });
          return inside;
        })){
          const trimmed=notch(loops[0],x,y,r);
          if(!trimmed)throw Error("A hole crosses the profile edge. Check diameter and spacing.");
          rim.push([x,y,r]);loops[0]=trimmed;continue;
        }
        holes.push([x,y,r]);loops.push(ring);
      }
      if(rim.length&&section.loops[0].length===2)loops[0]=trimDisc(loops[0],rim);
      return {...extrudeSection(loops,0,height(v)),holes,contours:loops};
    }};
  }

  // A circular cutter is locked to the cable centre and the radius datum.
  // Reparameterize the contact arc up to its intersection with the top face.
  function saddle(row,pts){
    if(row.kind!=="GeomCombination")return;
    const [lo,hi]=box(pts);
    if(!close(lo[1],-hi[1]))return;
    for(const d of dims){
      if(d.kind!=="Radial"||d.references?.length!==1)continue;
      const refs=locks.get(d.references[0])||[];
      const centre=refs.map(id=>planeMoves.get(id)).find(r=>r?.axis===2);
      if(!centre||!refs.some(id=>planeMoves.get(id)?.key===d.label_id))continue;
      const r=d.value_mm,z=centre.at;
      if(!(r>0&&z>hi[2]&&z-hi[2]<r&&z-r>lo[2])||!matches(base.get(d.label_id),r))continue;
      const angle=Math.acos((z-hi[2])/r);
      const u=pts.map(([,y,h])=>close(Math.hypot(y,h-z),r)?Math.atan2(y,z-h)/angle:null);
      if(u.filter(q=>q!=null).length<10||![-1,0,1].every(t=>u.some(q=>q!=null&&close(q,t))))continue;
      const radius=read(d.label_id),height=read(centre.key);
      return {id:row.id,moves:[],saddle:{z,r,radius,height},section(v){
        const R=radius(v),Z=height(v),a=Math.acos((Z-hi[2])/R);
        if(!Number.isFinite(a)||Z-R<=lo[2]||Z<hi[2])throw Error("Cut outside the supported saddle range.");
        return {points:pts.map((p,i)=>u[i]==null?p:[p[0],R*Math.sin(a*u[i]),Z-R*Math.cos(a*u[i])])};
      }};
    }
  }
  const rules=new Map();
  for (const row of scene.candidates) {
    if (!["Extrusion","FamilyInstance","GeomCombination"].includes(row.kind)||row.construction_operand) continue;
    const pts=scene.meshes[row.id]?.[0];
    if (!pts?.length) continue;
    if(row.kind!=="FamilyInstance"){
      const before=[new Set(controls),new Set(driven)];
      const section=sectionRule(row,pts)||saddle(row,pts);
      if(section){rules.set(row.id,section);continue}
      for(const id of controls)if(!before[0].has(id))controls.delete(id);
      for(const id of driven)if(!before[1].has(id))driven.delete(id);
      if(row.kind==="GeomCombination")continue;
    }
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
    changes.rotation=angleLines.get(f.line_hosts?.[row.id]);
    if(selector!=null&&f.line_symbols?.[base.get(selector)]&&row.basis_rows){
      changes.symbol=selector;
    }
    let active=changes.visible!=null||!!changes.rotation||changes.symbol!=null;
    if (nested) {
      const toggle=one([...map].filter(([key,id])=>key>0&&params.get(id)?.values.some(v=>v.boolean!=null)&&
        row.instance_parameters?.some(p=>p.id===key&&p.group?.includes(":visibility-")&&p.value===1&&
        /^(show part|show component|toon onderdeel)$/i.test(p.name?.replaceAll("_"," ")))).map(([,id])=>id));
      if(toggle!=null){changes.component=toggle;flag(toggle);active=true}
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
        const host=map.get(-1001364);
        const shift=host!=null&&matches(base.get(host),origin[2])?read(host):coordinate(2,origin[2]);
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
    if(nested&&planar&&row.parent==null&&moves[2]==null){
      const host=map.get(-1001364);
      if(host!=null&&matches(base.get(host),origin[2])){
        const offset=read(host);
        moves[2]=v=>offset(v)-origin[2];active=true;
      }
    }
    if (active) {
      Object.assign(changes,{levels:z,lo,hi,sign});
      rules.set(row.id,changes);
    }
  }
  // The opposing contact surface belongs to a translated nested instance.
  // Use its own rim elevation, since the two halves can have a clearance.
  for(const source of [...rules.values()].filter(r=>r.saddle)){
    const {z,r,radius,height}=source.saddle;
    for(const rule of rules.values()){
      if(!rule.pts||!rule.moves[2]||rows.get(rule.id)?.kind!=="FamilyInstance")continue;
      const selected=rule.pts.map(([,y,h])=>h>z&&close(Math.hypot(y,h-z),r));
      const arc=rule.pts.filter((p,j)=>selected[j]);
      if(arc.length<10||arc.length>4096)continue;
      const rim=Math.min(...arc.map(p=>p[2])),angle=Math.acos((rim-z)/r);
      if(!(angle>0))continue;
      const u=rule.pts.map(([,y,h],j)=>selected[j]?Math.atan2(y,h-z)/angle:null);
      if(![-1,0,1].every(t=>u.some(q=>q!=null&&close(q,t))))continue;
      rule.mating={height,radius,rim,u};
    }
  }
  // A nested fastener may have no mesh of its own. Its two bearing faces
  // are the linked host offset and the offset minus the clamped thickness.
  // Match the spacer, upper washer and headed shaft before moving children.
  for(const parent of scene.candidates){
    const map=links.get(parent.id),selector=f.type_selectors?.[parent.id];
    if(parent.kind!=="FamilyInstance"||scene.meshes[parent.id]||!map||selector==null||
       !parent.origin_mm||!close(parent.basis_rows?.[2]?.[2],1))continue;
    const host=map.get(-1001364),seat=parent.origin_mm[2];
    if(!matches(base.get(host),seat))continue;
    const thickness=one([...map].filter(([key,id])=>key>0&&numbers.includes(params.get(id))&&
      parent.instance_parameters?.some(p=>p.id===key&&matches(p.value_mm,base.get(id)))).map(([,id])=>id));
    const grip=base.get(thickness);
    if(!(grip>0))continue;
    const children=scene.candidates.filter(r=>r.parent===parent.id&&scene.meshes[r.id]);
    if(children.length<4||!children.every(r=>close(r.basis_rows?.[2]?.[2],-1)&&
       r.origin_mm?.slice(0,2).every((x,j)=>close(x,parent.origin_mm[j]))))continue;
    const parts=children.map(r=>({r,z:[...new Set(scene.meshes[r.id][0].map(p=>p[2]))].sort((a,b)=>a-b)}));
    const low=seat-grip;
    const washer=parts.find(({z})=>z.length===2&&close(z[0],seat));
    const shaft=parts.find(({z})=>z.length===3&&z[0]<low&&close(z[1],washer?.z[1]));
    if(!shaft||!parts.some(({z})=>z.length===2&&close(z[0],low)&&close(z[1],seat))||
       !parts.some(({z})=>z.length===2&&close(z[1],low)))continue;
    const shank=shaft.z[1]-shaft.z[0],local=f.nested_lengths?.[base.get(selector)];
    const lengths=Object.keys(local||{}).filter(k=>close(local[k],shank));
    if(!lengths.length||[...table.values()].some(t=>{
      const slots=f.nested_lengths[t.get(selector)];
      return !slots||lengths.some(k=>!matches(slots[k],slots[lengths[0]]));
    }))continue;
    const top=read(host),depth=read(thickness),visible=map.get(-1006205);
    if(visible!=null)flag(visible);
    for(const {r,z} of parts){
      const offset=v=>top(v)-seat;
      const bottom=v=>offset(v)+grip-depth(v);
      const levels=z.map(x=>{
        if(close(x,shaft.z[0])&&r===shaft.r){
          return v=>x+offset(v)+shank-f.nested_lengths[v.get(selector)][lengths[0]];
        }
        return v=>x+(x<=low+.006?bottom(v):offset(v));
      });
      rules.set(r.id,{id:r.id,pts:scene.meshes[r.id][0],origin:r.origin_mm,moves:[],levels:z,z:levels,
        sign:1,component:visible});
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
  // Two perpendicular, endpoint-driven arrays in a wire or strip basket.
  // Infer the section and bend from member extents and shared associations.
  function basket(){
    const sets=(f.linear_arrays||[]).filter(a=>a.members?.length>2);
    if(sets.length!==2)return;
    const origin=id=>rows.get(id)?.origin_mm;
    const group=j=>sets.find(a=>a.members.every(id=>origin(id)&&scene.meshes[id])&&
      origin(a.members.at(-1))[j]>origin(a.members[0])[j]+.01);
    const ribs=group(0),rails=group(1);
    if(!ribs||!rails||ribs===rails)return;
    const [rib]=ribs.members,[rail]=rails.members;
    const [low,high]=box(scene.meshes[rib][0]),t=high[0]-low[0];
    const w=high[1]-low[1],h=high[2]+t/2,L=origin(ribs.members.at(-1))[0]+t/2;
    const R=w/2-t/2+origin(rail)[1];
    if(!close(low[0],0)||!close(low[2],0)||!close(low[1]+high[1],0)||!close(origin(rib)[0],t/2)||
       !close(origin(rail)[2],t/2)||!close(origin(rails.members.at(-1))[1],-origin(rail)[1]))return;
    const cross=[...(links.get(rib)?.values()||[])],long=[...(links.get(rail)?.values()||[])];
    const key=(list,x)=>one(list.filter(id=>numbers.includes(params.get(id))&&matches(base.get(id),x)));
    const shape=one(cross.filter(id=>long.includes(id)&&params.get(id)?.storage==="Integer"));
    const ids=[key(cross,w),key(cross,h),key(cross,t),key(cross,R),key(long,L),shape,ribs.count_id,rails.count_id];
    if(ids.includes(undefined)||!long.includes(ids[2])||base.get(shape)!==2||
       !sets.every(a=>a.members.length===base.get(a.count_id)))return;
    const sides=scene.candidates.filter(r=>r.type_id===rows.get(rail).type_id&&!rails.members.includes(r.id));
    if(sides.length!==4||!sides.every(r=>r.origin_mm&&close(Math.abs(r.origin_mm[1]),(w-t)/2)&&
        matches(r.origin_mm[2],base.get(links.get(r.id)?.get(-1001364)))))return;
    const getters=ids.map(read);
    for(const s of sides)flag(links.get(s.id).get(-1001364));
    function sweep(path,round,r){
      const section=round?circle(0,0,r):[[-r,-r],[r,-r],[r,r],[-r,r]];
      const points=[],faces=[],n=section.length;
      for(const [x,y,z,ny,nz] of path){
        const k=points.length;
        for(const [u,v] of section)points.push(ny==null?[x,y+u,z+v]:[x+u,y+ny*v,z+nz*v]);
        if(k)for(let i=0;i<n;i++){
          const a=k+i,b=k+(i+1)%n;faces.push([a-n,b-n,b,a]);
        }
      }
      const top=points.length-n;
      faces.push(section.map((_,i)=>n-1-i),section.map((_,i)=>top+i));
      return {points,faces};
    }
    return (values,parts,copies)=>{
      const [width,height,size,bend,length,style,n,m]=getters.map(fn=>fn(values));
      const r=size/2,edge=width/2-r,bottom=edge-bend,top=height-r;
      if(![n,m].every(q=>Number.isInteger(q)&&q>=2&&q<=256)||![1,2].includes(style)||
         !(length>size&&r>0&&bend>r&&bottom>0&&top>bend+r))throw Error("Check basket size, style and spacing.");
      function place(id,point,mesh,index){
        const delta=point.map((x,j)=>x-origin(id)[j]);
        if(index==null)parts.set(id,{...mesh,delta,hidden:false,ownHidden:false});
        else copies.push({...mesh,source:id,index,origin:point,hidden:false});
      }
      function distribute(a,count,make){
        const ids=a.members;
        for(let i=0;i<count;i++){
          const id=i===count-1?ids.at(-1):i<ids.length-1?ids[i]:null;
          const [point,mesh]=make(i/(count-1));
          place(id??ids[0],point,mesh,id==null?i+1:null);
        }
        for(const id of ids.slice(count-1,-1)){
          parts.set(id,{points:scene.meshes[id][0],delta:[0,0,0],hidden:true,suppressed:true});
        }
      }
      distribute(ribs,n,fraction=>{
        const x=r+fraction*(length-size),path=[[x,-edge,top,-1,0]];
        const segments=style===1?6:Math.max(2,Math.ceil(Math.PI/(4*Math.acos(1-Math.min(1,1/bend)))));
        if(segments>64)throw Error("Bend radius exceeds the preview limit");
        for(const side of [-1,1])for(let i=0;i<=segments;i++){
          const a=(side<0?i:segments-i)*Math.PI/(2*segments),ny=side*Math.cos(a),nz=-Math.sin(a);
          path.push([x,side*bottom+bend*ny,r+bend+bend*nz,ny,nz]);
        }
        path.push([x,edge,top,1,0]);
        return [[x,0,0],sweep(path,style===1,r)];
      });
      const straight=(y,z)=>sweep([[0,y,z],[length,y,z]],style===1,r);
      distribute(rails,m,fraction=>{
        const y=(2*fraction-1)*bottom;
        return [[0,y,r],straight(y,r)];
      });
      for(const row of sides){
        const y=Math.sign(row.origin_mm[1])*edge,z=values.get(links.get(row.id).get(-1001364));
        place(row.id,[0,y,z],straight(y,z));
      }
    };
  }
  const solveBasket=basket();
  for(const a of f.linear_arrays||[]){
    if(a.members)continue;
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
  // A bolted tubular support can be the document root, or a shared symbol
  // with associations on its type. Resolve both into the same local frame.
  function supportFrame(host){
    const keys=new Map();
    for(const p of params.values()){
      if(!host)keys.set(p.support_role||p.name,p.id);
      else for(const l of p.links)if(l.owner===host.type_id)keys.set(l.target_name,p.id);
    }
    const group=scene.candidates.filter(r=>r.kind==="FamilyInstance"&&
      (r.parent??null)===(host?.id??null)&&r.origin_mm&&scene.meshes[r.id]);
    const inst=(r,key)=>r?.instance_parameters?.find(p=>p.name===key)?.value_mm;
    const tube=group.find(r=>inst(r,"HOOGTE BUIS")!=null);
    const strip=group.find(r=>inst(r,"AARDSTRIP LENGTE STAANDER")!=null);
    const H="Staalconstructie hoogte",D="Ronde buis diameter",W="Ronde buis dikte";
    const B="VP hoogte",T="TP hoogte",C="UPN160 correctie afstand";
    const initial=k=>base.get(keys.get(k));
    if(!tube||!strip||![H,D,W,B,T,C,"VP lengte","VP breedte","UPN160 offset"].every(k=>Number.isFinite(initial(k)))||
       !close(tube.origin_mm[2],initial(B))||!close(tube.basis_rows?.[2]?.[2],1)||
       !close(inst(tube,"HOOGTE BUIS"),initial(H)-initial(B)-initial(T))||
       !close(inst(tube,"DIAMETER BUIS"),initial(D))||
       !close(strip.origin_mm[1],-initial(D)/2+initial(C)-inst(strip,"AARDSTRIP BREEDTE")))return;
    const saved=new Map(group.map(r=>[r.id,scene.meshes[r.id]]));
    const s=inst(strip,"AARDSTRIP LENGTE STAANDER");
    const slot=initial(D)/2-initial(C), offset=initial("UPN160 offset");
    const series=new Map();
    for(const r of group){
      const [x,y,z]=r.origin_mm;
      if(!close(x,0)||z<strip.origin_mm[2]||!(close(y,-slot)||close(y,strip.origin_mm[1]-inst(strip,"AARDSTRIP DIKTE"))))continue;
      if(!series.has(r.type_id))series.set(r.type_id,[]);
      series.get(r.type_id).push(r);
    }
    const runs=[...series.values()].map(a=>a.sort((a,b)=>a.origin_mm[2]-b.origin_mm[2])).filter(a=>
      a.length>=3&&Math.abs(a[0].origin_mm[2]-offset)<100&&a.every((r,i)=>
        close(r.origin_mm[2],a[0].origin_mm[2]+i*(a[1].origin_mm[2]-a[0].origin_mm[2]))));
    if(runs.length!==2)return;
    const pitch=runs[0][1].origin_mm[2]-runs[0][0].origin_mm[2];
    if(pitch<=0||runs.some(a=>a.length!==Math.round(s/pitch)||!close(a[1].origin_mm[2]-a[0].origin_mm[2],pitch)))return;
    const members=new Set(runs.flat());
    const equipment=host?scene.candidates.filter(r=>!r.parent&&r!==host&&
      close(r.origin_mm?.[2],initial(H))&&f.type_selectors?.[r.id]!=null):[];
    for(const r of equipment){
      const key=links.get(r.id)?.get(-1001364);
      if(key!=null)flag(key);
    }
    for(const [name,id] of keys)if([H,D,W,B,T,C,"UPN160 offset"].includes(name)||
      /^(VP |TP |Afwatering|Aardkabel |Afstand .*aarding|Afstand kortsluit|Aardingsgat)/.test(name))flag(id);
    return (v,parts,copies)=>{
      const value=k=>v.get(keys.get(k)),change=k=>value(k)-initial(k);
      const h=value(H),b=value(B),t=value(T),R=value(D)/2,w=value(W);
      const count=Math.round((s+change(H))/pitch),dy=slot-R+value(C);
      if(!(h>b+t&&t>0&&b>0&&R>w&&w>0&&count>=2&&count<=100))throw Error("Check support height, plate thickness and tube dimensions.");
      const shift=(points,d)=>points.map(p=>p.map((x,j)=>x+d[j]));
      function section(loops,z0,z1,holes=[]){
        return {...extrudeSection(loops,z0,z1),contours:loops,holes};
      }
      // Half-circle chord budget for the support sections (~1.6 mm sag).
      const segments=r=>2*Math.max(12,Math.ceil(Math.sqrt(r)*.88));
      function plate(top,round){
        const prefix=top?"TP ":"VP ",a=value(prefix+"breedte")/2,l=value(prefix+"lengte")/2;
        const x=value(prefix+"h.o.h. gaten breedte")/2,y=value(prefix+"h.o.h. gaten lengte")/2;
        const radius=value(prefix+"diameter boutgaten")/2;
        const outer=value("TP rond diameter")/2,bolt=value("TP rond diameter gaten h.o.h.")/2;
        const holes=[];
        function cut(u,v,r){
          if(![u,v,r].every(Number.isFinite)||r<=0)throw Error("Invalid plate opening");
          if(holes.some(([x,y,d])=>Math.hypot(u-x,v-y)+r<=d+.001))return;
          if(holes.some(([x,y,d])=>Math.hypot(u-x,v-y)<r+d)||
             (round?Math.hypot(u,v)+r>=outer:Math.abs(u)+r>=a||Math.abs(v)+r>=l))
            throw Error("Check hole diameters and edge distances.");
          holes.push([u,v,r]);
        }
        if(value("Afwateringsgaten")){
          for(const sign of [-1,1])cut(sign*value("Afwatering gaten h.o.h. breedte")/2,
            sign*value("Afwatering gaten h.o.h. lengte")/2,value("Afwatering gaten diameter")/2);
        }
        let rim;
        if(round){
          rim=circle(0,0,outer,segments(outer));
          for(const [u,v] of circle(0,0,bolt,8))cut(u,v,radius);
        }else{
          const corner=inst(group.find(r=>inst(r,"Radius afschuining")!=null),"Radius afschuining");
          if(!(Math.min(a,l)>corner&&corner>0))throw Error("Check plate corner radius.");
          rim=[];
          for(let j=0;j<4;j++){
            const sx=j===0||j===3?1:-1,sy=j<2?1:-1;
            for(let i=0;i<=6;i++){
              const theta=(6*j+i)*tau/24;
              rim.push([sx*(a-corner)+corner*Math.cos(theta),sy*(l-corner)+corner*Math.sin(theta)]);
            }
            cut(sx*x,sy*y,radius);
          }
          // The earthing hole stays on a fixed datum, even on smaller plates.
          if(top&&value("Aardingsgat doorlussing")&&a>218&&l>143){
            const j=holes.findIndex(([x,y,d])=>Math.hypot(x-225,y+150)<d+7);
            if(j<0)cut(225,-150,7);
            else{
              const rings=holes.map(([x,y,d])=>circle(x,y,d));
              rings[j]=trimDisc(rings[j],[[225,-150,7]],true);
              return section([rim,...rings],h-t,h);
            }
          }
        }
        return section([rim,...holes.map(([x,y,r])=>circle(x,y,r))],top?h-t:0,top?h:b,holes);
      }
      for(const r of group){
        const id=r.id,[pts,faces]=saved.get(id),[x,y,z]=r.origin_mm;
        const part=parts.get(id)||{};
        const [lo,hi]=box(pts);
        let mesh={points:pts,faces},d=[0,0,0];
        if(r===tube){
          mesh=section([circle(0,0,R,segments(R)),circle(0,0,R-w,segments(R-w))],b,h-t,[[0,0,R-w]]);
        }else if(close(z,initial(H))||close(z,0)){
          const top=z>0;
          if(inst(r,"Radius afschuining")!=null&&inst(r,"LENGTE")!=null)mesh=plate(top,false);
          else if(inst(r,"TP diameter")!=null)mesh=plate(true,true);
          else if(top&&close(hi[2]-lo[2],initial(T)))
            mesh.points=pts.map(([x,y,z])=>[x,y,h+(z-hi[2])*t/initial(T)]);
          if(host&&top&&value("TP nummer")!==initial("TP nummer")){
            const alt=f.support_plates?.[value("TP nummer")];
            if(!alt)throw Error("This plate type has no saved section.");
            const [vertices,polys]=alt.mesh,[low,high]=box(vertices);
            const body=value("TP nummer")===3?plate(true,true):{
              points:vertices.map(([x,y,z])=>[x*alt.sign,-y*alt.sign,h-(z-low[2])*t/(high[2]-low[2])]),faces:polys};
            copies.push({...body,source:id,type_id:alt.id,label:alt.name,index:1,origin:[x,y,h],hidden:!!part.hidden,ownHidden:false});
            part.suppressed=part.hidden=true;
          }
        }else if(r===strip){
          mesh.points=pts.map(([x,y,z])=>[x,y,z+change(H)*(z-lo[2])/s]);d[1]=dy;
        }else if(z<strip.origin_mm[2]-.01){
          d[2]=change(B);
          const j=Math.abs(x)>Math.abs(y)?0:1;
          d[j]=Math.sign(r.origin_mm[j])*change(j?"VP lengte":"VP breedte")/2;
        }else{
          d[1]=dy;
          if(members.has(r))d[2]=change("UPN160 offset");
          for(const name of keys.keys()){
            if(!/^Afstand (kortsluit|vereffenings)/.test(name)||!close(x,0)||members.has(r))continue;
            const distance=initial(name)-z;
            if(close(distance,0)||name.startsWith("Afstand kortsluit")&&[100,200].some(t=>close(t,distance)))d[2]=change(name);
          }
        }
        // Between the two straight legs of a bent cable the whole elbow
        // translates rigidly. Preserve the end profiles and the bend radius.
        if(inst(r,"L1")!=null&&inst(r,"L2")!=null){
          const prefix=z<strip.origin_mm[2]?"Aardkabel VP lengte ":"Aardkabel aardstrip lengte ";
          const a=change(prefix+"1"),b=change(prefix+"2");
          const axis=r.basis_rows.map(row=>row[2]);
          if(Number.isFinite(a+b)&&close(axis[2],-Math.SQRT1_2)){
            const cap=pts.map(p=>Math.abs(dot(axis,p.map((x,j)=>x-r.origin_mm[j])))<.01);
            if(cap.some(Boolean))mesh.points=pts.map((p,i)=>p.map((x,j)=>x+(cap[i]?0:a*axis[j])-
              (j===2&&close(p[2],lo[2])?b:0)));
          }
        }
        Object.assign(part,mesh,{points:shift(mesh.points,d),delta:d});
        parts.set(id,part);
      }
      for(const run of runs){
        // A shared host retains its end member when regenerating the middle.
        const first=run[0],source=parts.get(first.id),last=run.at(-1);
        for(let i=0;i<run.length;i++){
          const part=parts.get(run[i].id);
          if(host&&run[i]===last){
            const dz=(count-run.length)*pitch;
            part.points=shift(part.points,[0,0,dz]);part.delta[2]+=dz;
          }else if(i>=count-Number(!!host))part.suppressed=part.hidden=true;
        }
        for(let i=run.length-Number(!!host);i<count-Number(!!host);i++){
          const dz=i*pitch,origin=first.origin_mm.map((x,j)=>x+source.delta[j]+(j===2?dz:0));
          copies.push({...source,points:shift(source.points,[0,0,dz]),source:first.id,index:i+1,origin});
        }
      }
      for(const r of equipment){
        const key=links.get(r.id)?.get(-1001364);
        const dz=change(H)+(key==null?0:v.get(key)-base.get(key));
        for(const [id,p] of parts)if(id===r.id||rows.get(id).parent===r.id){
          p.points=shift(p.points,[0,0,dz-p.delta[2]]);p.delta[2]=dz;
        }
      }
    };
  }
  const frames=[supportFrame(null),...scene.candidates.filter(r=>!r.parent&&links.has(r.type_id)).map(supportFrame)].filter(Boolean);
  if ((!rules.size&&!spans.length&&!angleLines.size&&!frames.length)||!controls.size) return null;
  // Propagate placement and visibility through the nested instance hierarchy.
  for (const r of scene.candidates) {
    if(r.parent==null||!scene.meshes[r.id]||rules.has(r.id)) continue;
    rules.set(r.id,{id:r.id,pts:scene.meshes[r.id][0],moves:[],origin:r.origin_mm||[0,0,0]});
  }
  function calculate(values,edits,readouts=true) {
    const changed=new Set(),pending=new Set();
    for(const [key,value] of Object.entries(edits)){
      const id=Number(key);
      if(!controls.has(id)||!Number.isFinite(value)||Math.abs(value)>1e7)throw Error("Invalid preview value");
      if(counts.has(id)&&(!Number.isInteger(value)||value<2||value>100))throw Error("Enter a whole number from 2 to 100.");
      if(params.get(id).storage==="Integer"&&!Number.isInteger(value))throw Error("Enter a whole number.");
      if(params.get(id).values.some(v=>v.boolean!=null)&&value!==0&&value!==1)throw Error("Expected Yes or No");
      if(params.get(id).values.some(v=>v.degrees!=null)){
        if(value<0||value>=360)throw Error("Choose an angle from 0 to less than 360 degrees.");
        values.set(id,value*Math.PI/180);
      }else values.set(id,value);
      changed.add(id);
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
          case "^":answer=Math.pow(a,b);break;
          case "neg":answer=-a;break;case "()":answer=a;break;
          case "sin":answer=Math.sin(a);break;case "cos":answer=Math.cos(a);break;
          case "tan":answer=Math.tan(a);break;case "sqrt":answer=Math.sqrt(a);break;
          case "roundup":answer=Math.sign(a)*Math.ceil(Math.abs(a));break;
          case "<":answer=+(a<b);break;case ">":answer=+(a>b);break;
          case "=":answer=+(Math.abs(a-b)<1e-8);break;
          case "if":answer=a?b:c;break;case "not":answer=+!a;break;
          case "and":answer=+args.every(Boolean);break;case "or":answer=+args.some(Boolean);break;
          default:throw Error("Unsupported operation in "+p.name)
        }
        if(!Number.isFinite(answer))throw Error("Outside the formula domain of "+p.name);
        stack.push(answer);
      }
      if(stack.length!==1||!Number.isFinite(stack[0]))throw Error("Cannot recalculate "+p.name);
      values.set(id,stack[0]);changed.add(id);
    }
    for(const id of driven)visit(id);
    // Include independent numeric readouts such as a doubled input length.
    // Omit unsupported readouts rather than showing stale saved values.
    if(readouts&&changed.size)for(const p of params.values()){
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
      if(rule.section){
        const ownHidden=values.get(rule.visible)===0;
        const part={...rule.section(values),delta,ownHidden,hidden:ownHidden};
        parts.set(id,part);busy.delete(id);return part;
      }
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
        if(rule.cut){
          const r=rule.cut.diameter(values)/2, y=p[1]-rule.origin[1];
          if(!(r>Math.abs(y))||rule.origin[0]+r>=rule.hi[0])throw Error("Diameter outside the supported cut range");
          const surface=rule.origin[0]+Math.sqrt(r*r-y*y);
          p[0]=rule.cut.mask[i]?surface:Math.max(p[0],surface);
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
      if(rule.mating){
        const {height,radius,rim,u}=rule.mating,R=radius(values),Z=height(values);
        const a=Math.acos((rim+delta[2]-Z)/R);
        if(!Number.isFinite(a))throw Error("Check clearance between the two halves.");
        points.forEach((p,i)=>{
          if(u[i]!=null){p[1]=R*Math.sin(a*u[i]);p[2]=Z+R*Math.cos(a*u[i])}
        });
      }
      if(rule.rotation||rule.symbol!=null){
        if(rule.symbol!=null&&base.get(rule.symbol)!==values.get(rule.symbol)){
          const mesh=f.line_symbols[values.get(rule.symbol)];
          if(!mesh)throw Error("No saved geometry for this nested symbol.");
          const basis=rows.get(id).basis_rows;
          points=mesh[0].map(p=>basis.map((axis,j)=>dot(axis,p)+rule.origin[j]+delta[j]));
          faces=mesh[1];
        }
        if(rule.rotation){
          const {mid,turn}=rule.rotation;
          points=points.map(p=>rotate(p,mid,turn(values)));
        }
      }
      const ownHidden=values.get(rule.visible)===0;
      const disabled=values.get(rule.component)===0;
      const suppressed=!points.length||disabled;
      // An empty symbol suppresses only its own faces. A visibility switch
      // on that same symbol still hides the entire occurrence tree.
      const inherited=!!(parent?.branchHidden??parent?.hidden)||ownHidden||disabled;
      const part={points,faces,delta,ownHidden,suppressed,branchHidden:inherited,hidden:inherited||suppressed};
      parts.set(id,part);busy.delete(id);return part
    }
    for(const id of rules.keys())build(id);
    const copies=[];
    for(const frame of frames)frame(values,parts,copies);
    let childPoints=0;
    for(const [id,rule] of rules){
      const selected=values.get(rule.symbol),children=f.symbol_children?.[selected];
      if(!children||selected===base.get(rule.symbol))continue;
      const parent=parts.get(id),basis=rows.get(id).basis_rows;
      const world=p=>basis.map((axis,j)=>dot(axis,p)+rule.origin[j]+parent.delta[j]);
      function place(child,transform){
        const symbol=f.child_symbols[child.id];
        if(!symbol||(childPoints+=symbol.mesh[0].length)>1000000)throw Error("Nested symbol unavailable or too large.");
        const apply=p=>transform(child.basis.map((axis,j)=>dot(axis,p)+child.origin[j]));
        copies.push({source:id,type_id:child.id,origin:transform(child.origin),label:symbol.name,
          points:symbol.mesh[0].map(apply),faces:symbol.mesh[1],hidden:parent.branchHidden,ownHidden:false});
        for(const sub of child.children||[])place(sub,apply);
      }
      for(const child of children)place(child,world);
    }
    solveBasket?.(values,parts,copies);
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
    return {parts,values,changed,copies,...solveReferences(values)}
  }
  // Invert displacement on the local, monotone branch. Travel is measured
  // in multiples of the projected tangent, not in input millimetres. Reject
  // a reversal, invalid domain or jump instead of seeking a different root.
  function inverseTravel(start,angular,displacement){
    return travel=>{
      if(!Number.isFinite(travel))throw Error("Invalid drag distance.");
      if(Math.abs(travel)<1e-8)return start;
      const direction=Math.sign(travel),goal=Math.abs(travel);
      const cap=angular?2:Math.max(1,start*.125);
      const limit=direction>0?(angular?359.999:1e7)-start:start-(angular?0:.1);
      const tolerance=1e-7*Math.max(1,goal);
      let lo=0,low=0,hi=0,high=0,step=Math.min(cap,goal*.5);
      const at=t=>start+direction*t;
      function measure(t){
        try{return direction*displacement(at(t))}catch{return NaN}
      }
      for(let i=0;i<64;i++){
        hi=Math.min(limit,lo+step);
        if(hi<=lo)break;
        high=measure(hi);
        if(!Number.isFinite(high)||high<=low){step/=2;continue}
        if(Math.abs(high-goal)<tolerance)return at(hi);
        if(high>goal){
          for(let j=0;j<40;j++){
            const mid=(lo+hi)/2,y=measure(mid);
            if(!Number.isFinite(y)||y<low-tolerance||y>high+tolerance)break;
            if(Math.abs(y-goal)<tolerance)return at(mid);
            if(y<goal){lo=mid;low=y}else{hi=mid;high=y}
          }
          break;
        }
        lo=hi;low=high;step=Math.min(cap,step*2);
      }
      throw Error("No continuous solution for this position.");
    };
  }
  // A fixed reference position may correspond to several inputs. Search
  // separately from dragging so a gesture never silently changes branches.
  // Minimize the full 3D error, not just its projection onto the screen.
  function matchingInputs(start,angular,offset){
    const lower=angular?0:.1,upper=angular?359.999999:Math.min(1e7,Math.max(500,4*start));
    let budget=1200;
    const residual=x=>{
      if(--budget<0)return Infinity;
      try{return Math.hypot(...offset(x))}catch{return Infinity}
    };
    const roots=[start],tolerance=1e-6;
    function accept(x){
      if(!Number.isFinite(x))return;
      if(angular&&x>360-1e-5&&residual(0)<=tolerance)x=0;
      if(roots.some(r=>Math.abs(r-x)<1e-4)||!(residual(x)<=tolerance))return;
      // Do not list arbitrary points along a constant, clipped interval.
      const h=Math.max(.001,Math.abs(x)*1e-5);
      if(residual(x-h)<1e-9||residual(x+h)<1e-9)return;
      roots.push(x);
    }
    const grid=new Set([lower,upper,start]);
    const n=angular?180:128;
    for(let i=1;i<n;i++)grid.add(lower+(upper-lower)*i/n);
    for(let h=.001;h<(upper-lower)/n*2;h*=2){
      if(start-h>lower)grid.add(start-h);
      if(start+h<upper)grid.add(start+h);
    }
    const xs=[...grid].sort((a,b)=>a-b),ys=xs.map(residual);
    for(let i=0;i<xs.length&&roots.length<12;i++){
      const left=ys[i-1]??Infinity,right=ys[i+1]??Infinity;
      if(!Number.isFinite(ys[i])||ys[i]>left||ys[i]>right||ys[i]===left&&ys[i]===right)continue;
      if(xs[i]===start)continue;
      let a=xs[i-1]??lower,b=xs[i+1]??upper;
      if(ys[i]===0){accept(xs[i]);continue}
      // A bounded minimum also finds repeated roots without a sign change.
      const phi=(Math.sqrt(5)-1)/2;
      let x=b-phi*(b-a),y=a+phi*(b-a),fx=residual(x),fy=residual(y);
      for(let j=0;j<64&&b-a>1e-10;j++){
        if(fx<fy){b=y;y=x;fy=fx;x=b-phi*(b-a);fx=residual(x)}
        else{a=x;x=y;fx=fy;y=a+phi*(b-a);fy=residual(y)}
      }
      accept(fx<fy?x:y);
    }
    return roots.map(x=>x===start?x:Number(x.toFixed(9))).sort((a,b)=>a-b);
  }
  // Retain every independent input which can move a reference. A two-input
  // formula is only inverted after the user picks which input may change.
  function referenceOptions(current=base){
    const choices=new Map(),limits=new Map(),memo=new Map(),nonlinear=new Set();
    function register(id,end,driver){
      const token=id+":"+end;
      if(!choices.has(token))choices.set(token,[]);
      choices.get(token).push({id,end,...driver});
    }
    const union=sets=>new Set(sets.flatMap(s=>[...s]));
    function sources(id,depth=0){
      if(memo.has(id))return memo.get(id);
      const p=params.get(id);
      if(!p||depth>32||p.reporting)return null;
      if(controls.has(id))return new Set(p.values.some(v=>v.value_mm!=null||v.degrees!=null)?[id]:[]);
      if(!p.calculation?.length)return p.storage==="Integer"&&!p.formula?new Set():null;
      const refs=p.calculation.filter(([op])=>op==="ref").map(([,key])=>key);
      if(!p.inputs?.length||p.inputs.some(k=>!refs.includes(k))||refs.some(k=>!p.inputs.includes(k)))return null;
      const input=p.inputs[0],lo=p.calculation[1]?.[1],hi=p.calculation[5]?.[1];
      if(controls.has(input)&&lo>0&&hi>lo&&p.calculation.length===11&&
        [["ref",input],["number",lo],["<",2],["number",lo],["ref",input],
         ["number",hi],[">",2],["number",hi],["ref",input],["if",3],["if",3]]
          .every(([op,n],i)=>p.calculation[i][0]===op&&p.calculation[i][1]===n)){
        limits.set(input,[lo,hi]);return sources(input,depth+1);
      }
      // Only continuous numeric operations are invertible. A switch must
      // have a fixed condition throughout the drag.
      const stack=[];
      memo.set(id,null);
      for(const [op,num] of p.calculation){
        if(op==="number"){stack.push(new Set());continue}
        if(op==="ref"){
          const child=sources(num,depth+1);
          if(!child)return null;
          stack.push(child);continue;
        }
        if(!Number.isInteger(num)||num<=0||num>stack.length)return null;
        const args=stack.splice(-num),[a,b]=args;
        const keys=union(args);
        if(["sqrt","sin","cos","tan","^"].includes(op)||op==="*"&&a.size&&b.size||op==="/"&&b.size){
          for(const k of keys)nonlinear.add(k);
        }else if(op==="if"&&a.size)return null;
        else if(!["()","neg","+","-","*","/","if"].includes(op)){
          if(keys.size||!["<",">","=","not","and","or"].includes(op))return null;
        }
        stack.push(keys);
      }
      if(stack.length!==1)return null;
      memo.set(id,stack[0]);return stack[0];
    }
    const anchored=new Map();
    for(const span of spans){
      if(!span.labelled)continue;
      for(const key of sources(span.key)||[]){
        if(!anchored.has(key))anchored.set(key,new Set());
        anchored.get(key).add(span.a);anchored.get(key).add(span.b);
      }
    }
    // Probe the forward datum solver, holding all other inputs at their
    // current values. This handles paired planes and compound endpoint locks.
    for(const [key,allowed] of anchored){
      if(!Number.isFinite(current.get(key)))continue;
      const range=limits.get(key),angular=params.get(key).values.some(v=>v.degrees!=null);
      const start=current.get(key)*(angular?180/Math.PI:1);
      const curved=nonlinear.has(key)||angular;
      if(curved&&range)continue;
      // Only recompute the datum graph during root finding. Build the full
      // mesh once, after the input has been recovered.
      function sample(input){
        const values=new Map(current);
        calculate(values,{[key]:input},false);
        const traces=solveReferences(values).traces;
        const pt=id=>traces.get(id)?.[0]||origins.get(id);
        for(const s of spans){
          const length=Math.abs(dot(minus(pt(s.a),pt(s.b)),s.normal));
          if(!matches(length,s.labelled?values.get(s.key):s.saved))throw Error("Conflicting constraints");
        }
        return traces;
      }
      const h=curved?(angular ? .001:Math.max(.001,Math.abs(start)*1e-5)):1;
      let zero,moved,back;
      try{
        zero=range?sample(range[0]):solveReferences(current).traces;
        moved=sample((range?range[0]:start)+h);
        if(curved){
          if(start>=h)back=sample(start-h);
          const baseline=sample(start);
          for(const [id,pair] of baseline)if(pair.some((p,j)=>Math.hypot(...minus(p,zero.get(id)[j]))>.006))
            throw Error("Formula differs from the saved reference");
          zero=baseline;
        }
      }catch{continue}
      for(const [id,pair] of moved){
        const plane=planes.has(id);
        if(plane&&!allowed.has(id))continue;
        if(!plane&&(angleLines.has(id)||!locks.get(id)?.some(ref=>allowed.has(ref))))continue;
        for(const end of plane?[-1]:[0,1]){
          const j=Math.max(end,0),origin=zero.get(id)[j];
          let motion=minus(pair[j],back?back.get(id)[j]:origin).map(x=>x/(back?2*h:h));
          // At a turning point the central derivative vanishes. Keep a
          // one-sided grip so the user can move away from the touching root.
          if(curved&&Math.hypot(...motion)<=1e-6&&Math.hypot(...minus(pair[j],origin))>1e-11){
            try{motion=minus(sample(start+1).get(id)[j],origin)}catch{continue}
          }
          if(!(Math.hypot(...motion)>1e-6))continue;
          if(!curved){register(id,end,{key,motion,range});continue}
          const offset=input=>minus(sample(input).get(id)[j],origin);
          const invert=inverseTravel(start,angular,input=>dot(offset(input),motion)/dot(motion,motion));
          const solutions=()=>matchingInputs(start,angular,offset);
          register(id,end,{key,motion,angular,invert,offset,solutions});
        }
      }
    }
    for(const [id,{mid,sign,key}] of angleLines){
      if(!controls.has(key))continue;
      for(const end of [0,1])register(id,end,{key,mid,sign});
    }
    return choices;
  }
  function referenceDrivers(current){
    const drivers=new Map();
    for(const [key,list] of referenceOptions(current))if(list.length===1)drivers.set(key,list[0]);
    return drivers;
  }
  return {types,initial,unique,controls,counts,params,normals,solve,referenceDrivers,referenceOptions};
}
