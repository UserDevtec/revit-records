
// The atlas uses isolated views so different source models never overlap.
function setupCatalog(){
 const cards=info.catalog,host=$("atlas"),toolbar=document.createElement("div");
 host.before(toolbar);toolbar.id="browseAtlas";
 $("scope").hidden=$("level").hidden=true;
 const library=el("dialog","",document.body);library.id="library";
 library.setAttribute("aria-label","Category atlas");
 const bar=el("div","",library);bar.id="libraryBar";
 const heading=el("div","",bar);
 el("h1","Category atlas",heading);
 const categories=new Map(),drawn=new Set();
 for(const r of scene.candidates)if(r.category_id){
  categories.set(r.category_id,r.category);
  if(scene.meshes[r.id])drawn.add(r.category_id)
 }
 const related=new Set(),schematic=new Set();
 const viewIds=c=>c.owner?[c.owner,...c.ids]:c.ids;
 for(const c of cards){
  if(c.owner)related.add(rows.get(c.owner).category_id)
  if(c.diagram)for(const id of c.ids)schematic.add(rows.get(id).category_id)
 }
 const mode=id=>drawn.has(id)?"3D geometry":related.has(id)?"Member geometry":schematic.has(id)?"Diagram":"Data only";
 const summary=el("small",drawn.size+" in 3D · "+related.size+" via members · "+schematic.size+" in diagrams · "+(categories.size-drawn.size-related.size-schematic.size)+" data only",heading);
 summary.title=cards.length+" views across "+categories.size+" category IDs";
 const diagram=el("div","",$("canvas").parentElement);diagram.id="networkDiagram";diagram.hidden=true;
 function drawLinks(card){
  diagram.replaceChildren();diagram.hidden=!card.diagram;
  if(!card.diagram)return;
  el("strong",card.title,diagram);
  el("small","Schematic · Select a node to inspect its record",diagram);
  const links=[];
  for(const id of card.ids){
   const r=rows.get(id);
   for(const to of r.downstream_ids||[])links.push([id,to,"supplies"]);
   for(const to of r.load_ids||[])links.push([id,to,"includes"]);
   if(r.air_system_id)links.push([id,r.air_system_id,"air"]);
   if(r.hot_water_loop_id)links.push([id,r.hot_water_loop_id,"heating"]);
  }
  for(const [a,b,label] of links){
   const edge=el("div","",diagram);
   for(const id of [a,b]){
    if(id===b)el("span",label+" →",edge);
    const r=rows.get(id),node=button(r.category.replace("Electrical Analytical ",""),edge,()=>select(r));
    el("small",r.name,node);
   }
  }
 }

 const search=el("input","",bar);search.type="search";search.placeholder="Search categories or examples";
 search.setAttribute("aria-label","Search atlas");
 const category=el("select","",bar);
 category.setAttribute("aria-label","Filter atlas by category");
 category.add(new Option("All categories ("+categories.size+")",""));
 for(const geometry of ["3D geometry","Member geometry","Diagram","Data only"]){
  const group=el("optgroup","",category);
  group.label=geometry;
  for(const [id,name] of [...categories].sort((a,b)=>a[1].localeCompare(b[1])))
   if(mode(id)===geometry)group.append(new Option(name+" · "+id,id))
 }
 button("Back to 3D",bar,()=>show(current,both));
 const tabs=el("div","",library);tabs.id="libraryTabs";
 const description=el("div","",library);description.id="libraryDescription";
 const grid=el("div","",library);grid.id="libraryGrid";
 const featured=["Pump Set 1","Pump Set 2","Pump Set 3","Pump Set 4","Pump Set 5","HVAC zone 2","Chair-Desk","Fire Hydrant","Power circuit 1","Supply Diffuser","Conduit run 3","Door-Overhead-Sectional","Washing Machine","Dining chair","Twelve bolts","W14 · Porthole","Pedestal sink","Four-storey house","F07 · ring","Twin pump skid","Linear pendant","Workstation","Steel I column","Stairs","W07 · gable","Plate holes","Terrace planter","Open bookshelf","Lift car","Ducts and lining","Exam couch","Trapeze support","Access gate","Analysis","W18 · quarter","F14 · folded slab","Park bench"];
 const sections=["Featured","All","Networks","Library","Review","Architecture","Wall studies","Floor studies","Components","Steel","Engineering","Data","Tests"];
 const hint={
  Networks:"Inspect real member geometry or explore a connection diagram. Diagrams have no physical coordinates.",
  Review:"These offline meshes differ from the C# export. Open a view to see the measured errors.",
  Library:"Installed Revit families placed in a new project. Each displayed instance matches the C# comparison for extents and surface area.",
  Featured:"Choose a preview to inspect the model in 3D. Each preview uses geometry decoded from a Revit file.",
  Tests:"Generic frames and DirectShape solids test category assignment and placement. They do not model category-specific behaviour.",
  Data:"These entries contain properties and relationships only. Select an element in the viewer to inspect its data.",
  Components:"Each generated family is placed straight and rotated in Revit. Both placements were compared with C# by extent and surface area.",
  Steel:"Centred two-plate splices decoded from the embedded steel drawing, including holes, washers, nuts and bolts.",
  "Wall studies":"Compare openings, arcs, profiles and cuts. W12 has a known 6.36 mm extent difference.",
  "Floor studies":"Inspect slabs with sketch loops, opening tools, curved edges and edited elevations."
 };
 let current=0,sectionName="Featured",results=[];
 let ready=false;
 const publishCollection=()=>{if(ready)window.routeSample?.({section:sectionName==="Featured"?"":sectionName,category:category.value})};
 const open=()=>{library.showModal();search.focus({preventScroll:true});publishCollection()};
 library.oncancel=e=>{e.preventDefault();show(current,both)};
 const browse=button("Browse atlas",toolbar,open);
 browse.insertAdjacentHTML("afterbegin",icon("browser"));
 const picker=el("select","",toolbar);picker.setAttribute("aria-label","Atlas view");
 const pager=el("div","",toolbar);
 button("‹ Previous",pager,()=>step(-1));button("Next ›",pager,()=>step(1));
 const compare=button("Show both placements",toolbar,()=>show(current,!both));
 let both=false;
 const caption=el("p","",toolbar);caption.id="studyNote";
 const groups=new Map();
 cards.forEach((card,i)=>{
  if(!groups.has(card.section)){
   const g=el("optgroup","",picker);g.label=card.section;groups.set(card.section,g)
  }
  groups.get(card.section).append(new Option(card.title,String(i)));
  const labels=new Set();
  for(const id of viewIds(card)){
   const r=rows.get(id);
   for(const v of [r.category,r.category_id,r.kind,r.mark,r.name,r.source_model,r.source_element_id])if(v)labels.add(v)
  }
  card.search=[card.title,card.section,...labels].join(" ").toLowerCase();
 });
 function show(i,pair=false){
  current=i;picker.value=String(i);
  const card=cards[i];
  const component=card.section==="Components"&&card.ids.length===2;
  both=component&&pair;
  compare.hidden=!component;
  compare.textContent=both?"Focus one placement":"Show both placements";
  const ids=new Set(component&&!both?card.preview:card.ids);
  atlasTest=r=>ids.has(r.id);
  $("query").value="";$("scope").value=card.records?"records":"all";
  $("clip").value=100;az=-.55;tilt=card.tilt;viewPicker.value="";
  caption.textContent=card.note||card.section+" · "+card.title;
  if(library.open)library.close();
  applyView();
  drawLinks(card);
  if(card.owner)select(rows.get(card.owner));
  if(card.records&&visible.length)select(visible[0]);
  if(compact.matches&&!card.records)layout();
  if(ready)window.routeSample?.({section:card.section,title:card.title,both,category:category.value});
 }
 function step(delta){
  const pool=results.includes(current)?results:cards.map((_,i)=>i);
  show(pool[(pool.indexOf(current)+delta+pool.length)%pool.length])
 }
 picker.onchange=()=>show(+picker.value);
 $("reset").onclick=()=>show(current);
 const quick=button("Atlas",document.querySelector(".corner"),open);
 quick.id="quickAtlas";quick.insertAdjacentHTML("afterbegin",icon("browser"));
 const observer=new IntersectionObserver(entries=>{
  for(const entry of entries)if(entry.isIntersecting){
   const cv=entry.target;
   previewCard(cv,cards[+cv.dataset.card]);observer.unobserve(cv)
  }
 },{root:grid,rootMargin:"160px"});
 function refreshCards(){
  observer.disconnect();grid.replaceChildren();grid.scrollTop=0;
  const terms=search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  for(const b of tabs.children)b.setAttribute("aria-pressed",String(b.textContent===sectionName));
  const all=cards.map((_,i)=>i);
  results=sectionName==="Featured"&&!terms.length&&!category.value?featured.map(title=>cards.findIndex(c=>c.title===title)).filter(i=>i>=0):
    all.filter(i=>(["All","Featured"].includes(sectionName)||cards[i].section===sectionName)&&(!category.value||viewIds(cards[i]).some(id=>String(rows.get(id).category_id)===category.value))&&terms.every(w=>cards[i].search.includes(w)));
  description.textContent=results.length+" views  ·  "+(((terms.length||category.value)&&sectionName==="Featured")?"Searching across all collections.":hint[sectionName]||"Open a view to orbit, cut and select elements.");
  if(!results.length)el("p","No views found. Clear the search, reset the category or choose All.",grid);
  for(const i of results){
   const c=cards[i],tile=button("",grid,()=>show(i));tile.className="tile";
   const first=rows.get(c.ids[0]);
   if(c.records){
    const block=el("div","",tile);block.className="dataTile";block.innerHTML=icon("properties");el("span",c.ids.length+(c.diagram?" nodes":" records"),block)
   }else{
    const thumb=el("canvas","",tile);thumb.dataset.card=i;thumb.width=440;thumb.height=266;
    thumb.setAttribute("aria-hidden","true");observer.observe(thumb)
   }
   const title=el("strong",c.title,tile);title.title=c.title;
   const label=c.section==="Library"?first.category:c.section==="Components"&&c.ids.length===2?first.category:c.section;
   el("small",label+"  ·  "+(c.diagram?"Diagram":c.records?"Properties":c.section==="Components"&&c.ids.length===2?"2 placements":c.ids.length===1?"1 object":c.ids.length+" objects"),tile);
   if(first.comparison==="different")el("em","Check geometry",tile);
  }
 }
 for(const s of sections)button(s,tabs,()=>{sectionName=s;refreshCards();publishCollection()});
 category.onchange=()=>{refreshCards();publishCollection()};
 search.oninput=refreshCards;
 const route=window.siteRoute;
 if(route?.section&&sections.includes(route.section))sectionName=route.section;
 if(route?.category&&categories.has(Number(route.category)))category.value=route.category;
 const initialCard=cards.findIndex(c=>c.title===route?.title&&c.section===sectionName);
 refreshCards();
 show(initialCard<0?0:initialCard,route?.both);
 if(initialCard<0)open();
 ready=true;
}

function previewCard(cv,card){
 const ctx=cv.getContext("2d"),faces=[];
 let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;
 const a=-.55,c=Math.cos(a),s=Math.sin(a),ct=Math.cos(card.tilt),st=Math.sin(card.tilt);
 for(const id of card.preview){
  const [points,polys]=scene.meshes[id],row=rows.get(id);
  const col=row.display_color||color(row.category||row.kind);
  const verts=points.map(([x,y,z])=>{
   const u=x*c+y*s,v=(x*s-y*c)*st-z*ct;
   xmin=Math.min(xmin,u);xmax=Math.max(xmax,u);ymin=Math.min(ymin,v);ymax=Math.max(ymax,v);
   return [u,v,(x*s-y*c)*ct+z*st]
  });
  for(const poly of polys){
   const q=poly.map(j=>verts[j]);
   if(q.length<2)continue;
   const [u,v,w]=q;
   let fill=col;
   if(w){
    const ax=v[0]-u[0],ay=v[1]-u[1],az=v[2]-u[2],bx=w[0]-u[0],by=w[1]-u[1],bz=w[2]-u[2];
    const nx=ay*bz-az*by,ny=az*bx-ax*bz,nz=ax*by-ay*bx;
    const k=.58+.48*Math.abs(-.36*nx-.74*ny+.55*nz)/(Math.hypot(nx,ny,nz)||1);
    fill="rgb("+[1,3,5].map(j=>Math.round(parseInt(col.slice(j,j+2),16)*k)).join(",")+")"
   }
   faces.push([q,fill,q.reduce((t,p)=>t+p[2],0)/q.length])
  }
 }
 const scale=Math.min(368/Math.max(.001,xmax-xmin),212/Math.max(.001,ymax-ymin));
 ctx.translate(220,133);
 for(const [q,fill] of faces.sort((a,b)=>a[2]-b[2])){
  ctx.beginPath();
  for(const p of q)ctx.lineTo((p[0]-(xmin+xmax)/2)*scale,(p[1]-(ymin+ymax)/2)*scale);
  if(q.length>2){ctx.closePath();ctx.fillStyle=fill;ctx.fill()}
  ctx.lineWidth=q.length===2?3:1;ctx.strokeStyle=fill;ctx.stroke()
 }
}
