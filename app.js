const $ = id => document.getElementById(id);
const version=new URL(document.currentScript.src).search;
const input = document.querySelector("input");
let worker, url, request=0;
function finish(error="") {
  worker?.terminate();
  worker=null;
  $("message").hidden=!error;
  $("error").textContent=error;
  $("cancel").textContent=error?"Dismiss":"Cancel";
  document.querySelector("[role=status]").textContent="";
}
function display(page,name,state) {
  finish();
  if(url)URL.revokeObjectURL(url);
  $("file").textContent=name;
  document.title=name+" · Revit Records";
  url=URL.createObjectURL(new Blob([page],{type:"text/html;charset=utf-8"}));
  $("save").hidden=false;
  $("save").href=url;
  $("save").download=name+".html";
  // A fresh frame avoids extra iframe entries in the browser history.
  const frame=$("model").cloneNode(false);
  const html=typeof page==="string"?page:new TextDecoder().decode(page);
  const bridge=state?"<script>window.siteRoute="+JSON.stringify(state).replaceAll("<","\\u003c")+";window.routeSample=detail=>parent.postMessage({type:'sample-route',...detail},'*')</script>":"";
  frame.srcdoc=state?html.replace("</title>",()=>"</title>"+bridge):html;
  $("model").replaceWith(frame);
}
$("open").onclick=()=>input.click();
if($("choose"))$("choose").onclick=$("open").onclick;
$("helpBtn").onclick=()=>$("guide").showModal();
document.addEventListener("keydown",e=>{if(e.key==="Escape")$("examples").open=false});
function screen(home){
  if($("welcome"))$("welcome").hidden=!home;
  $("model").hidden=home;
  if(home){
    $("model").removeAttribute("srcdoc");
    $("save").hidden=true;
    $("file").textContent="";
    document.title=initialTitle;
  }
}
window.addEventListener("blur",()=>{$("examples").open=false});
document.addEventListener("click",e=>{if(!e.target.closest("summary"))$("examples").open=false});
document.addEventListener("keydown",e=>{if(e.key==="Escape")$("examples").open=false});
window.addEventListener("message",e=>{
  if(e.source!==$("model").contentWindow)return;
  if(e.data==="drag-files")showDrop();
  if(e.data?.files instanceof FileList){document.body.className="";openFile(e.data.files)}
});
async function openFile(files) {
  const models=[...files].filter(f=>/\.(rvt|rfa)$/i.test(f.name));
  const refs=[...files].filter(f=>/\.jsonl$/i.test(f.name));
  const permissions=[...files].filter(f=>/^(users|worksetperms)\.dat$/i.test(f.name));
  if(!files.length)return;
  const id=++request;finish();
  if(models.length!==1||refs.length>1||files.length!==models.length+refs.length+permissions.length||permissions.length&&(!/\.rvt$/i.test(models[0].name)||permissions.length!==2||new Set(permissions.map(f=>f.name.toLowerCase())).size!==2))
    return finish("Choose one model. Optional files are a steel JSONL or both users.dat and worksetperms.dat from its backup. Owner names will be saved in the report.");
  const file=models[0];
  const header = new Uint8Array(await file.slice(0,8).arrayBuffer());
  if(id!==request)return;
  if(header.join()!=="208,207,17,224,161,177,26,225") return finish("Unrecognized file. Choose a Revit project or family.");
  finish();
  $("message").hidden = false;
  document.querySelector("[role=status]").textContent="Starting the reader…";
  worker = new Worker("worker.js"+version);
  worker.onerror = () => finish("The reader stopped. Try reloading or use the desktop version.");
  worker.onmessage = ({data}) => {
    if(data.error) finish(data.error);
    else if(data.page) showLocal(data.page,file.name,data.details);
    else document.querySelector("[role=status]").textContent = data.message;
  };
  worker.postMessage({file,reference:refs[0],permissions});
}
input.onchange=()=>{openFile(input.files);input.value=""};
let dragTimer;
function showDrop(){
  document.body.className="over";
  clearTimeout(dragTimer);
  dragTimer=setTimeout(()=>document.body.className="",600);
}
window.ondragover=e=>{e.preventDefault();showDrop()};
window.ondragleave=()=>document.body.className="";
window.ondrop=e=>{e.preventDefault();document.body.className="";openFile(e.dataTransfer.files)};
$("cancel").onclick=()=>finish();
async function sample(name) {
  const res = await fetch(name+".html"+version);
  if(!res.ok) throw Error("Sample unavailable");
  return res.text();
}
// The generated allowlist is shared by direct links and in-frame navigation.
const initialTitle=document.title;
const root=new URL(".",document.baseURI);
// Resolve once. A relative base would move with history.pushState().
document.querySelector("base").href=root.href;
const path=()=>location.pathname.slice(root.pathname.length).replace(/\/$/,"");
const demos=new Map([...document.querySelectorAll("[data-demo]")].map(a=>[a.dataset.demo,a]));
const routed=new Map(Object.entries(routes).map(([key,state])=>[JSON.stringify(state),key]));
let activeDemo, localModel;
function markDetail(){
  for(const a of document.querySelectorAll("[data-detail]")){
    if(a.pathname===location.pathname)a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  }
}
function heading(demo,section,title){
  markDetail();
  const name=demos.get(demo).textContent;
  const label=(demo==="Filters"||demo==="Coordination")?path().split("/")[1]?.replaceAll("-"," ").replace(/^./,c=>c.toUpperCase()):title||section;
  $("file").textContent=label?name+" / "+label:name;
  const meta=routeInfo[path()];
  if(meta){
    document.title=meta[0]+" | Revit Records";
    $("file").textContent=meta[0];
    $("pageTitle").textContent=meta[0];
    $("pageDescription").textContent=meta[1];
    document.querySelector('meta[name="description"]').content=meta[1];
    document.querySelector('link[rel="canonical"]').href=new URL(path()+"/",root);
  }
  for(const [key,a] of demos){if(key===demo && !(demo==="Details" && title))a.setAttribute("aria-current","page");else a.removeAttribute("aria-current")}
}
window.addEventListener("message",e=>{
  if(!activeDemo || e.source!==$("model").contentWindow || e.data?.type!=="sample-route")return;
  const {section="",title="",both,category,replace}=e.data;
  const key=routed.get(JSON.stringify([activeDemo,section,title]));
  if(!key)return;
  const target=new URL(key+"/",root);
  if(activeDemo==="Atlas"){
    if(both)target.searchParams.set("both","1");
    if(/^-?\d+$/.test(category))target.searchParams.set("category",category);
  }
  if(location.href!==target.href)history[replace?"replaceState":"pushState"](null,"",target);
  heading(activeDemo,section,title);
});
function showLocal(page,name,details){
  screen(false);
  $("pageTitle").textContent="Your local model";
  $("pageDescription").textContent="Only you can see this file. Reloading will close it.";
  localModel={page,name,details};
  const toggle=$("switchView");
  toggle.hidden=!details;
  let drawing=false;
  toggle.textContent="Details";
  toggle.onclick=()=>{
    drawing=!drawing;
    display(drawing?details:page,drawing?name+" - Details":name);
    toggle.textContent=drawing?"3D model":"Details";
  };
  if(path()!=="local")history.pushState(null,"",new URL("local/",root));
  activeDemo=null;
  for(const a of demos.values())a.removeAttribute("aria-current");
  markDetail();
  display(page,name);
}
async function navigate(){
  const id=++request;
  finish();activeDemo=null;$("switchView").hidden=true;
  if(!path()&&$("welcome")){
    screen(true);
    return;
  }
  screen(false);
  if(path()==="local"){
    if(localModel)return showLocal(localModel.page,localModel.name,localModel.details);
    $("model").removeAttribute("srcdoc");
    $("file").textContent="Local file";
    $("save").hidden=true;
    return finish("This model stays on your device. Choose Open file to load it again.");
  }
  const [demo,section,title]=routes[path()]||routes["four-storey-house"];
  const query=new URLSearchParams(location.search);
  const category=query.get("category")||"";
  const state={section,title,both:query.get("both")==="1",category:/^-?\d+$/.test(category)?category:""};
  try{
    $("file").textContent=routeInfo[path()]?.[0]||demos.get(demo).textContent;
    const html=(await sample(demo)).replace(/<script data-legacy>.*?<\/script>/,"");
    if(id!==request)return;
    activeDemo=demo;
    display(html,demos.get(demo).textContent,state);
    heading(demo,section,title);
  }catch{if(id===request)finish("Sample unavailable. Please reload.")}
}
window.addEventListener("popstate",navigate);
navigate();
