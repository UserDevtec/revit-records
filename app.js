const $ = id => document.getElementById(id);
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
function display(page,name) {
  finish();
  if(url)URL.revokeObjectURL(url);
  $("file").textContent=name;
  document.title=name+" Â· Revit Records";
  url=URL.createObjectURL(new Blob([page],{type:"text/html;charset=utf-8"}));
  $("save").href=url;
  $("save").download=name+".html";
  $("model").srcdoc=typeof page==="string"?page:new TextDecoder().decode(page);
}
$("open").onclick=()=>input.click();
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
  if(!files.length)return;
  const id=++request;finish();
  if(models.length!==1||refs.length>1||files.length!==models.length+refs.length)
    return finish("Choose one model and optionally one matching C# steel JSONL file.");
  const file=models[0];
  const header = new Uint8Array(await file.slice(0,8).arrayBuffer());
  if(id!==request)return;
  if(header.join()!=="208,207,17,224,161,177,26,225") return finish("Unrecognized file. Choose a Revit project or family.");
  finish();
  $("message").hidden = false;
  document.querySelector("[role=status]").textContent="Starting the readerâ€¦";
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
  const res = await fetch(name+".html");
  if(!res.ok) throw Error("Sample unavailable");
  return res.text();
}
async function demo(button){
  const id=++request;
  finish();
  try {
    const html=await sample(button.dataset.demo);
    if(id===request)display(html,button.textContent);
  } catch {if(id===request)finish("Sample unavailable. Please reload.")}
}
for(const button of document.querySelectorAll("[data-demo]"))button.onclick=()=>demo(button);
demo(document.querySelector("[data-demo=house]"));
