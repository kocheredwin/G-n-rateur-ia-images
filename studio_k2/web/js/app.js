/* ====== utilitaires ====== */
function h(tag,attrs,...kids){const e=document.createElement(tag);for(const[k,v]of Object.entries(attrs||{})){if(k==='class')e.className=v;else if(k==='html')e.innerHTML=v;else if(k.startsWith('on'))e.addEventListener(k.slice(2),v);else if(v===true)e.setAttribute(k,'');else if(v!==false&&v!=null)e.setAttribute(k,v);}
 for(const c of kids.flat(2)){if(c==null||c===false)continue;e.append(c.nodeType?c:document.createTextNode(c));}return e;}
const ICONS={
 create:'<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>',
 brush:'<path d="M14 4l6 6-8 8H6v-6z"/><path d="M4 20c2 0 3-1 3-3"/>',
 grid:'<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>',
 layers:'<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
 bolt:'<path d="M13 3L5 14h6l-1 7 8-11h-6z"/>',
 gem:'<path d="M6 4h12l3 5-9 11L3 9z"/><path d="M3 9h18"/>',
 expand:'<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
 heart:'<path d="M12 20s-7-4.5-7-10a4 4 0 017-2.6A4 4 0 0119 10c0 5.5-7 10-7 10z"/>',
 trash:'<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>',
 cpu:'<rect x="6" y="6" width="12" height="12" rx="1"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
 gear:'<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/>',
 search:'<circle cx="11" cy="11" r="6"/><path d="M20 20l-4-4"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',x:'<path d="M6 6l12 12M18 6L6 18"/>',check:'<path d="M5 12l5 5 9-10"/>',
 send:'<path d="M5 12h14M13 6l6 6-6 6"/>',down:'<path d="M12 4v12M6 11l6 6 6-6M5 20h14"/>',
 cmd:'<path d="M9 9V6a3 3 0 10-3 3h12a3 3 0 10-3-3v12a3 3 0 103-3H6a3 3 0 103 3z"/>',
 user:'<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/>',
 box:'<path d="M12 3l8 4v10l-8 4-8-4V7z"/><path d="M4 7l8 4 8-4M12 11v10"/>',
 palette:'<path d="M12 3a9 9 0 100 18c1.5 0 2-1 1.5-2s0-2 1.5-2h2a4 4 0 004-4c0-5-4-10-9-10z"/>',
 bulb:'<path d="M9 18h6M10 21h4M12 3a6 6 0 00-4 10c1 1 1 2 1 3h6c0-1 0-2 1-3a6 6 0 00-4-10z"/>',
 cursor:'<path d="M5 3l14 7-6 2-2 6z"/>',
 queue:'<path d="M4 6h16M4 12h16M4 18h10"/>'
};
function ic(n,s=16){return h('span',{class:'ic',html:`<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n]||''}</svg>`});}
const fr=(n,d=1)=>Number(n).toFixed(d).replace('.',',');

/* ====================== Studio K2 · interface « Atelier » ====================== */
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const RAT={'1:1':1,'16:9':16/9,'4:3':4/3,'3:4':3/4,'9:16':9/16};
const KIND={character:'Personnage',object:'Objet',style:'Style',concept:'Concept'};
const S={status:null,settings:null,gallery:[],total:0,sel:null,loras:[],loraSel:{},mode:'draft',ratio:'16:9',count:1,prompt:'',negative:'',seed:'',steps:'',guidance:'',
 screen:'create',edTab:'brush',job:null,projects:[],wiz:null,q:'',favOnly:false,showAdv:false,dlg:null};
async function api(path,opt={}){const o={...opt};if(o.json!==undefined){o.method=o.method||'POST';o.headers={'Content-Type':'application/json'};o.body=JSON.stringify(o.json);delete o.json;}
 let r;try{r=await fetch('/api'+path,o);}catch{throw new Error('Le moteur local ne répond pas.');}
 let d=null;try{d=await r.json();}catch{}
 if(!r.ok){const m=d&&d.detail;throw new Error((typeof m==='string'?m:Array.isArray(m)?m.map(x=>x.msg).join(', '):null)||('Erreur '+r.status));}
 return d;}
const imgUrl=r=>`/api/images/${r.id}/file`,thumbUrl=r=>`/api/images/${r.id}/thumb`;
const cur=()=>S.gallery.find(r=>r.id===S.sel)||null;
let _toastT;function toast(m){const a=document.querySelector('.app');if(!a)return;a.querySelectorAll('.toast').forEach(n=>n.remove());const t=h('div',{class:'toast',role:'status'},m);a.append(t);clearTimeout(_toastT);_toastT=setTimeout(()=>t.remove(),2600);}
const guard=fn=>async(...a)=>{try{await fn(...a);}catch(e){toast(e.message);}};

/* ---------- chargement ---------- */
async function loadGallery(){const g=await api('/gallery?limit=200'+(S.q?'&q='+encodeURIComponent(S.q):'')+(S.favOnly?'&favorite=true':''));S.gallery=g.items;S.total=g.total;if(!S.sel||!S.gallery.find(x=>x.id===S.sel))S.sel=S.gallery[0]?S.gallery[0].id:null;}
async function loadLoras(){S.loras=await api('/loras');for(const k of Object.keys(S.loraSel))if(!S.loras.find(l=>l.name===k))delete S.loraSel[k];}
async function loadModels(){S.models=await api('/models');}
async function loadStatus(){S.status=await api('/status');}
async function loadSettings(){S.settings=await api('/settings');}

/* ---------- travaux (génération / retouche) ---------- */
async function runJob(path,body){
 if(S.job){toast('Une génération est déjà en cours.');return;}
 let j;try{j=await api(path,{json:body});}catch(e){toast(e.message);return;}
 S.job=j;render();
 try{while(!['done','error','cancelled'].includes(j.status)){await sleep(j.mode==='draft'?100:180);j=await api('/jobs/'+j.id);S.job=j;paintJob();}}
 catch(e){toast(e.message);S.job=null;render();return;}
 S.job=null;
 if(j.status==='done'){await loadGallery();if(j.images.length)S.sel=j.images[0].id;await loadStatus();toast(j.images.length>1?j.images.length+' images créées':'Image créée en '+fr(j.images[0].duration)+' s');}
 else if(j.status==='error')toast(j.error||'Erreur');
 render();}
function paintJob(){const j=S.job;if(!j)return;document.querySelectorAll('.jobbar').forEach(b=>b.style.width=(j.progress*100)+'%');document.querySelectorAll('.jobmsg').forEach(m=>m.textContent=j.message||'');}
const loraBody=()=>Object.entries(S.loraSel).map(([name,weight])=>({name,weight}));
function generate(extra={}){
 if(!S.prompt.trim()){toast('Écris d’abord ce que tu veux voir.');return;}
 runJob('/generate',{prompt:S.prompt,negative:S.negative,mode:S.mode,ratio:S.ratio,count:S.count,seed:S.seed===''?null:+S.seed,steps:S.steps===''?null:+S.steps,guidance:S.guidance===''?null:+S.guidance,loras:loraBody(),...extra});}
function finalize(r){const lo=(r.loras||[]).map(l=>({name:l.name,weight:l.weight})).filter(l=>S.loras.find(x=>x.name===l.name));
 runJob('/generate',{prompt:r.prompt,negative:r.negative||'',mode:'quality',width:r.req_width||r.width*2,height:r.req_height||r.height*2,seed:r.seed,loras:lo});}

/* ---------- composants ---------- */
function Seg(opts,val,on){const d=h('div',{class:'seg',role:'group'});opts.forEach(([v,l,i])=>d.append(h('button',{type:'button',class:v===val?'on':'','aria-pressed':v===val,onclick:()=>on(v)},i?ic(i,13):null,l)));return d;}
const ModeSeg=()=>Seg([['draft','Brouillon','bolt'],['quality','Qualité','gem']],S.mode,v=>{S.mode=v;render();});
const RatioChips=()=>h('div',{class:'chips'},Object.keys(RAT).map(k=>h('button',{type:'button',class:'chip'+(S.ratio===k?' on':''),'aria-pressed':S.ratio===k,onclick:()=>{S.ratio=k;render();}},k)));
function ModelPick(){const ms=S.models||[];const act=ms.find(m=>m.active);
 const sel=h('select',{class:'modelsel','aria-label':'Modèle',disabled:!!S.job||(S.status&&['busy','training'].includes(S.status.state)),onchange:guard(async e=>{const key=e.target.value;try{await api('/model',{json:{key}});}catch(err){e.target.value=(ms.find(m=>m.active)||{}).key;throw err;}
  await Promise.all([loadModels(),loadSettings(),loadStatus(),loadLoras()]);S.steps='';S.guidance='';S.loraSel={};render();toast('Modèle : '+(S.models.find(m=>m.active)||{}).label+'. Chargement à la prochaine génération.');})},ms.map(m=>h('option',{value:m.key,selected:m.active},m.label)));
 return h('div',{class:'col',style:'gap:6px'},sel,h('span',{class:'muted'},act?act.params:''),act?h('small',{class:'muted'},act.hint):null);}
function LoraList(){if(!S.loras.length)return h('p',{class:'muted'},'Aucune LoRA pour l’instant. Entraîne-en une dans l’onglet LoRA.');
 const box=h('div',{class:'loras'});S.loras.forEach(l=>{const on=l.name in S.loraSel;
 box.append(h('div',{class:'lora'+(on?' on':'')+(l.compatible===false?' off':''),title:l.compatible===false?'Entraînée pour un autre modèle ('+l.base+')':''},h('button',{type:'button',class:'lora-t','aria-pressed':on,disabled:l.compatible===false,onclick:()=>{if(on)delete S.loraSel[l.name];else{S.loraSel[l.name]=.8;const t=l.trigger;if(t&&!S.prompt.toLowerCase().includes(t.toLowerCase()))S.prompt=(t+', '+S.prompt).replace(/, $/,'');}render();}},h('span',{class:'dot'}),h('b',{},l.name),h('em',{},KIND[l.kind]||''),l.mock?h('em',{},'démo'):null),
  on?h('span',{class:'w'},fr(S.loraSel[l.name],2)):null,
  on?h('input',{type:'range',min:0,max:1.5,step:.05,value:S.loraSel[l.name],'aria-label':'Poids '+l.name,oninput:e=>{S.loraSel[l.name]=+e.target.value;e.target.parentNode.querySelector('.w').textContent=fr(e.target.value,2);}}):null));});return box;}
function PromptBox(rows=2){const ta=h('textarea',{class:'prompt',rows,placeholder:'Décris l’image… (Entrée pour générer, Maj+Entrée pour un retour à la ligne)','aria-label':'Prompt'});ta.value=S.prompt;ta.addEventListener('input',()=>S.prompt=ta.value);
 ta.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();S.prompt=ta.value;generate();}});return ta;}
function JobOverlay(){const j=S.job;const bar=h('i',{class:'jobbar',style:`width:${(j.progress||0)*100}%`});
 return h('div',{class:'stage-ov',style:'display:flex'},h('div',{class:'jobmsg'},j.message||'…'),h('div',{class:'progress'},bar),h('button',{class:'btn sm',type:'button',onclick:guard(async()=>{await api('/jobs/'+j.id+'/cancel',{method:'POST'});})},'Annuler'));}
function Stage(){const r=cur();const w=h('div',{class:'stage'});
 if(r)w.append(h('img',{src:imgUrl(r),alt:r.prompt}));else w.append(h('div',{class:'empty'},h('b',{},'Ta première image t’attend'),h('span',{},'Écris ce que tu veux voir en bas, puis appuie sur Entrée.'),h('span',{},'Le mode Brouillon est le plus rapide pour essayer des idées.')));
 if(S.job)w.append(JobOverlay());return w;}
function Gallery(cols,onOpen){const g=h('div',{class:'gal',style:`--cols:${cols}`});S.gallery.forEach(r=>g.append(h('button',{type:'button',class:'gi'+(r.id===S.sel?' sel':''),'aria-label':r.prompt,onclick:()=>onOpen(r)},h('img',{src:thumbUrl(r),alt:'',loading:'lazy'}),h('span',{class:'gi-m'},r.mode==='draft'?'Brouillon':'Qualité'),r.favorite?h('span',{class:'gi-f'},ic('heart',12)):null)));return g;}
function Detail(r){if(!r)return h('p',{class:'muted'},'Aucune image sélectionnée.');
 const kindLabel={generate:'',inpaint:'retouchée',outpaint:'agrandie',upscale:'upscale ×'+(r.factor||''),upload:'importée'}[r.kind]||'';
 return h('div',{class:'detail'},h('div',{class:'d-prompt'},r.prompt),h('div',{class:'d-meta'},[r.mode==='draft'?'Brouillon':'Qualité',r.width+'×'+r.height,r.duration?fr(r.duration)+' s':'',r.seed!=null?'seed '+r.seed:'',kindLabel].filter(Boolean).join(' · ')),
 h('div',{class:'row'},r.mode==='draft'&&r.kind==='generate'?h('button',{class:'btn primary sm',type:'button',onclick:()=>finalize(r)},ic('gem',13),'Finaliser'):null,
  h('button',{class:'btn sm',type:'button',onclick:()=>{S.screen='edit';render();}},ic('brush',13),'Retoucher'),
  h('button',{class:'btn sm',type:'button',onclick:()=>{S.prompt=r.prompt;if(r.seed!=null)S.seed=String(r.seed);S.loraSel={};(r.loras||[]).forEach(l=>{if(S.loras.find(x=>x.name===l.name))S.loraSel[l.name]=l.weight;});S.screen='create';render();toast('Prompt et réglages repris');}},'Réutiliser'),
  h('a',{class:'btn sm',href:`/api/images/${r.id}/file?download=true`,download:'',title:'Télécharger'},ic('down',13),'Enregistrer'),
  h('button',{class:'btn sm icon',type:'button',title:'Favori','aria-label':'Favori','aria-pressed':!!r.favorite,onclick:guard(async()=>{await api(`/images/${r.id}/favorite?value=${!r.favorite}`,{method:'POST'});await loadGallery();render();})},ic('heart',13)),
  h('button',{class:'btn sm icon danger',type:'button',title:'Supprimer','aria-label':'Supprimer',onclick:guard(async()=>{await api('/images/'+r.id,{method:'DELETE'});await loadGallery();render();})},ic('trash',13))));}

/* ---------- barre d'état ---------- */
function statusBar(){const s=S.status;if(!s)return h('div',{class:'statusbar'},'Démarrage du moteur local…');
 const labels={ready:'Prêt',busy:'Génération',loading:'Chargement du modèle',training:'Entraînement',error:'Erreur'};const busy=['busy','loading','training'].includes(s.state);
 const v=s.vram;return h('div',{class:'statusbar'},h('span',{class:'st'},h('i',{class:'led'+(busy?' busy':'')}),labels[s.state]||s.state),h('span',{class:'st'},'Profil '+s.profile_label),
  h('span',{class:'st'},v?`VRAM ${fr(v.used)} / ${fr(v.total)} Go`:'VRAM n/d'),h('span',{class:'st'},'Entrée → image : '+(s.last_duration!=null?fr(s.last_duration)+' s':'—')),
  h('span',{class:'pill'},'100 % local'),s.simulated?h('span',{class:'pill',style:'border-color:var(--accent);color:var(--accent)',title:'Aucun moteur IA actif : les images sont des illustrations de démonstration.'},'Mode démo'):null,
  h('div',{class:'sp'}),s.queue>1?h('span',{class:'st'},s.queue+' en file'):null,h('span',{class:'st'},ic('cpu',13),s.engine==='diffusers'?'Moteur : '+s.model:'Moteur de démonstration'));}
function refreshStatusBar(){const o=document.querySelector('.statusbar');if(o)o.replaceWith(statusBar());}

/* ---------- éditeur ---------- */
function Editor(rec){let tab=S.edTab,brush=34,erase=false,ratio='16:9',promptTxt='',strength=.95,refine=false,m={left:0,top:0,right:0,bottom:0};
 const root=h('div',{class:'editor'});draw();return root;
 function draw(){root.replaceChildren();const W=rec.width,H=rec.height;
  const tabs=Seg([['brush','Pinceau','brush'],['expand','Agrandir','expand'],['up','Upscale','down']],tab,v=>{tab=v;S.edTab=v;draw();});
  const view=h('div',{class:'ed-view'}),ctl=h('div',{class:'ed-ctl'});
  if(tab==='brush'){const img=h('img',{src:imgUrl(rec),alt:''});const mc=h('canvas',{class:'mask',width:W,height:H,'aria-label':'Zone à retoucher'});view.append(img,mc);const g=mc.getContext('2d');let down=false,last=null;
   const pt=e=>{const r=mc.getBoundingClientRect(),s=Math.min(r.width/W,r.height/H),dw=W*s,dh=H*s,ox=r.left+(r.width-dw)/2,oy=r.top+(r.height-dh)/2;return[(e.clientX-ox)*W/dw,(e.clientY-oy)*H/dh];};
   const dab=(a,b)=>{g.globalCompositeOperation=erase?'destination-out':'source-over';g.strokeStyle='rgba(255,70,100,.6)';g.lineCap='round';g.lineWidth=brush*W/700;g.beginPath();g.moveTo(a[0],a[1]);g.lineTo(b[0],b[1]);g.stroke();};
   mc.addEventListener('pointerdown',e=>{down=true;mc.setPointerCapture(e.pointerId);last=pt(e);dab(last,last);});mc.addEventListener('pointermove',e=>{if(!down)return;const p=pt(e);dab(last,p);last=p;});
   const up=()=>{down=false;};mc.addEventListener('pointerup',up);mc.addEventListener('pointercancel',up);
   ctl.append(h('label',{},'Pinceau',h('input',{type:'range',min:8,max:120,value:brush,'aria-label':'Taille du pinceau',oninput:e=>brush=+e.target.value})),Seg([['p','Peindre'],['g','Gommer']],erase?'g':'p',v=>{erase=v==='g';draw();}),
    h('button',{class:'btn sm',type:'button',onclick:()=>g.clearRect(0,0,W,H)},'Effacer le masque'),
    h('input',{type:'text',placeholder:'Que veux-tu mettre ici ? (vide = effacer proprement)','aria-label':'Instruction',value:promptTxt,oninput:e=>promptTxt=e.target.value}),
    h('label',{},'Force',h('input',{type:'range',min:.3,max:1,step:.05,value:strength,oninput:e=>strength=+e.target.value})),
    h('button',{class:'btn primary',type:'button',onclick:()=>{const data=g.getImageData(0,0,W,H).data;let any=false;for(let i=3;i<data.length;i+=64){if(data[i]>0){any=true;break;}}if(!any){toast('Peins d’abord la zone à retoucher.');return;}
     runJob('/edit/inpaint',{image_id:rec.id,mask:mc.toDataURL('image/png'),prompt:promptTxt,strength,loras:loraBody()});}},ic('create',14),'Appliquer'));
  }else if(tab==='expand'){const pv=h('canvas',{});view.append(pv);
   const paint=()=>{const tw=W+m.left+m.right,th=H+m.top+m.bottom;pv.width=800;pv.height=Math.max(40,Math.round(800*th/tw));const g=pv.getContext('2d');g.fillStyle='rgba(128,128,128,.2)';g.fillRect(0,0,pv.width,pv.height);const s=pv.width/tw;
    const im=new Image();im.onload=()=>{g.drawImage(im,m.left*s,m.top*s,W*s,H*s);g.setLineDash([8,6]);g.lineWidth=2;g.strokeStyle='#fff';g.strokeRect(1,1,pv.width-2,pv.height-2);};im.src=imgUrl(rec);};
   const setRatio=k=>{ratio=k;const t=RAT[k],c=W/H;m={left:0,top:0,right:0,bottom:0};if(t>c){const add=Math.round(H*t-W);m.left=Math.floor(add/2);m.right=add-m.left;}else{const add=Math.round(W/t-H);m.top=Math.floor(add/2);m.bottom=add-m.top;}draw();};
   paint();
   ctl.append(h('span',{class:'lbl'},'Nouveau format'),Seg(Object.keys(RAT).map(k=>[k,k]),ratio,setRatio),h('button',{class:'btn sm',type:'button',onclick:()=>{const a=Math.round(Math.max(W,H)*.125);m={left:a,top:a,right:a,bottom:a};draw();}},'Tout autour +25 %'));
   const nr=h('div',{class:'numrow',style:'width:100%'},[['left','Gauche'],['top','Haut'],['right','Droite'],['bottom','Bas']].map(([k,l])=>h('label',{},l+' (px)',h('input',{type:'number',min:0,max:2048,step:16,value:m[k],oninput:e=>{m[k]=Math.max(0,+e.target.value||0);paint();}}))));
   ctl.append(nr,h('input',{type:'text',placeholder:'Décris ce qu’il y a autour (facultatif)','aria-label':'Instruction',value:promptTxt,oninput:e=>promptTxt=e.target.value}),
    h('button',{class:'btn primary',type:'button',onclick:()=>{if(!(m.left||m.top||m.right||m.bottom)){toast('Choisis un format ou des marges à ajouter.');return;}runJob('/edit/outpaint',{...m,image_id:rec.id,prompt:promptTxt,loras:loraBody()});}},ic('expand',14),'Agrandir'));
  }else{view.append(h('img',{src:imgUrl(rec),alt:''}));ctl.append(h('span',{class:'lbl'},'Agrandir la définition'),h('label',{},h('input',{type:'checkbox',checked:refine,onchange:e=>refine=e.target.checked}),'Affiner avec le modèle'),
    h('button',{class:'btn',type:'button',onclick:()=>runJob('/edit/upscale',{image_id:rec.id,factor:2,refine})},'×2 → '+rec.width*2+'×'+rec.height*2),h('button',{class:'btn',type:'button',onclick:()=>runJob('/edit/upscale',{image_id:rec.id,factor:4,refine})},'×4 → '+rec.width*4+'×'+rec.height*4));}
  if(S.job)view.append(JobOverlay());
  root.append(tabs,view,ctl);}
}

/* ---------- atelier LoRA ---------- */
const KINDS=[['character','Personnage / visage','Une personne précise, reconnaissable dans toutes les scènes','user'],['object','Objet / produit','Un objet précis : produit, accessoire, véhicule…','box'],['style','Style artistique','Une manière de peindre, d’éclairer, de cadrer','palette'],['concept','Concept','Une idée, une pose, un type de scène','bulb']];
const STEPS=['Quoi','Images','Légendes','Réglages','Entraîner'];
const TIPS={character:'Visage net, plusieurs angles, lumières et décors variés. 15 à 30 photos suffisent.',object:'Le même objet sous plusieurs angles et sur des fonds différents.',style:'20 à 40 images cohérentes entre elles, avec des sujets variés.',concept:'Des exemples variés qui montrent clairement l’idée à retenir.'};
let _trainPoll=null;
const slugify=s=>(s||'').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'').replace(/[^a-z0-9_-]+/g,'-').replace(/^-+|-+$/g,'');
function newWiz(){return{id:null,step:0,kind:'character',name:'',trigger:'',proj:null,train:null,est:null};}
async function openProject(id){const p=await api('/lora/projects/'+id);S.wiz={id:p.id,step:p.step||0,kind:p.kind,name:p.name,trigger:p.trigger,proj:p,train:null,est:null};if(['running','queued'].includes(p.train.status)){S.wiz.step=4;pollTrain();}S.screen='lora';render();}
async function wizSave(patch){const W=S.wiz;W.proj=await api('/lora/projects/'+W.id,{json:patch,method:'PATCH'});}
function pollTrain(){clearInterval(_trainPoll);const W=S.wiz;if(!W||!W.id)return;_trainPoll=setInterval(async()=>{try{if(!S.wiz||S.wiz.id!==W.id){clearInterval(_trainPoll);return;}const t=await api(`/lora/projects/${W.id}/train`);W.train=t;
  if(['done','error','cancelled'].includes(t.status)){clearInterval(_trainPoll);await loadLoras();await loadStatus();W.proj=await api('/lora/projects/'+W.id);render();}else paintTrain();}catch(e){clearInterval(_trainPoll);}},900);}
function lossDraw(c,arr){if(!c)return;const g=c.getContext('2d'),w=c.width=(c.clientWidth||600)*2,hh=c.height=(c.clientHeight||120)*2;g.clearRect(0,0,w,hh);if(!arr||arr.length<2)return;const mx=Math.max(...arr.map(a=>a[1]))*1.05||1;
 g.strokeStyle=getComputedStyle(c).getPropertyValue('--accent').trim()||'#35b6d9';g.lineWidth=3;g.beginPath();arr.forEach((a,i)=>{const x=i/(arr.length-1)*(w-12)+6,y=hh-8-(a[1]/mx)*(hh-16);i?g.lineTo(x,y):g.moveTo(x,y);});g.stroke();}
function paintTrain(){const W=S.wiz,t=W&&W.train;if(!t)return;const p=document.querySelector('.trainbar');if(p)p.style.width=(t.total?t.step/t.total*100:0)+'%';const l=document.querySelector('.trainlab');if(l)l.textContent=`Étape ${t.step} / ${t.total} · ${t.message||''}`;lossDraw(document.querySelector('canvas.loss'),t.loss);
 const sm=document.querySelector('.samples');if(sm&&t.samples){const key=t.samples.join();if(sm.dataset.k!==key){sm.dataset.k=key;sm.replaceChildren(...t.samples.map(f=>h('img',{src:`/api/lora/projects/${W.id}/samples/${f}`,alt:'Aperçu'})));}}}
function LoraWizard(){const W=S.wiz;const root=h('div',{class:'wiz pills'});draw();return root;
 function draw(){root.replaceChildren(stepper(),body(),footer());paintTrain();}
 function stepper(){const run=W.train&&['running','queued'].includes(W.train.status);return h('div',{class:'stepper'},STEPS.map((t,i)=>h('button',{type:'button',class:'step'+(i===W.step?' on':'')+(i<W.step?' done':''),disabled:run||(i>0&&!W.id)||(i>W.step+1),onclick:()=>{W.step=i;draw();}},h('i',{},i<W.step?'✓':String(i+1)),t)));}
 function field(l,inp,help){return h('label',{class:'field'},h('span',{class:'lbl'},l),inp,help?h('small',{},help):null);}
 function body(){const b=h('div',{class:'w-body'});const P=W.proj;
  if(W.step===0){b.append(h('h2',{class:'w-title'},'Que veux-tu apprendre ?'),h('div',{class:'kinds'},KINDS.map(([k,t,d,i])=>h('button',{type:'button',class:'kind'+(W.kind===k?' on':''),'aria-pressed':W.kind===k,disabled:!!W.id,onclick:()=>{W.kind=k;draw();}},h('span',{class:'k-ic'},ic(i,20)),h('b',{},t),h('small',{},d)))),
    h('div',{class:'w-fields'},field('Nom de la LoRA',h('input',{type:'text',value:W.name,placeholder:'ex. atom',oninput:e=>{W.name=e.target.value;if(!W.trigDirty){W.trigger=slugify(W.name);const t=root.querySelector('#trig');if(t)t.value=W.trigger;}}})),
     field('Mot déclencheur',h('input',{type:'text',id:'trig',value:W.trigger,placeholder:'ex. atom',oninput:e=>{W.trigger=e.target.value;W.trigDirty=true;}}),'Un mot unique qui appelle la LoRA dans le prompt. Il est ajouté à chaque légende.')));}
  if(W.step===1){const inp=h('input',{type:'file',multiple:true,accept:'image/*',style:'display:none',onchange:()=>upload(inp.files)});
   const drop=h('div',{class:'drop'},ic('plus',22),h('b',{},'Glisse tes photos ici'),h('span',{},TIPS[W.kind]),h('div',{class:'row'},h('button',{class:'btn primary',type:'button',onclick:()=>inp.click()},'Choisir des images…')),inp);
   drop.addEventListener('dragover',e=>{e.preventDefault();drop.classList.add('over');});drop.addEventListener('dragleave',()=>drop.classList.remove('over'));drop.addEventListener('drop',e=>{e.preventDefault();drop.classList.remove('over');upload(e.dataTransfer.files);});
   const n=P.images.length,small=P.images.filter(i=>i.small).length;
   b.append(h('h2',{class:'w-title'},'Ajoute tes images'),drop,h('div',{class:'row'},h('b',{},n+' image'+(n>1?'s':'')),h('span',{class:'muted'},'· idéal : 15 à 30'),small?h('span',{class:'muted'},`· ${small} petite(s) (moins de 512 px)`):null),
    h('div',{class:'thumbs'},P.images.map(i=>h('div',{class:'th'},h('img',{src:`/api/lora/projects/${W.id}/images/${i.file}`,alt:''}),h('button',{type:'button','aria-label':'Retirer',onclick:guard(async()=>{W.proj=await api(`/lora/projects/${W.id}/images/${i.file}`,{method:'DELETE'});draw();})},ic('x',11))))));}
  if(W.step===2){b.append(h('h2',{class:'w-title'},'Décris chaque image'),h('div',{class:'row'},h('span',{class:'muted'},'Le mot « '+P.trigger+' » est ajouté au début de chaque légende.'),
    h('button',{class:'btn sm primary',type:'button',onclick:guard(async()=>{const r=await api(`/lora/projects/${W.id}/autocaption?only_empty=false`,{method:'POST'});W.proj=r.project;draw();if(r.note)toast(r.note);})},ic('create',13),'Légender automatiquement')),
    h('div',{class:'caplist'},P.images.length?P.images.map(i=>h('div',{class:'caprow'},h('div',{class:'th'},h('img',{src:`/api/lora/projects/${W.id}/images/${i.file}`,alt:''})),h('textarea',{class:'prompt',rows:2,placeholder:P.trigger+', décris ce qui change d’une image à l’autre','aria-label':'Légende '+i.file,onchange:guard(async e=>{i.caption=e.target.value;await api(`/lora/projects/${W.id}/images/${i.file}/caption`,{method:'PUT',json:{caption:e.target.value}});})},i.caption||''))):h('p',{class:'muted'},'Ajoute d’abord des images à l’étape précédente.')));}
  if(W.step===3){const s=P.settings;const upd=guard(async()=>{const r=await api('/lora/estimate',{json:s});W.est=r.est_minutes;const e=root.querySelector('.est');if(e)e.textContent='≈ '+W.est+' min';});
   if(W.est==null)upd();
   b.append(h('h2',{class:'w-title'},'Réglages'),h('div',{class:'libcard'},h('b',{},'Préréglage recommandé · '+KIND[W.kind]+' · Profil '+S_label()),h('span',{class:'muted'},'Durée estimée : ',h('b',{class:'est'},W.est!=null?'≈ '+W.est+' min':'…'),' (estimation, elle dépend de ta carte)')),
    field('Étapes : '+s.steps,h('input',{type:'range',min:300,max:4000,step:100,value:s.steps,oninput:e=>{s.steps=+e.target.value;e.target.closest('label').querySelector('.lbl').textContent='Étapes : '+s.steps;},onchange:upd})),
    field('Rang : '+s.rank,h('input',{type:'range',min:4,max:64,step:4,value:s.rank,oninput:e=>{s.rank=+e.target.value;e.target.closest('label').querySelector('.lbl').textContent='Rang : '+s.rank;},onchange:upd}),'Plus le rang est haut, plus la LoRA retient de détails (et plus elle est lourde).'),
    h('div',{class:'row'},h('span',{class:'lbl'},'Résolution'),Seg([[512,'512'],[768,'768'],[1024,'1024']],s.resolution,v=>{s.resolution=v;upd();draw();}),h('span',{class:'lbl'},'Vitesse'),Seg([['slow','Prudente'],['normal','Normale'],['fast','Rapide']],s.speed||'normal',v=>{s.speed=v;draw();})));}
  if(W.step===4){const t=W.train||P.train;const run=['running','queued'].includes(t.status);
   b.append(h('h2',{class:'w-title'},t.status==='done'?'Ta LoRA est prête':'Prêt à entraîner'),
    h('dl',{class:'kv'},h('dt',{},'Type'),h('dd',{},KIND[P.kind]),h('dt',{},'Nom'),h('dd',{},P.name),h('dt',{},'Mot déclencheur'),h('dd',{},P.trigger),h('dt',{},'Images'),h('dd',{},String(P.images.length)),h('dt',{},'Étapes · rang · résolution'),h('dd',{},`${P.settings.steps} · ${P.settings.rank} · ${P.settings.resolution}`)));
   if(t.status!=='idle'){b.append(h('div',{class:'progress'},h('i',{class:'trainbar',style:`width:${t.total?t.step/t.total*100:0}%`})),h('div',{class:'row'},h('span',{class:'muted trainlab'},'')),h('canvas',{class:'loss','aria-label':'Courbe de perte'}),h('div',{class:'samples'}));}
   if(t.status==='error')b.append(h('div',{class:'err-txt'},t.message));
   if(t.status==='cancelled')b.append(h('p',{class:'muted'},'Entraînement annulé.'));
   if(t.status==='done')b.append(h('div',{class:'good'},h('span',{},'« '+t.lora+' » est ajoutée à ta liste de LoRA.'),h('button',{class:'btn primary',type:'button',onclick:()=>{S.loraSel[t.lora]=.8;S.prompt=P.trigger+', '+(S.prompt.replace(new RegExp('^'+P.trigger+', ?'),'')||'portrait, lumière dorée');S.wiz=null;S.screen='create';render();}},ic('create',14),'L’essayer dans Créer')));
   requestAnimationFrame(()=>paintTrain());}
  return b;}
 const S_label=()=>S.status?S.status.profile_label:'';
 async function upload(files){if(!files||!files.length)return;const fd=new FormData();[...files].forEach(f=>fd.append('files',f));try{toast('Envoi de '+files.length+' image(s)…');const r=await api(`/lora/projects/${W.id}/images`,{method:'POST',body:fd});W.proj=r.project;if(r.errors.length)toast(r.errors[0]);draw();}catch(e){toast(e.message);}}
 function footer(){const t=W.train||(W.proj&&W.proj.train)||{status:'idle'};const run=['running','queued'].includes(t.status);
  return h('div',{class:'w-foot'},h('button',{class:'btn',type:'button',disabled:W.step===0||run,onclick:async()=>{W.step--;W.est=null;draw();}},'Retour'),
   h('div',{class:'row'},run?h('button',{class:'btn danger',type:'button',onclick:guard(async()=>{await api(`/lora/projects/${W.id}/train/cancel`,{method:'POST'});})},'Annuler l’entraînement'):null,
   W.step<4?h('button',{class:'btn primary',type:'button',onclick:guard(next)},'Suivant'):(t.status==='done'?h('button',{class:'btn',type:'button',onclick:()=>{S.wiz=null;render();}},'Terminer'):h('button',{class:'btn primary',type:'button',disabled:run,onclick:guard(start)},ic('bolt',14),run?'Entraînement…':(t.status==='error'||t.status==='cancelled'?'Réessayer':'Lancer l’entraînement')))));}
 async function next(){
  if(W.step===0){if(!W.name.trim()){toast('Donne un nom à ta LoRA.');return;}if(!W.trigger.trim())W.trigger=slugify(W.name);
   if(!W.id){W.proj=await api('/lora/projects',{json:{name:W.name,kind:W.kind,trigger:W.trigger}});W.id=W.proj.id;}else await wizSave({name:W.name,trigger:W.trigger});}
  if(W.step===1&&!W.proj.images.length){toast('Ajoute au moins une image.');return;}
  if(W.step===3)await wizSave({settings:W.proj.settings});
  W.step++;await wizSave({step:W.step});draw();}
 async function start(){await wizSave({settings:W.proj.settings});W.train=await api(`/lora/projects/${W.id}/train`,{method:'POST'});draw();pollTrain();}
}
function LoraScreen(){if(S.wiz)return h('div',{class:'pagepad'},LoraWizard());
 const lib=h('div',{class:'loras'},S.loras.length?S.loras.map(l=>h('div',{class:'libcard'},h('div',{class:'projcard'},h('b',{},l.name),h('span',{class:'row'},l.mock?h('span',{class:'pill'},'démo'):null,h('button',{class:'btn sm icon danger',type:'button','aria-label':'Supprimer '+l.name,onclick:guard(async()=>{await api('/loras/'+l.name,{method:'DELETE'});await loadLoras();render();})},ic('trash',13)))),h('span',{class:'muted'},KIND[l.kind]+' · mot déclencheur : '+l.trigger),
  h('div',{class:'row'},h('button',{class:'btn sm',type:'button',onclick:()=>{S.loraSel[l.name]=.8;if(!S.prompt.toLowerCase().includes(l.trigger.toLowerCase()))S.prompt=(l.trigger+', '+S.prompt).replace(/, $/,'');S.screen='create';render();}},'Utiliser dans Créer')))):h('p',{class:'muted'},'Aucune LoRA installée.'));
 const projs=S.projects.filter(p=>p.train.status!=='done');
 return h('div',{class:'pagepad'},h('div',{class:'row',style:'justify-content:space-between;margin-bottom:10px'},h('h2',{class:'pagetitle',style:'margin:0'},'LoRA'),h('button',{class:'btn primary',type:'button',onclick:()=>{S.wiz=newWiz();render();}},ic('plus',14),'Nouvelle LoRA')),
  h('p',{class:'muted'},'Une LoRA apprend un visage, un objet, un style ou un concept à partir de tes images. L’entraînement se fait sur ton ordinateur : tes photos ne sortent jamais.'),
  h('h3',{class:'lbl',style:'margin:14px 0 8px'},'Mes LoRA'),lib,
  projs.length?[h('h3',{class:'lbl',style:'margin:14px 0 8px'},'Projets en cours'),h('div',{class:'loras'},projs.map(p=>h('div',{class:'libcard projcard'},h('span',{},h('b',{},p.name),' ',h('span',{class:'muted'},KIND[p.kind]+' · '+p.images.length+' images')),h('span',{class:'row'},h('button',{class:'btn sm',type:'button',onclick:guard(()=>openProject(p.id))},'Reprendre'),h('button',{class:'btn sm icon danger',type:'button','aria-label':'Supprimer le projet',onclick:guard(async()=>{await api('/lora/projects/'+p.id,{method:'DELETE'});S.projects=await api('/lora/projects');render();})},ic('trash',13))))))]:null);}

/* ---------- réglages ---------- */
function SettingsDialog(){const st=S.settings,v=st.values,patch={};const set=(k,val)=>patch[k]=val;
 const inp=(k,label,type='text',help)=>h('label',{class:'field'},h('span',{class:'lbl'},label),h('input',{type,value:v[k]??'',step:type==='number'?'any':null,oninput:e=>set(k,type==='number'?(e.target.value===''?null:+e.target.value):e.target.value)}),help?h('small',{},help):null);
 const sel=(k,label,opts,help)=>h('label',{class:'field'},h('span',{class:'lbl'},label),h('select',{onchange:e=>set(k,e.target.value)},opts.map(([val,l])=>h('option',{value:val,selected:String(v[k])===String(val)},l))),help?h('small',{},help):null);
 const close=()=>{S.dlg=null;render();};
 return h('div',{class:'veil',onclick:e=>{if(e.target.classList.contains('veil'))close();}},h('div',{class:'dlg',role:'dialog','aria-label':'Réglages'},h('div',{class:'row',style:'justify-content:space-between'},h('h2',{},'Réglages'),h('button',{class:'btn sm icon',type:'button','aria-label':'Fermer',onclick:close},ic('x',14))),
  st.gpu?h('p',{class:'muted'},`Carte détectée : ${st.gpu.name} · ${fr(st.gpu.total)} Go de VRAM`):h('p',{class:'muted'},'Aucune carte NVIDIA détectée.'),
  h('h3',{},'Modèle'),h('div',{class:'fgrid'},inp('model.label','Nom affiché'),inp('model.id','Identifiant Hugging Face','text','Téléchargé au premier usage. Laisse « Dossier local » vide pour l’utiliser.'),inp('model.path','Dossier local du modèle (facultatif)'),sel('model.dtype','Précision',[['bfloat16','bfloat16'],['float16','float16']])),
  h('h3',{},'Hugging Face'),h('div',{class:'fgrid'},inp('hf.token','Jeton d’accès (modèles protégés comme Krea 2)','password','Compte gratuit sur huggingface.co → accepte la licence du modèle → Settings › Access Tokens › type « Read » → colle le jeton ici. Il reste sur ce PC.')),h('h3',{},'Mémoire et moteur'),h('div',{class:'fgrid'},sel('profile','Profil mémoire',[['auto','Automatique'],...st.profiles.map(p=>[p.key,p.label])],st.detected_profile?'Profil détecté : '+st.detected_profile+' Go':null),sel('engine','Moteur',[['auto','Automatique'],['diffusers','Réel (GPU)'],['mock','Démonstration']],'Automatique : le moteur réel s’active quand un modèle est configuré et qu’un GPU est détecté.')),
  h('h3',{},'Génération'),h('div',{class:'fgrid'},inp('generation.draft.steps','Brouillon : étapes','number'),inp('generation.draft.guidance','Brouillon : guidance','number'),inp('generation.draft.scale','Brouillon : échelle de taille (0,5 = moitié)','number'),inp('generation.quality.steps','Qualité : étapes','number'),inp('generation.quality.guidance','Qualité : guidance','number')),
  h('h3',{},'Entraînement de LoRA'),h('div',{class:'fgrid'},sel('trainer.kind','Méthode',[['auto','Automatique'],['ai-toolkit','ai-toolkit'],['command','Commande personnalisée'],['mock','Simulation (démo)']]),inp('trainer.ai_toolkit_path','Dossier d’ai-toolkit (contient run.py)'),inp('trainer.model_path','Modèle pour l’entraînement (facultatif)'),inp('trainer.arch','Architecture ai-toolkit (facultatif)'),inp('trainer.command','Commande personnalisée','text','Jetons : {dataset} {output_dir} {name} {trigger} {steps} {rank} {lr} {resolution} {batch} {model}'),inp('captioner.model','Modèle de légendes (facultatif)','text','Modèle image→texte de transformers. Sans lui, les légendes sont très simples.')),
  h('div',{class:'row',style:'justify-content:flex-end'},h('button',{class:'btn',type:'button',onclick:close},'Annuler'),h('button',{class:'btn primary',type:'button',onclick:guard(async()=>{await api('/settings',{method:'PUT',json:patch});await loadSettings();await loadStatus();S.dlg=null;render();toast('Réglages enregistrés. Le modèle sera rechargé à la prochaine génération.');})},'Enregistrer'))));}

/* ---------- écrans ---------- */
function render(){const nav=[['create','Créer','create'],['edit','Retoucher','brush'],['gallery','Galerie','grid'],['lora','LoRA','layers']];const r=cur();const app=document.querySelector('.app');if(!app)return;
 const rail=h('nav',{class:'rail','aria-label':'Navigation'},nav.map(([k,l,i])=>h('button',{type:'button',class:S.screen===k?'on':'',onclick:()=>{S.screen=k;if(k!=='lora')S.wiz=null;render();}},ic(i,20),l)),h('div',{class:'sp'}),h('button',{type:'button',onclick:()=>{S.dlg=1;render();}},ic('gear',20),'Réglages'));
 let mid,insp;const s=S.status;
 if(S.screen==='create'){const ban=[];if(s&&s.simulated)ban.push(h('div',{class:'banner'},h('span',{},'Mode démonstration : aucun moteur IA n’est actif, les images sont des illustrations. Ouvre les réglages pour configurer le modèle.'),h('button',{class:'btn sm',type:'button',onclick:()=>{S.dlg=1;render();}},'Réglages')));
  if(s&&s.state==='error')ban.push(h('div',{class:'banner err'},h('span',{},s.error||'Erreur du moteur.')));
  mid=[h('div',{class:'canvasarea',style:'display:flex;flex-direction:column;gap:6px'},ban,h('div',{style:'flex:1;min-height:0'},Stage())),h('div',{class:'dock'},PromptBox(2),h('button',{class:'btn primary',style:'height:54px;padding:0 22px',type:'button',disabled:!!S.job,onclick:()=>generate()},ic('create',16),'Générer'))];
  insp=[h('div',{class:'sect'},h('span',{class:'lbl'},'Modèle'),ModelPick()),h('div',{class:'sect'},h('span',{class:'lbl'},'Mode'),ModeSeg()),h('div',{class:'sect'},h('span',{class:'lbl'},'Format'),RatioChips()),
   h('div',{class:'sect'},h('span',{class:'lbl'},'Nombre d’images'),Seg([[1,'1'],[2,'2'],[4,'4']],S.count,v=>{S.count=v;render();})),h('div',{class:'sect'},h('span',{class:'lbl'},'LoRA'),LoraList()),
   h('div',{class:'sect'},h('button',{class:'btn sm ghost',type:'button',onclick:()=>{S.showAdv=!S.showAdv;render();}},(S.showAdv?'▾ ':'▸ ')+'Réglages avancés'),S.showAdv?h('div',{class:'advanced'},
    h('label',{},'Seed (vide = aléatoire)',h('input',{type:'number',value:S.seed,oninput:e=>S.seed=e.target.value})),h('label',{},'Étapes (vide = automatique)',h('input',{type:'number',value:S.steps,oninput:e=>S.steps=e.target.value})),h('label',{},'Guidance (vide = automatique)',h('input',{type:'number',step:'0.1',value:S.guidance,oninput:e=>S.guidance=e.target.value})),
    h('label',{},'Prompt négatif',h('input',{type:'text',value:S.negative,oninput:e=>S.negative=e.target.value}))):null),
   h('div',{class:'sect'},h('span',{class:'lbl'},'Sélection'),Detail(r))];}
 else if(S.screen==='edit'){mid=h('div',{class:'pagepad'},r?Editor(r):h('div',{class:'empty'},h('b',{},'Aucune image à retoucher'),h('span',{},'Crée une image ou importe-en une depuis la galerie.')));insp=[h('div',{class:'sect'},h('span',{class:'lbl'},'Image source'),Detail(r),h('p',{class:'muted'},'Peins la zone à modifier, écris ce que tu veux à la place, puis applique. Le reste de l’image ne bouge pas. Le résultat s’ajoute à la galerie.'))];}
 else if(S.screen==='gallery'){const up=h('input',{type:'file',accept:'image/*',multiple:true,style:'display:none',onchange:guard(async()=>{for(const f of up.files){const fd=new FormData();fd.append('file',f);await api('/images/upload',{method:'POST',body:fd});}await loadGallery();render();})});
  mid=h('div',{class:'pagepad'},h('div',{class:'tools'},h('h2',{class:'pagetitle',style:'margin:0'},'Galerie · '+S.total+' image'+(S.total>1?'s':'')),h('input',{type:'text',placeholder:'Chercher dans les prompts…','aria-label':'Recherche',value:S.q,onkeydown:e=>{if(e.key==='Enter'){S.q=e.target.value;guard(async()=>{await loadGallery();render();})();}}}),
   h('button',{class:'btn sm'+(S.favOnly?' primary':''),type:'button','aria-pressed':S.favOnly,onclick:guard(async()=>{S.favOnly=!S.favOnly;await loadGallery();render();})},ic('heart',13),'Favoris'),h('button',{class:'btn sm',type:'button',onclick:()=>up.click()},ic('plus',13),'Importer une image'),up),
   S.gallery.length?Gallery(5,x=>{S.sel=x.id;render();}):h('div',{class:'empty'},h('b',{},'Rien ici pour l’instant'),h('span',{},'Tes images apparaîtront ici dès que tu en auras créé.')));
  insp=[h('div',{class:'sect'},h('span',{class:'lbl'},'Sélection'),r?h('img',{src:thumbUrl(r),alt:'',style:'width:100%;border-radius:6px'}):null,Detail(r))];}
 else{mid=LoraScreen();insp=[h('div',{class:'sect'},h('span',{class:'lbl'},'Astuce'),h('p',{class:'muted'},'Pour un visage, mélange les angles et les décors. Pour un style, garde une seule patte graphique. L’entraînement occupe la carte graphique : les générations attendent la fin.'))];}
 app.replaceChildren(rail,h('div',{class:'mid'},h('div',{style:'flex:1;min-height:0;display:flex;flex-direction:column'},mid),statusBar()),h('aside',{class:'insp'},insp),...(S.dlg?[SettingsDialog()]:[]));}

/* ---------- démarrage ---------- */
(async function boot(){
 const app=h('div',{class:'app c1'},h('div',{class:'empty',style:'flex:1'},h('b',{},'Studio K2'),h('span',{},'Démarrage du moteur local…')));document.getElementById('app').append(app);
 try{await Promise.all([loadStatus(),loadSettings(),loadGallery(),loadLoras(),loadModels()]);S.projects=await api('/lora/projects');}catch(e){app.replaceChildren(h('div',{class:'empty',style:'flex:1'},h('b',{},'Le moteur local ne répond pas'),h('span',{},e.message)));return;}
 render();
 setInterval(async()=>{try{await loadStatus();refreshStatusBar();}catch{}},1500);
 setInterval(async()=>{if(S.screen==='lora'&&!S.wiz){try{S.projects=await api('/lora/projects');}catch{}}},4000);
})();
