const $ = id => document.getElementById(id);
const input = document.querySelector("input");
let worker, url;
function finish(error="") {
  worker?.terminate();
  worker = null;
  $("busy").hidden = true;
  $("drop").hidden = false;
  $("error").hidden = !error;
  $("error").textContent = error;
}
function display(page,name) {
  finish();
  $("home").hidden = true;
  $("view").hidden = false;
  $("preview").removeAttribute("srcdoc");
  url = URL.createObjectURL(new Blob([page],{type:"text/html;charset=utf-8"}));
  $("save").href = url;
  $("save").download = name+".html";
  $("model").src = url;
}
async function openFile(files) {
  const models=[...files].filter(f=>/\.(rvt|rfa)$/i.test(f.name));
  const refs=[...files].filter(f=>/\.jsonl$/i.test(f.name));
  if(worker || !$("view").hidden || !files.length)return;
  if(models.length!==1||refs.length>1||files.length!==models.length+refs.length)
    return finish("Choose one model and optionally one matching C# steel JSONL file.");
  const file=models[0];
  const header = new Uint8Array(await file.slice(0,8).arrayBuffer());
  if(header.join()!=="208,207,17,224,161,177,26,225") return finish("Unrecognized file. Choose a Revit project or family.");
  finish();
  $("drop").hidden = true;
  $("busy").hidden = false;
  document.querySelector("[role=status]").textContent="Starting the reader…";
  worker = new Worker("worker.js");
  worker.onerror = () => finish("The reader stopped. Try reloading or use the desktop version.");
  worker.onmessage = ({data}) => {
    if(data.error) finish(data.error);
    else if(data.page) display(data.page,file.name);
    else document.querySelector("[role=status]").textContent = data.message;
  };
  worker.postMessage({file,reference:refs[0]});
}
input.onchange=()=>{openFile(input.files);input.value=""};
window.ondragover=e=>{e.preventDefault();document.body.className="over"};
window.ondragleave=()=>document.body.className="";
window.ondrop=e=>{e.preventDefault();document.body.className="";openFile(e.dataTransfer.files)};
$("cancel").onclick=()=>finish();
async function sample(name) {
  const res = await fetch(name+".html");
  if(!res.ok) throw Error("Sample unavailable");
  return res.text();
}
function preview(){
  sample("house").then(html=>{
    if($("home").hidden)return;
    $("preview").srcdoc=html.replace("</style>", "header,aside,nav,footer{display:none}main{display:block}section{height:100vh}</style>");
  }).catch(()=>{$("preview").hidden=true});
}
$("back").onclick=()=>{
  $("model").src="about:blank";
  URL.revokeObjectURL(url);
  $("view").hidden=true;
  $("home").hidden=false;
  preview();
};
for(const button of document.querySelectorAll("[data-demo]")) button.onclick=async()=>{
  const name=button.dataset.demo;
  try {display(await sample(name),name)}
  catch {finish("Sample unavailable. Please reload.")}
};
preview();
