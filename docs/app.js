/* Deu Lar: código do site. Fica dentro de um bloco { } para não criar variáveis globais.
   Carregado no fim do <body>, depois de config.js. */
{
/* ================= base ================= */
const CFG=window.AA_CONFIG||{};
const API=(CFG.API||'').replace(/\/$/,'');
const KEY='aluguel-agil-v1';
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const norm=s=>String(s??'').normalize('NFKD').replace(/[̀-ͯ]/g,'').toLowerCase().trim();
const slug=s=>norm(s).replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
const brl=v=>v==null||isNaN(v)?'—':'R$ '+Math.round(v).toLocaleString('pt-BR');
const okLink=l=>/^https?:\/\//i.test(String(l||''));
const agora=()=>new Date().toISOString();
const PORTAIS={zap:['ZAP Imóveis','#ff7a1a'],vivareal:['Viva Real','#2f6fe4'],quintoandar:['QuintoAndar','#3c4cff'],olx:['OLX','#7b2ff7']};
const NOTAS=['Apartamento','Localização','Vista','Custo-benefício'];
const ZONAS={'zona-sul':'Zona Sul','centro':'Centro','zona-norte':'Zona Norte','zona-oeste':'Zona Oeste'};
const BAIRROS={'zona-sul':['Flamengo','Laranjeiras','Catete','Glória','Botafogo','Cosme Velho','Humaitá','Urca','Leme','Copacabana','Ipanema','Leblon','Lagoa','Jardim Botânico','Gávea','São Conrado'],
 'centro':['Centro','Lapa','Santa Teresa','Rio Comprido','Estácio','Cidade Nova','Gamboa','Saúde','Santo Cristo','Catumbi'],
 'zona-norte':['Tijuca','Grajaú','Vila Isabel','Maracanã','Andaraí','Praça da Bandeira','São Cristóvão','Méier','Engenho Novo','Cachambi','Todos os Santos','Penha','Vila da Penha','Madureira','Jardim Guanabara'],
 'zona-oeste':['Barra da Tijuca','Recreio dos Bandeirantes','Jacarepaguá','Freguesia (Jacarepaguá)','Taquara','Pechincha','Itanhangá','Campo Grande']};
const LOCAIS=[{id:'rio',tipo:'cidade',nome:'Rio de Janeiro',sub:'cidade toda'},
 ...Object.entries(ZONAS).map(([id,nome])=>({id,tipo:'zona',nome,sub:'região'})),
 ...Object.entries(BAIRROS).flatMap(([z,l])=>l.map(n=>({id:slug(n),tipo:'bairro',nome:n,sub:ZONAS[z]})))];
const LOC=Object.fromEntries(LOCAIS.map(l=>[l.id,l]));
function migrarLocal(l){if(l&&typeof l==='object')return l;const o=LOC[l];if(!o)return null;
 return{id:'v1:'+l,antigo:l,tipo:o.tipo,nome:o.nome,sub:o.tipo==='cidade'?'Cidade · RJ':o.tipo==='zona'?'Região · Rio de Janeiro, RJ':o.sub+' · Rio de Janeiro, RJ',cidade:'Rio de Janeiro',uf:'RJ'}}
function migrarCrit(c){if(c&&Array.isArray(c.locais))c.locais=c.locais.map(migrarLocal).filter(Boolean);return c}
const rotuloLocal=l=>l.tipo==='bairro'?l.nome+(l.cidade&&l.cidade!==l.nome?', '+l.cidade:''):l.tipo==='zona'?l.nome+(l.cidade?' · '+l.cidade:''):l.nome+(l.uf?' / '+l.uf:'');

function novo(){return{v:1,criterios:null,imoveis:{},vistos:{},historico:[],ultimaBusca:0,ord:0}}
let S=novo();
try{const t=localStorage.getItem(KEY);if(t)S=Object.assign(novo(),JSON.parse(t))}catch(e){}
let user=null,sb=null,tSync=0;
const gravar=()=>{try{localStorage.setItem(KEY,JSON.stringify(S));return true}catch(e){return false}};
// mantém o navegador leve: tira da memória o que não aparece mais e guarda menos fotos do que já foi descartado
function compactar(forte){for(const[k,a]of Object.entries(S.imoveis)){
  if(a.status==='fila'&&a.velho){delete S.imoveis[k];continue}
  if(a.status==='nao'){a.fotos=(a.fotos||[]).slice(0,forte?0:1);delete a.titulo}
  else if(a.status==='fila')a.fotos=(a.fotos||[]).slice(0,forte?3:6)}}
let avisouCheio=false;
function salvar(){let ok=gravar();if(!ok){compactar(false);ok=gravar()}if(!ok){compactar(true);ok=gravar()}
 if(!ok&&!avisouCheio){avisouCheio=true;setTimeout(()=>toast(user?'O navegador está sem espaço, mas seus interesses seguem salvos na sua conta.':'O navegador está sem espaço para salvar. Crie uma conta para não perder seus interesses.'),50)}
 if(user&&sb){clearTimeout(tSync);tSync=setTimeout(sincronizar,1200)}}
function enxuto(){const im={};for(const[k,v]of Object.entries(S.imoveis))if(v.status!=='fila')im[k]=v;
 return{v:1,criterios:S.criterios,imoveis:im,historico:S.historico.slice(0,10),cliques:S.cliques||{}}}
async function sincronizar(){if(!user||!sb)return;try{await sb.from('perfis').upsert({user_id:user.id,estado:enxuto(),atualizado_em:agora()})}catch(e){}}

/* ================= regras ================= */
const total=a=>a.total!=null?a.total:(a.aluguel==null?null:a.aluguel+(a.condominio||0)+(a.iptu||0));
const geral=a=>{const v=NOTAS.map(n=>(a.notas||{})[n]).filter(x=>typeof x==='number');return v.length?Math.round(v.reduce((s,x)=>s+x,0)/v.length*10)/10:null};
function cabe(a){const c=S.criterios;if(!c)return true;const custo=c.so_aluguel?a.aluguel:total(a);
 return(custo==null||((!c.max_preco||custo<=c.max_preco)&&custo>=(c.min_preco||0)))&&(!a.area||(a.area>=(c.area_min||0)&&(!c.area_max||a.area<=c.area_max)))&&(!c.quartos_min||(a.quartos||0)>=c.quartos_min)}
const lerN=v=>{const n=parseInt(String(v).replace(/\D/g,''),10);return isNaN(n)?0:Math.min(n,9999999)};
const fmtN=n=>Math.round(n).toLocaleString('pt-BR');
const temFoto=a=>(a.fotos||[]).length?0:1;
const fila=()=>Object.values(S.imoveis).filter(a=>a.status==='fila'&&!a.velho&&ATIVAS.includes(a.fonte)&&cabe(a)).sort((a,b)=>(temFoto(a)-temFoto(b))||a.ord-b.ord);
const matches=()=>Object.values(S.imoveis).filter(a=>a.status==='match');
function decidido(a){const links=new Set([a.link,...(a.tambem_em||[]).map(x=>x.link)]);const ch=(a.chave_imovel||[]).join('|');
 return Object.values(S.imoveis).find(b=>b.status!=='fila'&&(b.id===a.id||links.has(b.link)||(b.tambem_em||[]).some(x=>links.has(x.link))||(ch&&ch!=='|0|0'&&(b.chave_imovel||[]).join('|')===ch)))}
function resumoCrit(c){if(!c)return'';const l=c.locais.map(i=>typeof i==='object'?rotuloLocal(i):(LOC[i]?.nome||i));
 return(l.length>2?l.slice(0,2).join(', ')+' +'+(l.length-2):l.join(' e '))+' · '+(c.min_preco?brl(c.min_preco)+' a '+(c.max_preco&&c.max_preco<50000?fmtN(c.max_preco):'∞'):'até '+(c.max_preco&&c.max_preco<50000?brl(c.max_preco):'qualquer valor'))+(c.area_min||c.area_max?' · '+(c.area_min&&c.area_max?c.area_min+' a '+c.area_max+' m²':c.area_min?c.area_min+'m²+':'até '+c.area_max+' m²'):'')+(c.quartos_min?' · '+c.quartos_min+'+ qto':'')}

/* ================= servidor ================= */
let online=null,job=null,tPoll=0,ATIVAS=['zap','vivareal','olx'];
function marcaEstado(){for(const el of[$('#estado'),$('#estado-m')]){el.className='estado '+(online?'ok':online===false?'':'liga');
 const s=el.querySelector('span');if(s)s.textContent=online?'Conectado aos portais':online===false?'Portais indisponíveis':'Conectando aos portais…'}}
async function acordar(){const t0=Date.now();
 while(Date.now()-t0<95000){try{const r=await fetch(API+'/api/status',{cache:'no-store'});if(r.ok){const d=await r.json();if(d.fontes&&Object.keys(d.fontes).length){ATIVAS=Object.keys(d.fontes);if(!ATIVAS.includes('olx'))ATIVAS.push('olx');textoFontes()}
  online=true;marcaEstado();atualizaEspera();return true}}catch(e){}
  await new Promise(r=>setTimeout(r,4000))}
 online=false;marcaEstado();atualizaEspera();return false}
function atualizaEspera(){if(aba()==='descobrir'&&!fila().length)render(true)}
async function buscar(refazendo){if(!S.criterios)return;clearTimeout(tPoll);
 Object.values(S.imoveis).forEach(a=>{if(a.status==='fila')a.velho=true});
 const meu=job={status:'ligando',resumo:{},feitos:0,total:1,novos:0,refeita:!!refazendo};render();
 const desfaz=()=>Object.values(S.imoveis).forEach(x=>delete x.velho);
 if(!online&&!(await acordar())){if(job!==meu)return;job={status:'erro',msg:'servidor'};desfaz();render();return}
 if(job!==meu)return;
 try{const r=await fetch(API+'/api/buscar',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...S.criterios})});
  const d=await r.json().catch(()=>({}));if(job!==meu)return;if(!r.ok)throw new Error(d.erro||('HTTP '+r.status));
  Object.assign(meu,{id:d.id,status:'rodando'});poll()}
 catch(e){if(job!==meu)return;job={status:'erro',msg:e.message};desfaz();render()}}
// cada busca tem a sua consulta: respostas de uma busca antiga são ignoradas.
// Atualização leve: meu.rec = quantos anúncios desta busca já chegaram; o servidor manda só os seguintes (?desde=).
// meu.n continua sendo o total de anúncios da busca (n_total do servidor).
async function poll(tent=0){clearTimeout(tPoll);const meu=job;if(!meu||!meu.id)return;
 try{const r=await fetch(API+'/api/busca/'+meu.id+'?desde='+(meu.rec||0),{cache:'no-store'});
  if(job!==meu)return;
  if(r.status===404){if(!meu.refeita)return buscar(true);throw new Error('a busca se perdeu no servidor')}
  const d=await r.json();if(job!==meu)return;if(!r.ok)throw new Error(d.erro||('HTTP '+r.status));
  const lote=d.anuncios||[];let novos=0;for(const a of lote)if(receber(a))novos++;
  // servidor novo (tem n_total) entende ?desde=; servidor antigo manda sempre a lista inteira
  const leve=d.n_total!=null&&typeof d.desde==='number';if(leve)meu.rec=d.desde+lote.length;
  // bairros/cidades de tudo que o servidor achou (a busca no OLX por zona usa)
  const bs=lote.map(a=>({municipio:a.municipio,bairro:a.bairro}));meu.bairros=leve?(meu.bairros||[]).concat(bs):bs;
  const fimServ=d.status==='pronto'||d.status==='erro';
  Object.assign(meu,{resumo:d.resumo||{},feitos:d.feitos,total:d.total,erros:d.erros||[],descartes:d.descartes||{},n:d.n_total??d.n??lote.length});meu.novos+=novos;
  const vaiOlx=fimServ&&olxExt()&&!meu.olx;
  if(fimServ){S.ultimaBusca=Date.now();
   if(d.status==='pronto')S.historico=[{c:S.criterios,em:agora(),n:meu.n},...S.historico.filter(h=>JSON.stringify(h.c)!==JSON.stringify(S.criterios))].slice(0,8);
   compactar(false)}
  meu.status=vaiOlx?'olx':fimServ?(d.status==='erro'&&!meu.n?'erro':'pronto'):d.status;
  if(d.status==='erro'&&!meu.n)meu.msg=(d.erros||[])[0]||'falha na busca';
  if(fimServ&&!vaiOlx)meu.fim=true;
  salvar();
  const a=aba();
  if(a==='descobrir'){if(!document.querySelector('.carta.topo')||(fimServ&&!fila().length))render(true);else{contadores();if(!document.querySelector('.carta.atras')&&fila()[1])render(true)}}
  else if(a==='itens'&&(novos||fimServ))render(true);else contadores();
  if(!fimServ){tPoll=setTimeout(()=>poll(0),1600);return}
  if(vaiOlx){render(true);try{await buscarOLX(meu.bairros,meu)}catch(e){meu.olx={erro:String(e.message||e)}}
   if(job!==meu)return;meu.status='pronto';meu.fim=true;salvar();render(true)}}
 catch(e){if(job!==meu)return;
  if(tent<3){tPoll=setTimeout(()=>poll(tent+1),2000*(tent+1));return}   // internet instável: tenta de novo antes de desistir
  job={status:'erro',msg:e.message};Object.values(S.imoveis).forEach(x=>delete x.velho);render()}}
function nomesFontes(){const n=ATIVAS.map(f=>(PORTAIS[f]||[f])[0]);return n.length>1?n.slice(0,-1).join(', ')+' e '+n[n.length-1]:n[0]}
function textoFontes(){const n=ATIVAS.map(f=>(PORTAIS[f]||[f])[0]);const el=$('#fontes-txt');if(el)el.textContent='Imóveis do '+(n.length>1?n.slice(0,-1).join(', ')+' e '+n[n.length-1]:n[0])+'. O contato e o aluguel são feitos no portal de cada anúncio.'}

/* ===== OLX: a busca roda no navegador da pessoa, pela extensão "Deu Lar · OLX" ===== */
const olxExt=()=>document.documentElement.dataset.deularOlx||'';
let olxSeq=0;const olxPend={};
window.addEventListener('message',e=>{if(e.source!==window||!e.data)return;const d=e.data;
 if(d.deular==='olx-pronta'){if(!ATIVAS.includes('olx')){ATIVAS.push('olx');textoFontes()}if(typeof render==='function'&&S)render(true)}
 if(d.deular==='olx-resposta'&&olxPend[d.id]){olxPend[d.id](d);delete olxPend[d.id]}});
function olxPagina(url){return new Promise(res=>{const id=++olxSeq;olxPend[id]=res;window.postMessage({deular:'olx-pedido',id,url},location.origin);
 setTimeout(()=>{if(olxPend[id]){delete olxPend[id];res({ok:false,erro:'tempo esgotado'})}},30000)})}
const slugOlx=s=>norm(s).replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'');
function extrairOlx(html){const re=/self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)/g;let m,t='';
 while((m=re.exec(html)))try{t+=JSON.parse(m[1])}catch(e){}
 const k=t.indexOf('"ads":[');if(k<0)return null;let d=0,str=false,esc=false;
 for(let j=k+6;j<t.length;j++){const c=t[j];if(str){if(esc)esc=false;else if(c==='\\')esc=true;else if(c==='"')str=false;continue}
  if(c==='"')str=true;else if(c==='['||c==='{')d++;else if(c===']'||c==='}'){if(--d===0){try{return JSON.parse(t.slice(k+6,j+1))}catch(e){return null}}}}
 return null}
const numBR=s=>{const m=String(s??'').replace(/\./g,'').match(/\d+/);return m?+m[0]:null};
const COMPACTO_TIPO=/kitchenette|kitnet|loft|studio|quarto|temporada/i,COMPACTO_TIT=/kit ?net|kitchenette|conjugad|\bst[uú]dio\b|\bloft\b|temporada/i;
function anuncioOlx(ad,loc){const P={};for(const p of ad.properties||[])P[p.name]=p.value;
 const tipo=P.real_estate_type||'';if(!/^aluguel/i.test(tipo)||COMPACTO_TIPO.test(tipo)||COMPACTO_TIT.test(ad.subject||''))return null;
 const aluguel=numBR(ad.priceValue||ad.price);if(!aluguel||aluguel<300)return null;
 const L=ad.locationDetails||{};const area=numBR(P.size),cond=numBR(P.condominio),iptu=numBR(P.iptu);
 const bairro=L.neighbourhood||'',muni=L.municipality||'';
 return{id:'olx:'+ad.listId,fonte:'olx',portal:'OLX',link:ad.url,bairro,rua:'',municipio:muni,area,quartos:numBR(P.rooms),banheiros:numBR(P.bathrooms),vagas:numBR(P.garage_spaces),
  aluguel,condominio:cond,iptu,total:aluguel+(cond||0)+(iptu||0),total_inclui_taxas:false,titulo:ad.subject||'',tipo,
  fotos:(ad.images||[]).map(i=>i.original).filter(Boolean).slice(0,12),obs:'',tambem_em:[],
  chave_imovel:[norm(bairro),Math.round(area||0),Math.round(aluguel/10)],local_id:loc.id}}
async function buscarOLX(anunciosPortais,meu){meu=meu||job;const c=S.criterios;if(!c||!olxExt())return 0;
 const bairrosDe={};for(const a of anunciosPortais||[]){const k=norm(a.municipio);(bairrosDe[k]=bairrosDe[k]||new Set()).add(norm(a.bairro))}
 const q=new URLSearchParams();if(c.max_preco)q.set('pe',String(c.max_preco));if(c.min_preco)q.set('ps',String(Math.round(c.min_preco*0.6)));
 let novos=0;meu.olx={feitos:0,total:c.locais.length,erro:''};
 for(const l of c.locais){if(job!==meu)return novos;if(typeof l!=='object'||!l.uf||!l.cidade){meu.olx.feitos++;continue}
  const caminho='estado-'+l.uf.toLowerCase()+'/'+slugOlx(l.cidade)+(l.tipo==='bairro'&&l.bairro?'/'+slugOlx(l.bairro):'');
  const alvo=l.tipo==='bairro'?norm(l.bairro||l.nome):'';const zona=l.tipo==='zona'?bairrosDe[norm(l.cidade)]:null;
  for(let pg=1;pg<=2;pg++){const qs=new URLSearchParams(q);if(pg>1)qs.set('o',String(pg));const s2=qs.toString();
   const r=await olxPagina('https://www.olx.com.br/imoveis/aluguel/apartamentos/'+caminho+(s2?'?'+s2:''));
   if(job!==meu)return novos;if(!r.ok){meu.olx.erro=r.status?('OLX respondeu '+r.status):(r.erro||'falhou');break}
   const ads=extrairOlx(r.html||'');if(!ads){meu.olx.erro='página do OLX sem anúncios';break}
   for(const ad of ads){const a=anuncioOlx(ad,l);if(!a)continue;
    if(norm(a.municipio)!==norm(l.cidade))continue;
    if(alvo&&!(norm(a.bairro).includes(alvo)||alvo.includes(norm(a.bairro))))continue;
    if(zona&&!zona.has(norm(a.bairro)))continue;
    const ch=a.chave_imovel.join('|');const igual=ch.endsWith('|0|0')?null:Object.values(S.imoveis).find(b=>b.fonte!=='olx'&&(b.chave_imovel||[]).join('|')===ch);
    if(igual){if(!(igual.tambem_em||[]).some(x=>x.fonte==='olx'))(igual.tambem_em=igual.tambem_em||[]).push({fonte:'olx',portal:'OLX',link:a.link});continue}
    if(receber(a))novos++}
   if(ads.length<40)break}
  meu.olx.feitos++;salvar();if(aba()==='itens'||(aba()==='descobrir'&&!document.querySelector('.carta.topo')))render(true);else contadores()}
 meu.novos=(meu.novos||0)+novos;meu.n=(meu.n||0)+novos;return novos}

function receber(a){const ex=S.imoveis[a.id];
 if(ex){if(ex.status==='fila'){Object.assign(ex,a,{status:'fila',ord:ex.ord});delete ex.velho}return false}
 if(decidido(a))return false;S.imoveis[a.id]={...a,status:'fila',ord:++S.ord,visto:agora()};return true}

/* ================= telas ================= */
const ABAS=['inicio','itens','descobrir','visitas','recuperar','criterios','conta'];
const aba=()=>{const h=location.hash.slice(1);if(h==='matches')return'visitas';return ABAS.includes(h)?h:'descobrir'};
function contadores(){$('#n-itens').textContent=fila().length||'';$('#n-int').textContent=matches().length||'';
 document.querySelectorAll('.lado .nav,.lado .perfil').forEach(n=>{if(n.getAttribute('href')==='#'+aba())n.setAttribute('aria-current','page');else n.removeAttribute('aria-current')})}
// Fotos do ZAP/Viva Real vêm do redimensionador deles em 800x600 (portais.py). Na carta e nas listas usamos
// 600x450 (menos dados no celular); nos detalhes, o tamanho grande. Se a versão menor falhar, cai na grande.
const miniFoto=u=>String(u).replace(/^(https:\/\/resizedimgs\.[^/]+\/)crop\/800x600\//,'$1crop/600x450/');
function fotoHTML(a,i=0,classe='',grande=false){const f=(a.fotos||[])[i];const src=f&&!grande?miniFoto(f):f;
 return f?'<img src="'+esc(src)+'"'+(src!==f?' data-g="'+esc(f)+'"':'')+' alt="" loading="lazy" referrerpolicy="no-referrer" class="'+classe+'" onerror="if(this.dataset.g){const g=this.dataset.g;this.removeAttribute(\'data-g\');this.src=g}else this.outerHTML=\'<div class=vazia><svg class=i><use href=#i-casa /></svg></div>\'">'
  :'<div class="vazia"><svg class="i"><use href="#i-casa"/></svg></div>'}
const portal=a=>PORTAIS[a.fonte]||[a.portal||'Portal','#999'];
// o portal vê no analytics dele quantas visitas o Deu Lar mandou
function linkUTM(l){try{const u=new URL(l);u.searchParams.set('utm_source','deular');u.searchParams.set('utm_medium','referral');u.searchParams.set('utm_campaign','deular_app');return u.toString()}catch(e){return l}}
const aPortal=(link,fonte,cls,dentro)=>'<a class="'+cls+'" href="'+esc(linkUTM(link))+'" target="_blank" rel="noopener" data-portal="'+esc(fonte)+'">'+dentro+'</a>';
const outros=a=>{const v=new Set([a.fonte]);return(a.tambem_em||[]).filter(x=>okLink(x.link)&&!v.has(x.fonte)&&v.add(x.fonte))};
function specs(a){return[a.area?a.area+' m²':'',a.quartos!=null?a.quartos+(a.quartos===1?' quarto':' quartos'):'',a.banheiros?a.banheiros+(a.banheiros===1?' banheiro':' banheiros'):'',a.vagas?a.vagas+(a.vagas===1?' vaga':' vagas'):''].filter(Boolean).map(s=>'<span>'+s+'</span>').join('')}
function comp(a){if(a.fonte==='quintoandar'&&a.total_inclui_taxas)return'Aluguel '+brl(a.aluguel)+(a.condominio?' · Cond.+IPTU '+brl(a.condominio):'')+' · total com seguro e taxa';
 return['Aluguel '+brl(a.aluguel),a.condominio!=null?'Cond. '+brl(a.condominio):'Cond. não informado',a.iptu?'IPTU '+brl(a.iptu):''].filter(Boolean).join(' · ')}

/* ---- critérios ---- */
let rascunho=null;
let sugRel=[],sugBusca=[],tAuto=0,qAuto='';
function telaCriterios(){const c=rascunho||(rascunho=migrarCrit(JSON.parse(JSON.stringify(S.criterios||{locais:[],max_preco:4500,area_min:30,quartos_min:0,so_aluguel:false}))));
 const ids=new Set(c.locais.flatMap(l=>[l.id,chaveLocal(l)]));const rel=sugRel.filter(x=>!ids.has(x.id)&&!ids.has(chaveLocal(x)));
 const primeira=!S.criterios;
 return'<div class="crit"><h1>'+(apelido()?'Oi, '+esc(apelido())+'. ':'')+(primeira?'Seu próximo lar, <em>em poucos toques</em>':'Ajustar critérios')+'</h1>'+
 '<div class="bloco"><div class="rot">Onde?</div>'+(c.locais.length?'<div class="chips" id="sel">'+c.locais.map(l=>'<button class="chip on" data-tira="'+esc(l.id)+'" title="'+esc(l.sub||'')+'">'+esc(rotuloLocal(l))+'<svg class="i x"><use href="#i-x"/></svg></button>').join('')+'</div>':'')+
 '<div class="busca-local"><svg class="i"><use href="#i-mais"/></svg><input id="q-local" autocomplete="off" placeholder="'+(c.locais.length?'Adicionar outro lugar':'Cidade, bairro ou região. Ex.: Zona Sul, São Paulo')+'" aria-label="Buscar cidade, bairro ou região"><div class="sug" id="sug" hidden></div></div><small class="osm">Locais: © colaboradores do <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a></small>'+
 (rel.length?'<div class="sugs"><span>Talvez você goste também</span><div class="chips">'+rel.slice(0,8).map(x=>'<button class="chip" data-rel="'+esc(x.id)+'"><svg class="i x"><use href="#i-mais"/></svg>'+esc(rotuloLocal(x))+'</button>').join('')+'</div></div>':'')+'</div>'+
 '<div class="bloco"><div class="rot">Quanto quer pagar por mês?</div><div class="faixa">'+
  '<label class="campo-f"><span>Mínimo</span><div class="pre">R$<input type="text" inputmode="numeric" id="n-pmin" placeholder="0" value="'+(c.min_preco?fmtN(c.min_preco):'')+'"></div></label><i>até</i>'+
  '<label class="campo-f"><span>Máximo</span><div class="pre">R$<input type="text" inputmode="numeric" id="n-pmax" placeholder="Sem limite" value="'+(c.max_preco&&c.max_preco<50000?fmtN(c.max_preco):'')+'"></div></label></div>'+
 '<label class="linha">Somar condomínio e IPTU no valor<span class="sw"><input type="checkbox" id="c-soma"'+(c.so_aluguel?'':' checked')+'><span></span></span></label></div>'+
 '<div class="bloco"><div class="rot">Tamanho do apartamento</div><div class="faixa">'+
  '<label class="campo-f"><span>Mínimo</span><div class="pre"><input type="text" inputmode="numeric" id="n-amin" placeholder="0" value="'+(c.area_min||'')+'">m²</div></label><i>até</i>'+
  '<label class="campo-f"><span>Máximo</span><div class="pre"><input type="text" inputmode="numeric" id="n-amax" placeholder="Sem limite" value="'+(c.area_max||'')+'">m²</div></label></div>'+
 '<div class="chips">'+[[0,'Qualquer'],[1,'1+ quarto'],[2,'2+ quartos'],[3,'3+ quartos']].map(([v,t])=>'<button class="chip'+(c.quartos_min===v?' on':'')+'" data-qto="'+v+'">'+t+'</button>').join('')+'</div></div>'+
 (S.historico.length?'<div class="bloco"><div class="rot" style="font-size:14px;color:var(--mut)">Buscas recentes</div><div class="recentes">'+S.historico.slice(0,4).map((h,i)=>'<button data-hist="'+i+'">'+esc(resumoCrit(h.c))+'</button>').join('')+'</div></div>':'')+
 '<button class="btn pri" id="ir">Ver imóveis</button></div>'}

/* ---- descobrir ---- */
const MOTIVOS={'acima do preço':'ficaram acima do seu valor (contando condomínio e IPTU)','quartos':'tinham menos quartos','área':'ficaram fora do tamanho','kitnet/estúdio/loft':'eram kitnet, estúdio ou loft','sem preço':'não informavam o preço','fora dos locais':'eram de outros bairros'};
function etapa(){if(job.status==='ligando')return['Conectando aos portais…','Na primeira busca do dia pode levar até um minuto.'];
 if(job.status==='olx')return['Consultando o OLX…','Os imóveis aparecem aqui assim que chegam.'];
 const faltam=ATIVAS.filter(k=>k!=='olx'&&!(k in(job.resumo||{}))).map(k=>(PORTAIS[k]||[k])[0]);
 return faltam.length?['Consultando '+(faltam.length>1?faltam.slice(0,-1).join(', ')+' e '+faltam.slice(-1):faltam[0])+'…','Os imóveis aparecem aqui assim que chegam.']:['Juntando anúncios repetidos…','Quase lá.']}
function chipsPortais(){return'<div class="prog">'+ATIVAS.map(k=>[k,PORTAIS[k]||[k]]).map(([k,[n]])=>{if(k==='olx'){const o=job&&job.olx;const ok=o&&o.feitos>=o.total&&!o.erro;return '<span class="'+(ok?'ok':'')+'">'+n+(!olxExt()?' · ative a extensão':ok?' · '+Object.values(S.imoveis).filter(a=>a.fonte==='olx').length:o&&o.erro?' · indisponível':'')+'</span>'}
  const r=(job&&job.resumo)||{};return '<span class="'+(k in r?'ok':'')+'">'+n+(k in r?' · '+r[k]:'')+'</span>'}).join('')+'</div>'}
function portaisFalharam(){const e=(job&&job.erros)||[];return ATIVAS.filter(k=>k!=='olx').map(k=>(PORTAIS[k]||[k])[0]).filter(n=>e.some(x=>String(x).startsWith(n)))}
function telaEspera(){const c=S.criterios;
 const esq='<div class="carta esq" aria-hidden="true"><div class="foto"></div><div class="info"><i></i><i></i><i></i></div></div>';
 if(!job&&online==null||job&&!job.fim&&job.status!=='erro'){const[t,sub]=job?etapa():['Conectando aos portais…','Na primeira busca do dia pode levar até um minuto.'];
  return esq+'<div class="esperando sobre"><div><div class="luz"><svg class="i"><use href="#i-casa"/></svg></div><h2>'+t+'</h2><div>'+sub+'</div>'+chipsPortais()+'</div></div>'}
 if(!job&&online===false||job&&job.status==='erro'){const m=String((job&&job.msg)||'');const limite=/muitas buscas/i.test(m);
  return'<div class="esperando"><div><h2>'+(limite?'Muitas buscas seguidas':'Não consegui falar com os portais agora')+'</h2><div>'+(limite?'Espere alguns minutos e tente de novo.':'Pode ser a internet ou os portais fora do ar. Tente de novo em instantes.')+'</div><p><button class="btn sol" id="de-novo">Tentar de novo</button></p></div></div>'}
 const J=job||{fim:true,n:-1};const falhou=portaisFalharam();const aviso=falhou.length?'<p class="aviso">'+esc(falhou.join(' e '))+(falhou.length>1?' não responderam':' não respondeu')+' nesta busca. <button class="lnk" id="de-novo">Tentar de novo</button></p>':'';
 if(!J.n){const d=J.descartes||{};const tot=Object.values(d).reduce((a,b)=>a+b,0);
  const mot=Object.entries(d).filter(([k,v])=>v&&MOTIVOS[k]).sort((a,b)=>b[1]-a[1]).slice(0,3).map(([k,v])=>'<li><b>'+v+'</b> '+MOTIVOS[k]+'</li>').join('');
  const at=[];if(c.max_preco&&c.max_preco<50000)at.push('<button class="chip" data-atalho="preco">Até '+brl(Math.ceil(c.max_preco*1.2/100)*100)+'</button>');
  if(c.area_min)at.push('<button class="chip" data-atalho="area">Qualquer tamanho</button>');
  if(c.quartos_min)at.push('<button class="chip" data-atalho="quartos">Qualquer nº de quartos</button>');
  return'<div class="esperando"><div><h2>Nenhum imóvel com esses critérios</h2>'+(tot?'<div>Os portais mostraram '+tot+' anúncio'+(tot>1?'s':'')+', mas:</div><ul class="motivos">'+mot+'</ul>':'<div>Tente outros bairros ou um valor maior.</div>')+aviso+
   (at.length?'<div class="chips atalhos">'+at.join('')+'</div>':'')+'<p class="fila-btn" style="justify-content:center"><a class="btn" href="#criterios">Ajustar critérios</a></p></div></div>'}
 const ni=matches().length;
 return'<div class="esperando"><div><div class="luz"><svg class="i"><use href="#i-cor"/></svg></div><h2>Você viu todos desta busca</h2><div>'+(ni?'Você marcou '+ni+' imóve'+(ni>1?'is':'l')+' como interesse.':'Nenhum interesse marcado ainda.')+' Novos anúncios aparecem quando você busca de novo.</div>'+aviso+
  '<p class="fila-btn" style="justify-content:center">'+(ni?'<a class="btn sol" href="#visitas">Ver interessados</a>':'')+'<a class="btn" href="#criterios">Ajustar critérios</a><button class="btn" id="de-novo">Buscar de novo</button></p></div></div>'}

let histDec=[];
function telaDescobrir(){if(!S.criterios){location.hash='#criterios';return''}
 const f=fila();const top=f[0],seg=f[1];
 let h='<div class="desc"><div class="barra-d"><span class="resumo">'+esc(resumoCrit(S.criterios))+'</span><a class="btn min" href="#criterios"><svg class="i"><use href="#i-ajuste"/></svg>Ajustar critérios</a></div><div class="pilha" id="pilha">';
 if(!top)h+=telaEspera();
 else{if(seg)h+=carta(seg,'atras');h+=carta(top,'topo',!S.dica)}
 h+='</div>';
 if(top){const[pn]=portal(top);h+='<div class="acoes"><span class="ac"><button class="circ pq" id="b-volta" aria-label="Desfazer" '+(histDec.length?'':'disabled style="opacity:.4"')+'><svg class="i"><use href="#i-volta"/></svg></button><small>Desfazer</small></span>'+
  '<span class="ac"><button class="circ" id="b-nao" aria-label="Passar"><svg class="i"><use href="#i-x"/></svg></button><small>Passo</small></span>'+
  (okLink(top.link)?aPortal(top.link,top.fonte,'ver','<span>Ver <span class="lg">no '+esc(pn)+'</span><span class="sm">anúncio</span></span><svg class="i" style="width:16px;height:16px"><use href="#i-ext"/></svg>'):'')+
  '<span class="ac"><button class="circ sim" id="b-sim" aria-label="Quero"><svg class="i"><use href="#i-cor"/></svg></button><small>Quero</small></span></div>'}
 return h+'</div>'}
const semCond=a=>a.condominio==null&&a.fonte!=='quintoandar'&&!(S.criterios&&S.criterios.so_aluguel);
const sufixo=a=>'<small> /mês'+(semCond(a)?' + condomínio':'')+'</small>';
function carta(a,cls,dica){const[pn,pc]=portal(a);const n=Math.min((a.fotos||[]).length,12);
 return'<article class="carta '+cls+'" data-id="'+esc(a.id)+'" data-f="0"><div class="foto">'+fotoHTML(a)+
 (n>1?'<div class="dots">'+Array.from({length:n},(_,i)=>'<i class="'+(i?'':'on')+'"></i>').join('')+'</div>':'')+
 '<span class="portal"><i style="background:'+pc+'"></i>Anúncio do '+esc(pn)+(outros(a).length?' · também no '+esc(outros(a).map(x=>x.portal).join(', ')):'')+'</span>'+
 '<span class="selo sim">QUERO</span><span class="selo nao">PASSO</span>'+
 (dica?'<div class="dica" aria-hidden="true"><div class="dica-l"><span>← Passo</span><span>Quero →</span></div><small>Arraste a carta ou use os botões · toque na foto para ver as outras</small></div>':'')+'</div>'+
 '<div class="info"><div class="preco">'+brl(total(a))+sufixo(a)+'</div><div class="comp">'+esc(comp(a))+'</div>'+
 '<div class="onde"><b>'+esc(a.bairro)+'</b>'+(a.municipio?', '+esc(a.municipio):'')+(a.rua?' · '+esc(a.rua):'')+'</div><div class="specs">'+specs(a)+'<span class="det-b">Detalhes ›</span></div></div></article>'}
let saindo=false;
function decidir(id,status,animar){if(saindo)return;const a=S.imoveis[id];if(!a||a.status!=='fila')return;
 const el=document.querySelector('.carta.topo');
 const fim=()=>{saindo=false;histDec.push({id,antes:a.status});a.status=status;a.decidido=agora();S.dica=1;salvar();render();
  if(status==='match'){const m=document.createElement('div');m.className='match';m.innerHTML='<span><svg class="i"><use href="#i-cor"/></svg>Deu lar!</span>';document.body.appendChild(m);setTimeout(()=>m.remove(),950)}};
 if(animar&&el){saindo=true;el.style.pointerEvents='none';el.style.transform='translate('+(status==='match'?140:-140)+'%,40px) rotate('+(status==='match'?24:-24)+'deg)';el.style.opacity='0';setTimeout(fim,260)}else fim()}
function desfazer(){if(saindo)return;const h=histDec.pop();if(!h)return;const a=S.imoveis[h.id];if(a){a.status=h.antes;a.ord=0;delete a.velho}salvar();render()}
function ligarGestos(){const el=document.querySelector('.carta.topo');if(!el)return;
 let x0=0,y0=0,dx=0,dy=0,ativo=false,mov=false;const sim=el.querySelector('.selo.sim'),nao=el.querySelector('.selo.nao');
 el.addEventListener('pointerdown',e=>{ativo=true;mov=false;x0=e.clientX;y0=e.clientY;dx=dy=0;el.setPointerCapture(e.pointerId);el.classList.add('arrasta')});
 el.addEventListener('pointermove',e=>{if(!ativo)return;dx=e.clientX-x0;dy=e.clientY-y0;if(Math.abs(dx)+Math.abs(dy)>6)mov=true;
  el.style.transform='translate('+dx+'px,'+dy*.4+'px) rotate('+dx/18+'deg)';sim.style.opacity=Math.max(0,Math.min(1,dx/90));nao.style.opacity=Math.max(0,Math.min(1,-dx/90))});
 const solta=e=>{if(!ativo)return;ativo=false;el.classList.remove('arrasta');
  if(Math.abs(dx)>110)return decidir(el.dataset.id,dx>0?'match':'nao',true);
  el.style.transform='';sim.style.opacity=nao.style.opacity=0;
  if(!mov){const r=el.getBoundingClientRect();const a=S.imoveis[el.dataset.id];const n=(a.fotos||[]).length;
   if(e.clientY-r.top>r.height*.62)return abrirDet(a.id);
   if(n>1){let i=+el.dataset.f+(e.clientX-r.left>r.width/2?1:-1);i=(i+n)%n;el.dataset.f=i;
    el.querySelector('.foto').firstElementChild.outerHTML=fotoHTML(a,i);el.querySelectorAll('.dots i').forEach((d,k)=>d.classList.toggle('on',k===i))}}};
 el.addEventListener('pointerup',solta);el.addEventListener('pointercancel',solta)}

/* ---- página inicial ---- */
function telaInicio(){const c=S.criterios,nm=matches().length,nf=fila().length;
 const prox=matches().filter(a=>a.visita&&new Date(a.visita)>=new Date()).sort((a,b)=>String(a.visita).localeCompare(String(b.visita)))[0];
 const ola=user&&apelido();
 return'<div class="ini">'+
 '<header class="ini-topo"><a class="marca" href="#inicio" aria-label="Deu Lar"><svg class="simb" aria-hidden="true"><use href="#logo-s"/></svg><span class="wm"><b>Deu Lar</b><small>aluguel</small></span></a>'+
  (contas==='off'?'':'<a class="btn min" href="#conta">'+(user?'<span class="av mini-av">'+esc((ola||user.email)[0].toUpperCase())+'</span>'+esc(ola||'Minha conta'):'Entrar')+'</a>')+'</header>'+
 '<section class="ini-hero"><svg class="ini-simb" viewBox="8 1 48 60" aria-hidden="true"><g fill="none" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"><path d="M14 38 L32 22 L50 38 M20 44 V56 H44 V44" stroke="currentColor"/><path class="tel" d="M14 22 L32 6 L50 22" stroke="#00B4D8"/></g></svg>'+
  '<h1>'+(ola?'Oi, '+esc(ola)+'.<br><span>Bora achar seu lar?</span>':'Seu próximo lar,<br><span>sem perder tempo.</span>')+'</h1>'+
  '<p>Os aluguéis do '+nomesFontes()+' num só lugar. Você desliza, marca os que gostou e organiza as visitas.</p>'+
  (c?'<div class="ini-busca"><div><small>Sua busca</small><b>'+esc(resumoCrit(c))+'</b>'+
    (nf||nm||prox?'<span>'+[nf?nf+' para ver':'',nm?nm+' interessado'+(nm>1?'s':''):'',prox?'visita '+esc(quando(prox.visita)):''].filter(Boolean).join(' · ')+'</span>':'')+'</div>'+
    '<div class="fila-btn"><a class="btn pri" href="#descobrir">Continuar</a><a class="btn" href="#criterios">Ajustar</a></div></div>'
   :'<div class="fila-btn ini-cta"><a class="btn pri" href="#criterios">Começar</a>'+(user||contas==='off'?'':'<a class="btn" href="#conta">Criar conta</a>')+'</div>')+
  '<ul class="ini-pontos"><li>Todo o Brasil</li><li>Preço real do mês</li><li>Sem anúncios repetidos</li></ul></section>'+
 '<section class="ini-como" aria-label="Como funciona"><div class="ini-tel" aria-hidden="true"><div class="tel-carta"><div class="tel-foto"><svg viewBox="0 0 200 130"><rect width="200" height="130" fill="#dff3f8"/><rect x="0" y="92" width="200" height="38" fill="#c9e9f1"/><rect x="118" y="22" width="56" height="50" rx="3" fill="#fff" stroke="#9fd6e4" stroke-width="3"/><path d="M146 22v50M118 47h56" stroke="#9fd6e4" stroke-width="3"/><rect x="22" y="66" width="70" height="30" rx="6" fill="#14306B" opacity=".85"/><rect x="28" y="56" width="22" height="14" rx="5" fill="#14306B" opacity=".6"/><circle cx="60" cy="34" r="10" fill="#00B4D8" opacity=".5"/></svg><span class="tel-portal">Anúncio do ZAP Imóveis · também no OLX</span></div>'+
  '<div class="tel-info"><b>R$ 2.980 <small>/mês</small></b><small>Aluguel R$ 2.300 · Cond. R$ 610 · IPTU R$ 70</small><span>Botafogo, Rio de Janeiro</span><i><em>52 m²</em><em>1 quarto</em><em>1 vaga</em></i></div></div>'+
  '<div class="tel-acoes"><span class="t-x">✕</span><span class="t-sim"><svg viewBox="8 1 48 60"><path d="M14 38 L32 22 L50 38 M20 44 V56 H44 V44" fill="none" stroke="#0b1d45" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/></svg></span></div></div>'+
  '<ol class="ini-passos"><li><b>1</b><div><strong>Diga onde e quanto</strong><span>Bairro, cidade ou região, e o valor que cabe no mês.</span></div></li><li><b>2</b><div><strong>Deslize: quero ou passo</strong><span>O preço já soma aluguel, condomínio e IPTU.</span></div></li><li><b>3</b><div><strong>Organize e feche no portal</strong><span>Marque visitas, dê notas e fale com o anunciante no anúncio original.</span></div></li></ol></section>'+
 '<footer class="ini-pe">O Deu Lar não é imobiliária nem cobra comissão: cada imóvel leva ao anúncio original no portal. <a href="#" id="ver-termos-ini">Termos e privacidade</a></footer></div>'}

/* ---- itens encontrados ---- */
let ordemI='preco';
function barraCrit(){return'<a class="btn min" href="#criterios"><svg class="i"><use href="#i-ajuste"/></svg>Ajustar critérios</a>'}
function telaItens(){if(!S.criterios){location.hash='#criterios';return''}
 const ord={preco:(a,b)=>(total(a)??9e9)-(total(b)??9e9),area:(a,b)=>(b.area||0)-(a.area||0),m2:(a,b)=>(total(a)??9e9)/(a.area||1)-(total(b)??9e9)/(b.area||1)}[ordemI];
 const l=fila().sort(ord);const rodando=!!(job&&!job.fim&&job.status!=='erro');
 let h='<div class="cab"><div><h1>Lista de imóveis <span class="qtd">'+l.length+'</span></h1><p>'+esc(resumoCrit(S.criterios))+(rodando?' · <span class="busc">procurando mais…</span>':'')+'</p></div>'+
  '<div class="fila-btn">'+(l.length>1?'<div class="seg">'+[['preco','Menor preço'],['m2','R$/m²'],['area','Maior área']].map(([v,t])=>'<button data-ordi="'+v+'" class="'+(ordemI===v?'on':'')+'">'+t+'</button>').join('')+'</div>':'')+barraCrit()+'</div></div>';
 if(!l.length)return h+'<div class="vazio">'+(rodando||(!job&&online==null)?'<div class="luz"><svg class="i"><use href="#i-casa"/></svg></div><div>Procurando nos portais…</div>':job&&job.fim&&!job.n?'<div>Nenhum imóvel com esses critérios.</div><a class="btn sol" href="#descobrir">Ver o que dá para ajustar</a>':'<div>Nenhum imóvel para avaliar agora.</div><button class="btn sol" id="de-novo">Buscar de novo</button>')+'</div>';
 return h+'<div class="lista">'+l.slice(0,400).map(a=>'<div class="item" data-det="'+esc(a.id)+'"><div class="th">'+fotoHTML(a)+'</div><div><b>'+brl(total(a))+(semCond(a)?'<small class="mais-c"> + cond.</small>':'')+'<span class="bai"><i> · </i>'+esc(a.bairro)+'</span></b><small>'+[a.area?a.area+' m²':'',a.quartos!=null?a.quartos+' qto'+(a.quartos===1?'':'s'):'',esc(portal(a)[0])].filter(Boolean).join(' · ')+'</small></div>'+
  '<div class="fila-btn"><button class="btn min" data-passa="'+esc(a.id)+'" aria-label="Passar"><svg class="i" style="width:18px;height:18px"><use href="#i-x"/></svg></button><button class="btn min sol" data-quero="'+esc(a.id)+'" aria-label="Tenho interesse"><svg class="i" style="width:18px;height:18px"><use href="#i-cor"/></svg></button></div></div>').join('')+'</div>'}

/* ---- interessados (visitas) ---- */
function ordenarInt(l){const agoraMs=Date.now();const t=a=>{if(!a.visita)return Infinity;const v=new Date(a.visita).getTime();return v>=agoraMs-36e5*3?v:1e15+(agoraMs-v)};
 return l.map((a,i)=>[a,i]).sort(([a,i],[b,j])=>{const na=geral(a),nb=geral(b);
 if((na!=null)!==(nb!=null))return na!=null?-1:1;if(na!=null&&na!==nb)return nb-na;
 return(t(a)-t(b))||String(b.decidido).localeCompare(String(a.decidido))}).map(x=>x[0])}
const quando=v=>{if(!v)return'';const d=new Date(v);return d.toLocaleDateString('pt-BR',{weekday:'short',day:'2-digit',month:'short'})+' · '+d.toLocaleTimeString('pt-BR',{hour:'2-digit',minute:'2-digit'})};
function telaVisitas(){const l=ordenarInt(matches());
 let h='<div class="cab"><div><h1>Interessados</h1><p>Toque num imóvel para marcar a visita e dar nota.</p></div></div>';
 if(!l.length)return h+'<div class="vazio"><div class="luz"><svg class="i"><use href="#i-cor"/></svg></div><div>Nenhum interesse ainda.</div><a class="btn sol" href="#descobrir">Descobrir imóveis</a></div>';
 return h+'<div class="lista">'+l.map(a=>{const g=geral(a);const passou=a.visita&&new Date(a.visita).getTime()<Date.now();
  return'<div class="item int" data-det="'+esc(a.id)+'"><div class="th">'+fotoHTML(a)+'</div><div><b>'+brl(total(a))+'<span class="bai"><i> · </i>'+esc(a.bairro)+'</span></b><small>'+(a.rua?esc(a.rua)+' · ':'')+esc(portal(a)[0])+'</small></div>'+
  '<div class="meta"><span class="tagv'+(a.visita?'':' sem')+(passou?' passou':'')+'"><svg class="i"><use href="#i-cal"/></svg>'+(a.visita?esc(quando(a.visita)):'Marcar visita')+'</span>'+
  '<span class="nota-l'+(g==null?' sem':'')+'" style="'+(g!=null?'background:'+corNota(g):'')+'" title="Nota do apartamento">'+(g==null?'sem nota':g.toLocaleString('pt-BR',{minimumFractionDigits:1}))+'</span></div>'+
  '<button class="btn min tira" data-desmatch="'+esc(a.id)+'" aria-label="Tirar dos interessados" title="Tirar dos interessados"><svg class="i" style="width:18px;height:18px"><use href="#i-x"/></svg><span class="lg">Tirar</span></button></div>'}).join('')+'</div>'}
function corNota(v){const t=Math.max(0,Math.min(10,v))/10;const a=t<.5?[248,140,120]:[255,220,110],b=t<.5?[255,220,110]:[120,200,140],k=t<.5?t*2:(t-.5)*2;
 return'rgb('+a.map((x,i)=>Math.round(x+(b[i]-x)*k)).join(',')+')'}
function telaRecuperar(){const l=Object.values(S.imoveis).filter(a=>a.status==='nao').sort((a,b)=>String(b.decidido).localeCompare(String(a.decidido)));
 let h='<div class="cab"><div><h1>Recuperar</h1><p>Passou um imóvel sem querer? Traga de volta.</p></div></div>';
 if(!l.length)return h+'<div class="vazio"><div>Nada por aqui.</div></div>';
 return h+'<div class="lista">'+l.slice(0,200).map(a=>'<div class="item" style="cursor:default"><div class="th">'+fotoHTML(a)+'</div><div><b>'+brl(total(a))+'<span class="bai"><i> · </i>'+esc(a.bairro)+'</span></b><small>'+(a.area?a.area+' m² · ':'')+esc(portal(a)[0])+'</small></div>'+
  '<div class="fila-btn"><button class="btn min" data-rec="'+esc(a.id)+'">Recuperar</button><button class="btn min sol" data-quero="'+esc(a.id)+'" aria-label="Tenho interesse"><svg class="i" style="width:18px;height:18px"><use href="#i-cor"/></svg></button></div></div>').join('')+'</div>'}

/* ---- detalhe ---- */
function abrirDet(id){const a=S.imoveis[id];if(!a)return;const[pn,pc]=portal(a);const d=$('#d-det');
 const fotos=(a.fotos||[]).length?a.fotos.map((_,i)=>'<div>'+fotoHTML(a,i,'',true)+'</div>').join(''):'<div>'+fotoHTML(a,0,'',true)+'</div>';
 const nf=(a.fotos||[]).length;
 const acoes=a.status==='match'?(okLink(a.link)?aPortal(a.link,a.fonte,'btn sol','Ver anúncio no '+esc(pn)+' <svg class="i"><use href="#i-ext"/></svg>'):'')+'<button class="btn" data-mover="fila">Tirar dos interessados</button>'
  :'<button class="btn sol" data-mover="match"><svg class="i"><use href="#i-cor"/></svg>Tenho interesse</button>'+(a.status==='nao'?'<button class="btn" data-mover="fila">Voltar para a fila</button>':'<button class="btn" data-mover="nao">Passar</button>');
 d.innerHTML='<button class="fechar" data-fecha aria-label="Fechar"><svg class="i"><use href="#i-x"/></svg></button><div style="position:relative"><div class="fotos">'+fotos+'</div><span class="portal"><i style="background:'+pc+'"></i>Anúncio do '+esc(pn)+'</span>'+(nf>1?'<span class="n-fotos">'+nf+' fotos · deslize</span>':'')+'</div>'+
 '<div class="corpo"><div><div class="preco">'+brl(total(a))+sufixo(a)+'</div><div class="onde" style="white-space:normal"><b>'+esc(a.bairro)+'</b>'+(a.municipio?', '+esc(a.municipio):'')+(a.rua?' · '+esc(a.rua):'')+'</div><div class="specs">'+specs(a)+'</div></div>'+
 '<div class="tab-precos"><div><small>Aluguel</small><b>'+brl(a.aluguel)+'</b></div><div><small>'+(a.fonte==='quintoandar'?'Cond. + IPTU':'Condomínio')+'</small><b>'+(a.condominio==null?'não informado':brl(a.condominio))+'</b></div><div><small>IPTU/mês</small><b>'+(a.fonte==='quintoandar'?'incluso':a.iptu==null?'não informado':brl(a.iptu))+'</b></div></div>'+
 (semCond(a)?'<p class="sub">O anúncio não informa o condomínio. Pergunte ao anunciante antes de visitar.</p>':'')+
 (a.titulo?'<div style="color:var(--mut)">'+esc(a.titulo)+'</div>':'')+
 (a.status!=='match'&&okLink(a.link)?aPortal(a.link,a.fonte,'btn','Ver anúncio no '+esc(pn)+' <svg class="i"><use href="#i-ext"/></svg>'):'')+
 (outros(a).length?'<div class="fila-btn">'+outros(a).map(x=>aPortal(x.link,x.fonte,'btn min','Também no '+esc(x.portal))).join('')+'</div>':'')+
 (a.status==='match'?'<label class="campo">Visita<input type="datetime-local" data-campo="visita" value="'+esc(a.visita||'')+'"></label>'+
  '<div class="notas"><div class="rot" style="font-size:15px">Suas notas <b id="g-nota" style="font-size:20px">'+(geral(a)??'–')+'</b></div>'+NOTAS.map(n=>{const v=(a.notas||{})[n];return'<label>'+n+'<input type="range" min="0" max="10" step="1" data-nota="'+n+'" value="'+(v??5)+'"><output>'+(v??'–')+'</output></label>'}).join('')+'</div>'+
  '<label class="campo">Observação<input type="text" data-campo="obs" value="'+esc(a.obs||'')+'" placeholder="Ex.: aceita pet? sol da manhã?"></label>':'')+
 '</div><div class="acoes-det">'+acoes+'</div>';d.dataset.id=id;d.showModal();d.scrollTop=0;
 try{history.pushState({det:1},'',location.href)}catch(e){}}
let voltouDet=false;
window.addEventListener('popstate',()=>{const d=$('#d-det');if(d.open){voltouDet=true;d.close()}});
$('#d-det').addEventListener('input',e=>{const a=S.imoveis[$('#d-det').dataset.id];if(!a)return;const t=e.target;
 if(t.dataset.nota){a.notas=a.notas||{};a.notas[t.dataset.nota]=+t.value;t.nextElementSibling.textContent=t.value;$('#g-nota').textContent=geral(a);salvar()}
 if(t.dataset.campo){a[t.dataset.campo]=t.value;salvar()}
 if(aba()==='visitas'&&!t.matches('input[type=text]')){clearTimeout(tReord);tReord=setTimeout(()=>{const y=scrollY;$('#tela').innerHTML=telaVisitas();scrollTo(0,y)},250)}});
let tReord=0;
$('#d-det').addEventListener('click',e=>{const d=$('#d-det');if(e.target===d||e.target.closest('[data-fecha]'))return d.close();
 const m=e.target.closest('[data-mover]');if(m){const a=S.imoveis[d.dataset.id];a.status=m.dataset.mover;a.decidido=agora();if(a.status==='fila'){a.ord=0;delete a.velho}salvar();d.close();toast(a.status==='match'?'Salvo em Interessados':a.status==='nao'?'Movido para Recuperar':'De volta para Descobrir')}});
$('#d-det').addEventListener('close',()=>{if(!voltouDet&&history.state&&history.state.det){try{history.back()}catch(e){}}voltouDet=false;render()});
$('#d-termos').addEventListener('click',e=>{if(e.target.id==='d-termos'||e.target.closest('[data-fecha-d]'))$('#d-termos').close()});
$('#d-nova').addEventListener('cancel',e=>e.preventDefault());

/* ---- conta ---- */
const TERMOS_VERSAO='2026-12-11';
let modoConta='entrar',msgConta='';
const nomeU=()=>(user&&user.user_metadata)||{};
const apelido=()=>nomeU().apelido||(nomeU().nome||'').split(' ')[0]||'';
function telaConta(){
 if(!sb)return'<div class="cab"><div><h1>Minha conta</h1><p>'+(contas==='carregando'?'Carregando…':'As contas estão indisponíveis nesta rede. Seus dados continuam salvos neste navegador.')+'</p></div></div>';
 if(user){const m=nomeU();
  return'<div class="conta-tela"><div class="cab"><div><h1>Olá, '+esc(apelido()||'você')+'</h1><p>Seus critérios, interesses e visitas ficam salvos na sua conta.</p></div></div>'+
  '<form class="painel" id="f-perfil"><h2>Informações pessoais</h2>'+
  '<label class="campo">Nome completo<input name="nome" required value="'+esc(m.nome||'')+'" autocomplete="name"></label>'+
  '<label class="campo">Como prefere ser chamado<input name="apelido" required value="'+esc(m.apelido||'')+'" autocomplete="nickname"></label>'+
  '<label class="campo">E-mail<input value="'+esc(user.email)+'" disabled></label>'+
  '<div class="fila-btn"><button class="btn sol">Salvar alterações</button></div></form>'+
  '<div class="painel"><h2>Senha</h2><p class="sub">Por segurança, a troca é confirmada por e-mail: enviamos um link para '+esc(user.email)+' e, ao abrir, você escolhe a nova senha.</p>'+
  '<div class="fila-btn"><button class="btn" id="b-trocar-senha">Alterar senha</button></div></div>'+
  '<div class="painel"><h2>Sessão e dados</h2><div class="fila-btn"><button class="btn" id="b-sair"><svg class="i"><use href="#i-sair"/></svg>Sair da conta</button><button class="btn" id="b-apagar">Apagar meus dados</button></div>'+
  '<p class="sub">Apagar remove seus critérios, interesses, notas e visitas. Para excluir também o login, escreva para vinigaspar41@gmail.com.</p><p class="sub"><a href="#" id="ver-termos">Termos de Uso e Política de Privacidade</a></p></div>'+
  (S.cliques&&Object.keys(S.cliques).length?'<div class="painel"><h2>Anúncios que você abriu</h2><p class="sub">'+Object.entries(S.cliques).map(([k,v])=>esc((PORTAIS[k]||[k])[0])+': '+v).join(' · ')+'</p></div>':'')+
  '<div class="erro" id="c-msg" role="status">'+esc(msgConta)+'</div></div>'}
 const criar=modoConta==='criar';
 return'<div class="conta-tela"><div class="cab"><div><h1>'+(criar?'Criar conta':'Entrar')+'</h1><p>'+(criar?'Salve seus interesses e visitas em qualquer aparelho.':'Bem-vindo de volta.')+'</p></div></div>'+
 '<form class="painel" id="f-conta" novalidate>'+
 (criar?'<label class="campo">Nome completo<input name="nome" required autocomplete="name"></label><label class="campo">Como prefere ser chamado<input name="apelido" required autocomplete="nickname" placeholder="Ex.: Vini"></label>':'')+
 '<label class="campo">E-mail<input type="email" name="email" required autocomplete="email"></label>'+
 '<label class="campo">Senha<input type="password" name="senha" required minlength="6" autocomplete="'+(criar?'new-password':'current-password')+'"></label>'+
 (criar?'<label class="campo">Confirme a senha<input type="password" name="senha2" required minlength="6" autocomplete="new-password"></label>'+
  '<label class="aceite"><input type="checkbox" name="termos"> <span>Li e aceito os <a href="#" id="ver-termos">Termos de Uso e a Política de Privacidade</a>.</span></label>':'')+
 '<div class="erro" id="c-msg" role="status">'+esc(msgConta)+'</div>'+
 '<button class="btn pri" id="c-ok"'+(criar?' disabled':'')+'>'+(criar?'Criar conta':'Entrar')+'</button>'+
 (criar?'':'<button type="button" class="btn min" id="b-esqueci" style="border:0">Esqueci minha senha</button>')+
 '<button type="button" class="btn" id="c-troca">'+(criar?'Já tenho conta':'Criar conta')+'</button></form></div>'}
function validaCriar(){const f=$('#f-conta');if(!f||modoConta!=='criar')return;const msg=[];
 if(f.senha2.value&&f.senha.value!==f.senha2.value)msg.push('As senhas não são iguais.');
 else if(f.senha.value&&f.senha.value.length<6)msg.push('A senha precisa ter pelo menos 6 caracteres.');
 $('#c-msg').textContent=msg.join(' ');
 $('#c-ok').disabled=!(f.nome.value.trim()&&f.apelido.value.trim()&&/\S+@\S+\.\S+/.test(f.email.value)&&f.senha.value.length>=6&&f.senha.value===f.senha2.value&&f.termos.checked)}
const urlSite=()=>location.origin+location.pathname;
async function enviarConta(f){const criar=modoConta==='criar';const ok=$('#c-ok');ok.disabled=true;msgConta='';$('#c-msg').textContent='';
 try{let r;
  if(criar){if(f.senha.value!==f.senha2.value)throw new Error('As senhas não são iguais.');if(!f.termos.checked)throw new Error('Aceite os termos para criar a conta.');
   r=await sb.auth.signUp({email:f.email.value.trim(),password:f.senha.value,options:{emailRedirectTo:urlSite(),data:{nome:f.nome.value.trim(),apelido:f.apelido.value.trim(),termos_versao:TERMOS_VERSAO,termos_aceitos_em:agora()}}})}
  else r=await sb.auth.signInWithPassword({email:f.email.value.trim(),password:f.senha.value});
  if(r.error)throw r.error;
  if(!r.data.session){msgConta='Enviamos um e-mail de confirmação. Abra o link e depois entre.';render();return}
  await aoEntrar(r.data.session.user);location.hash='#'+(prevAba||'descobrir');toast(criar?'Conta criada! Bem-vindo, '+apelido()+'.':'Olá de novo, '+apelido()+'!')}
 catch(err){const m=String(err.message||err);$('#c-msg').textContent=/invalid login|invalid credentials/i.test(m)?'E-mail ou senha incorretos.':/registered|already/i.test(m)?'Esse e-mail já tem conta. Entre.':/rate|seconds/i.test(m)?'Muitas tentativas. Espere um pouco e tente de novo.':m;ok.disabled=false}}
async function aoEntrar(u){
 // dados deste navegador que são de outra conta não se misturam com os seus
 if(S.dono&&S.dono!==u.id){S=novo();histDec=[]}
 user=u;S.dono=u.id;marcaConta();
 try{const{data}=await sb.from('perfis').select('estado').eq('user_id',u.id).maybeSingle();const r=data&&data.estado;
  if(r){for(const[k,v]of Object.entries(r.imoveis||{})){const l=S.imoveis[k];if(!l||l.status==='fila'||String(v.decidido)>String(l.decidido))S.imoveis[k]=v}
   if(r.criterios&&!S.criterios)S.criterios=migrarCrit(r.criterios);S.historico=[...(S.historico||[]),...(r.historico||[])].slice(0,8);
   if(r.cliques){S.cliques=S.cliques||{};for(const[k,v]of Object.entries(r.cliques))S.cliques[k]=Math.max(S.cliques[k]||0,v)}}
  salvar();await sincronizar();render()}catch(e){}}
function marcaConta(){const ap=apelido();$('#av').textContent=user?(ap||user.email)[0].toUpperCase():'?';
 $('#perfil-nome').textContent=user?(ap||user.email):'Entrar';$('#perfil-sub').textContent=user?'Minha conta':'Crie sua conta'}
document.addEventListener('submit',async e=>{const f=e.target;
 if(f.id==='f-conta'){e.preventDefault();return enviarConta(f)}
 if(f.id==='f-perfil'){e.preventDefault();const r=await sb.auth.updateUser({data:{nome:f.nome.value.trim(),apelido:f.apelido.value.trim()}});
  if(r.error){$('#c-msg').textContent=r.error.message;return}user=r.data.user;marcaConta();render();toast('Dados atualizados')}
 if(f.id==='f-nova'){e.preventDefault();const m=$('#n-msg');if(f.s1.value.length<6)return m.textContent='A senha precisa ter pelo menos 6 caracteres.';if(f.s1.value!==f.s2.value)return m.textContent='As senhas não são iguais.';
  const r=await sb.auth.updateUser({password:f.s1.value});if(r.error)return m.textContent=r.error.message;$('#d-nova').close();toast('Senha alterada com sucesso')}});
document.addEventListener('input',e=>{if(e.target.closest('#f-conta'))validaCriar()});
document.addEventListener('change',e=>{if(e.target.closest('#f-conta'))validaCriar()});
async function cliqueConta(t){
 if(t.id==='c-troca'){modoConta=modoConta==='criar'?'entrar':'criar';msgConta='';render();return true}
 if(t.id==='ver-termos'){$('#d-termos').showModal();return true}
 if(t.id==='b-sair'){clearTimeout(tSync);await sincronizar();await sb.auth.signOut();user=null;S=novo();histDec=[];job=null;gravar();marcaConta();msgConta='';location.hash='#inicio';render();toast('Você saiu da conta. Os dados dela não ficam neste aparelho.');return true}
 if(t.id==='b-esqueci'){const em=$('#f-conta').email.value.trim();if(!/\S+@\S+\.\S+/.test(em)){$('#c-msg').textContent='Digite seu e-mail acima e toque de novo.';return true}
  const r=await sb.auth.resetPasswordForEmail(em,{redirectTo:urlSite()});$('#c-msg').textContent=r.error?(/rate|seconds/i.test(r.error.message)?'Muitos pedidos. Espere um pouco e tente de novo.':r.error.message):'Se o e-mail tiver conta, enviamos um link para criar uma nova senha.';return true}
 if(t.id==='b-trocar-senha'){t.disabled=true;const r=await sb.auth.resetPasswordForEmail(user.email,{redirectTo:urlSite()});
  $('#c-msg').textContent=r.error?(/rate|seconds/i.test(r.error.message)?'Muitos pedidos. Espere alguns minutos e tente de novo.':r.error.message):'Pronto! Abra o link que enviamos para '+user.email+' para escolher a nova senha.';t.disabled=false;return true}
 if(t.id==='b-apagar'){if(t.dataset.ok!=='1'){t.dataset.ok='1';t.textContent='Toque de novo para confirmar';return true}
  t.disabled=true;clearTimeout(tSync);
  try{const r=await sb.from('perfis').delete().eq('user_id',user.id);if(r.error)throw r.error;
   const v=await sb.from('perfis').select('user_id').eq('user_id',user.id).maybeSingle();if(v.data)throw new Error('o banco recusou a exclusão')}
  catch(e){t.disabled=false;t.dataset.ok='';t.textContent='Apagar meus dados';$('#c-msg').textContent='Não consegui apagar agora ('+(e.message||e)+'). Tente de novo ou escreva para vinigaspar41@gmail.com.';return true}
  S=novo();gravar();await sb.auth.signOut();user=null;marcaConta();location.hash='#inicio';toast('Seus dados foram apagados');return true}
 return false}

/* ================= render e eventos ================= */
function render(suave){contadores();const a=aba();const y=suave?scrollY:0;
 if(suave&&a==='descobrir'&&document.querySelector('.carta.topo.arrasta'))return;
 if(suave&&(a==='criterios'||a==='conta'))return;   // não apaga o que a pessoa está digitando
 if(a!=='criterios')rascunho=null;
 $('#app').classList.toggle('pagina-ini',a==='inicio');
 $('#tela').innerHTML={inicio:telaInicio,itens:telaItens,descobrir:telaDescobrir,visitas:telaVisitas,recuperar:telaRecuperar,criterios:telaCriterios,conta:telaConta}[a]();
 if(a==='descobrir')ligarGestos();if(suave&&y)scrollTo(0,y)}
let prevAba='descobrir';
window.addEventListener('hashchange',()=>{if(/access_token|type=recovery|error_description/.test(location.hash))return;if(aba()!=='conta'&&aba()!=='criterios')prevAba=aba();$('#app').classList.remove('aberto');render();window.scrollTo(0,0)});
/* menu lateral */
try{if(localStorage.getItem('aa-menu')==='mini')$('#app').classList.add('recolhido')}catch(e){}
$('#b-recolhe').onclick=()=>{if(matchMedia('(max-width:820px)').matches)return $('#app').classList.remove('aberto');
 const m=$('#app').classList.toggle('recolhido');try{localStorage.setItem('aa-menu',m?'mini':'')}catch(e){}};
$('#b-menu').onclick=()=>$('#app').classList.add('aberto');
$('#veu').onclick=()=>$('#app').classList.remove('aberto');

let tToast=0;
function toast(t,des){$('#toast-t').textContent=t;const b=$('#toast-b');b.hidden=!des;b.onclick=()=>{des();$('#toast').classList.remove('on')};
 $('#toast').classList.add('on');clearTimeout(tToast);tToast=setTimeout(()=>$('#toast').classList.remove('on'),3500)}

document.addEventListener('click',async e=>{const t=e.target.closest('button,a[id],[data-det]');if(!t||t.closest('dialog'))return;
 if(t.id==='ver-termos'||t.id==='ver-termos-ini'){e.preventDefault();if(t.id==='ver-termos-ini')return $('#d-termos').showModal()}
 if(aba()==='conta'&&await cliqueConta(t))return;
 if(t.dataset.desmatch){e.stopPropagation();const a=S.imoveis[t.dataset.desmatch];const antes=a.status;a.status='fila';a.ord=0;delete a.velho;salvar();render();return toast('Saiu dos interessados: voltou para Descobrir',()=>{a.status=antes;salvar();render()})}
 if(t.dataset.passa){const a=S.imoveis[t.dataset.passa];a.status='nao';a.decidido=agora();salvar();render();return toast('Movido para Recuperar',()=>{a.status='fila';salvar();render()})}
 if(t.dataset.ordi){ordemI=t.dataset.ordi;return render()}
 if(t.id==='b-sim'||t.id==='b-nao'){const top=fila()[0];if(top)decidir(top.id,t.id==='b-sim'?'match':'nao',true);return}
 if(t.id==='b-volta')return desfazer();
 if(t.id==='de-novo')return buscar();
 if(t.dataset.atalho&&S.criterios){const c=S.criterios;if(t.dataset.atalho==='preco')c.max_preco=Math.ceil(c.max_preco*1.2/100)*100;if(t.dataset.atalho==='area'){c.area_min=0;c.area_max=0}if(t.dataset.atalho==='quartos')c.quartos_min=0;salvar();return buscar()}
 if(t.dataset.rec){const a=S.imoveis[t.dataset.rec];a.status='fila';a.ord=0;delete a.velho;salvar();render();return toast('De volta para Descobrir')}
 if(t.dataset.quero){const a=S.imoveis[t.dataset.quero];a.status='match';a.decidido=agora();salvar();render();return toast('Salvo em Interessados')}
 if(t.dataset.det)return abrirDet(t.dataset.det);
 // critérios
 const c=rascunho;if(!c)return;
 if(t.dataset.tira){c.locais=c.locais.filter(l=>l.id!==t.dataset.tira);return render()}
 if(t.dataset.rel){const x=sugRel.find(y=>y.id===t.dataset.rel);if(x)adicionarLocal(x);return}
 if(t.dataset.qto!=null){c.quartos_min=+t.dataset.qto;return render()}
 if(t.dataset.hist!=null){rascunho=JSON.parse(JSON.stringify(S.historico[+t.dataset.hist].c));return render()}
 if(t.dataset.sug!=null){const x=sugBusca[+t.dataset.sug];if(x)adicionarLocal(x,true);return}
 if(t.id==='ir'){if(!c.locais.length){toast('Escolha pelo menos um lugar');return}
  if(c.max_preco&&c.min_preco&&c.min_preco>c.max_preco){toast('O valor mínimo está maior que o máximo');return}
  if(c.area_max&&c.area_min&&c.area_min>c.area_max){toast('O tamanho mínimo está maior que o máximo');return}
  if(!c.max_preco)c.max_preco=50000;
  const mudou=JSON.stringify(c)!==JSON.stringify(S.criterios);S.criterios=c;rascunho=null;salvar();location.hash='#descobrir';if(mudou||!fila().length)buscar();else render()}});
document.addEventListener('input',e=>{const c=rascunho,t=e.target;if(!c)return;
 if(['n-pmin','n-pmax','n-amin','n-amax'].includes(t.id)){const v=lerN(t.value);
  if(t.id==='n-pmin'||t.id==='n-pmax'){const pos=t.value.length-t.selectionStart;t.value=v?fmtN(v):'';try{t.setSelectionRange(t.value.length-pos,t.value.length-pos)}catch(e){}}
  ({'n-pmin':()=>c.min_preco=v,'n-pmax':()=>c.max_preco=v,'n-amin':()=>c.area_min=v,'n-amax':()=>c.area_max=v})[t.id]()}
 if(t.id==='c-soma')c.so_aluguel=!t.checked;
 if(t.id==='q-local'){const q=t.value.trim(),box=$('#sug');clearTimeout(tAuto);qAuto=q;if(q.length<2){box.hidden=true;return}
  box.innerHTML='<div class="sug-info">Procurando…</div>';box.hidden=false;
  tAuto=setTimeout(()=>autocompletar(q),220)}});
/* locais de todo o Brasil: OpenStreetMap (Photon) + zonas das cidades que os portais dividem por zona */
const UF={'Acre':'AC','Alagoas':'AL','Amapá':'AP','Amazonas':'AM','Bahia':'BA','Ceará':'CE','Distrito Federal':'DF','Espírito Santo':'ES','Goiás':'GO','Maranhão':'MA','Mato Grosso':'MT','Mato Grosso do Sul':'MS','Minas Gerais':'MG','Pará':'PA','Paraíba':'PB','Paraná':'PR','Pernambuco':'PE','Piauí':'PI','Rio de Janeiro':'RJ','Rio Grande do Norte':'RN','Rio Grande do Sul':'RS','Rondônia':'RO','Roraima':'RR','Santa Catarina':'SC','São Paulo':'SP','Sergipe':'SE','Tocantins':'TO'};
const GRANDES=['são paulo|SP','rio de janeiro|RJ','brasília|DF','salvador|BA','fortaleza|CE','belo horizonte|MG','manaus|AM','curitiba|PR','recife|PE','goiânia|GO','porto alegre|RS','belém|PA','guarulhos|SP','campinas|SP','são luís|MA','maceió|AL','são gonçalo|RJ','duque de caxias|RJ','campo grande|MS','natal|RN','teresina|PI','são bernardo do campo|SP','nova iguaçu|RJ','joão pessoa|PB','santo andré|SP','osasco|SP','são josé dos campos|SP','ribeirão preto|SP','jaboatão dos guararapes|PE','uberlândia|MG','sorocaba|SP','contagem|MG','aracaju|SE','feira de santana|BA','cuiabá|MT','joinville|SC','juiz de fora|MG','londrina|PR','niterói|RJ','florianópolis|SC','vitória|ES','vila velha|ES','serra|ES','santos|SP','porto velho|RO','macapá|AP','boa vista|RR','rio branco|AC','palmas|TO','petrópolis|RJ'].map(k=>{const[c,u]=k.split('|');return norm(c)+'|'+u});
const ZONAS_CID=[{cidade:'São Paulo',uf:'SP',estado:'São Paulo',lat:-23.5505,lon:-46.6333,zonas:[['Zona Sul',-23.65,-46.70],['Zona Oeste',-23.565,-46.72],['Centro',-23.548,-46.636],['Zona Norte',-23.48,-46.62],['Zona Leste',-23.55,-46.48]]},
 {cidade:'Rio de Janeiro',uf:'RJ',estado:'Rio de Janeiro',lat:-22.9068,lon:-43.1729,zonas:[['Zona Sul',-22.965,-43.195],['Centro',-22.91,-43.19],['Zona Norte',-22.88,-43.28],['Zona Oeste',-22.96,-43.42]]}];
const ZONA_RJ=Object.fromEntries(Object.entries(BAIRROS).flatMap(([z,l])=>l.map(n=>[norm(n),ZONAS[z]])));
const idLocal=x=>[x.tipo,x.uf,slug(x.cidade),slug(x.zona||''),slug(x.bairro||'')].join(':');
function mkLocal(o){const x={zona:'',bairro:'',...o};x.id=idLocal(x);
 x.sub=x.tipo==='cidade'?'Cidade · '+(x.estado||x.uf):x.tipo==='zona'?'Região · '+x.cidade+', '+x.uf:(x.zona?x.zona+' · ':'')+x.cidade+', '+x.uf;return x}
const zonaItem=(c,z)=>mkLocal({tipo:'zona',nome:z[0],zona:z[0],cidade:c.cidade,uf:c.uf,estado:c.estado,lat:z[1],lon:z[2]});
const cidadeZonas=(cidade,uf)=>ZONAS_CID.find(c=>norm(c.cidade)===norm(cidade)&&c.uf===uf);
const PHOTON='https://photon.komoot.io';
const TAGS=['city','town','municipality','suburb','neighbourhood','quarter','borough'].map(t=>'&osm_tag=place:'+t).join('');
function deFeature(f){const p=f.properties||{};if(p.countrycode!=='BR'||!f.geometry)return null;const[lon,lat]=f.geometry.coordinates;const uf=UF[p.state];if(!uf)return null;
 if(['city','town','municipality'].includes(p.osm_value))return mkLocal({tipo:'cidade',nome:p.name,cidade:p.name,uf,estado:p.state,lat,lon});
 const cidade=p.city||p.county;if(!cidade||!p.name||norm(p.name)===norm(cidade))return null;
 const zona=norm(cidade)==='rio de janeiro'?(ZONA_RJ[norm(p.name)]||''):'';
 return mkLocal({tipo:'bairro',nome:p.name,bairro:p.name,cidade,uf,estado:p.state,zona,lat,lon})}
const chaveLocal=x=>norm(x.tipo+'|'+x.nome+'|'+(x.cidade||''));
function desenharSug(){const box=$('#sug');if(!box)return;
 box.innerHTML=sugBusca.length?sugBusca.map((x,i)=>'<button data-sug="'+i+'" class="'+(i?'':'ativo')+'"><span>'+esc(x.nome)+'</span><small>'+esc(x.sub)+'</small></button>').join(''):'<div class="sug-info">Não achamos esse lugar. Tente o nome da cidade ou do bairro.</div>';box.hidden=false}
async function autocompletar(q){if(!$('#sug'))return;
 try{const ult=(rascunho?.locais||[]).slice(-1)[0];
  const qp=q.replace(/\b(bairro|cidade|regi[aã]o|munic[ií]pio|perto|pr[oó]ximo|d[aoe]s?|em|n[ao]s?)\b/gi,' ').replace(/\s+/g,' ').trim()||q;
  const r=await fetch(PHOTON+'/api/?q='+encodeURIComponent(qp)+'&limit=15&bbox=-74,-34,-34.7,5.3'+TAGS+(ult?'&lat='+ult.lat+'&lon='+ult.lon:''));const d=await r.json();if(q!==qAuto)return;
  const nq=norm(qp),tok=nq.split(/\s+/).filter(Boolean);
  const zonas=/zona|centro/.test(nq)?ZONAS_CID.flatMap(c=>c.zonas.map(z=>zonaItem(c,z))).filter(z=>tok.every(t=>norm(z.nome+' '+z.cidade+' '+z.uf).includes(t))):[];
  const vistos=new Set((rascunho?.locais||[]).flatMap(l=>[l.id,chaveLocal(l)]));const lista=[];
  for(const x of[...zonas,...(d.features||[]).map(deFeature)])if(x&&!vistos.has(x.id)&&!vistos.has(chaveLocal(x))){vistos.add(x.id);vistos.add(chaveLocal(x));lista.push(x)}
  const ex=x=>norm(x.nome)===nq||norm(rotuloLocal(x))===nq?0:1;
  // cidades grandes primeiro: "Pinheiros" é o bairro de São Paulo antes da cidade de 25 mil habitantes no ES
  const peso=x=>{const k=norm(x.cidade||x.nome)+'|'+(x.uf||'');const g=GRANDES.indexOf(k);return g<0?99:g};
  const nivel=x=>x.tipo==='cidade'&&peso(x)===99?1:0;
  sugBusca=lista.map((x,i)=>[x,i]).sort(([a,i],[b,j])=>(ex(a)-ex(b))||(Math.min(peso(a),40)-Math.min(peso(b),40))||(ex(a)===0?nivel(a)-nivel(b):0)||i-j).map(x=>x[0]).slice(0,10);
  if(!sugBusca.length)sugBusca=reservaPara(qp);
  if($('#q-local')&&$('#q-local').value.trim()===q)desenharSug()}
 catch(e){if(q!==qAuto)return;sugBusca=reservaPara(q);if(sugBusca.length)return desenharSug();const box=$('#sug');if(box){box.innerHTML='<div class="sug-info">Não consegui buscar agora. Tente de novo.</div>';box.hidden=false}}}
// se o serviço de mapas cair, ainda dá para escolher capitais, cidades grandes e bairros principais do Rio e de São Paulo
const RESERVA=(()=>{const est=Object.fromEntries(Object.entries(UF).map(([e,u])=>[u,e]));const L=[];
 'Rio Branco|AC|-9.975|-67.81;Maceió|AL|-9.665|-35.735;Macapá|AP|0.035|-51.07;Manaus|AM|-3.119|-60.021;Salvador|BA|-12.971|-38.501;Fortaleza|CE|-3.717|-38.543;Brasília|DF|-15.794|-47.882;Vitória|ES|-20.315|-40.312;Goiânia|GO|-16.686|-49.264;São Luís|MA|-2.53|-44.302;Cuiabá|MT|-15.601|-56.097;Campo Grande|MS|-20.469|-54.62;Belo Horizonte|MG|-19.917|-43.934;Belém|PA|-1.456|-48.49;João Pessoa|PB|-7.115|-34.861;Curitiba|PR|-25.429|-49.271;Recife|PE|-8.054|-34.881;Teresina|PI|-5.089|-42.801;Rio de Janeiro|RJ|-22.907|-43.173;Natal|RN|-5.795|-35.209;Porto Alegre|RS|-30.035|-51.218;Porto Velho|RO|-8.761|-63.9;Boa Vista|RR|2.82|-60.672;Florianópolis|SC|-27.595|-48.548;São Paulo|SP|-23.55|-46.633;Aracaju|SE|-10.947|-37.073;Palmas|TO|-10.184|-48.333;Niterói|RJ|-22.883|-43.103;Campinas|SP|-22.906|-47.061;Santos|SP|-23.961|-46.333;Guarulhos|SP|-23.454|-46.534;Duque de Caxias|RJ|-22.785|-43.311;Nova Iguaçu|RJ|-22.759|-43.451;São Gonçalo|RJ|-22.827|-43.054;Juiz de Fora|MG|-21.764|-43.35;Ribeirão Preto|SP|-21.178|-47.81'
  .split(';').forEach(t=>{const[c,u,la,lo]=t.split('|');L.push(mkLocal({tipo:'cidade',nome:c,cidade:c,uf:u,estado:est[u],lat:+la,lon:+lo}))});
 'Pinheiros|-23.566|-46.692;Vila Mariana|-23.589|-46.634;Moema|-23.601|-46.664;Itaim Bibi|-23.585|-46.676;Jardim Paulista|-23.571|-46.661;Bela Vista|-23.561|-46.648;Consolação|-23.555|-46.66;Perdizes|-23.536|-46.677;Vila Madalena|-23.556|-46.691;Tatuapé|-23.54|-46.576;Santana|-23.502|-46.625;Brooklin|-23.616|-46.689;Liberdade|-23.558|-46.635;Mooca|-23.559|-46.599;Butantã|-23.571|-46.708;Lapa|-23.522|-46.704'
  .split(';').forEach(t=>{const[b,la,lo]=t.split('|');L.push(mkLocal({tipo:'bairro',nome:b,bairro:b,cidade:'São Paulo',uf:'SP',estado:'São Paulo',lat:+la,lon:+lo}))});
 for(const[z,l]of Object.entries(BAIRROS))for(const b of l)L.push(mkLocal({tipo:'bairro',nome:b,bairro:b,cidade:'Rio de Janeiro',uf:'RJ',estado:'Rio de Janeiro',zona:ZONAS[z]}));
 return L})();
function reservaPara(q){const tok=norm(q).split(/\s+/).filter(Boolean);const vistos=new Set((rascunho?.locais||[]).map(chaveLocal));
 return RESERVA.filter(x=>!vistos.has(chaveLocal(x))&&tok.every(t=>norm(x.nome+' '+x.cidade+' '+x.uf).includes(t))).slice(0,10)}
async function relacionadosDe(x){const out=[];const cz=cidadeZonas(x.cidade,x.uf);
 if(x.tipo!=='zona'&&isFinite(x.lat)&&isFinite(x.lon)){try{const r=await fetch(PHOTON+'/reverse?lat='+x.lat+'&lon='+x.lon+'&limit=12&radius='+(x.tipo==='cidade'?6:4)+'&osm_tag=place:suburb&osm_tag=place:quarter');const d=await r.json();
  for(const v of(d.features||[]).map(deFeature))if(v&&v.tipo==='bairro'&&norm(v.cidade)===norm(x.cidade)&&v.id!==x.id)out.push(v)}catch(e){}}
 const viz=out.slice(0,5);
 if(cz){if(x.tipo==='bairro'&&x.zona){const z=cz.zonas.find(z=>z[0]===x.zona);if(z)viz.push(zonaItem(cz,z))}
  else if(x.tipo!=='bairro')cz.zonas.filter(z=>z[0]!==x.zona).forEach(z=>viz.push(zonaItem(cz,z)))}
 if(x.tipo!=='cidade')viz.push(mkLocal({tipo:'cidade',nome:x.cidade,cidade:x.cidade,uf:x.uf,estado:x.estado||'',lat:cz?cz.lat:x.lat,lon:cz?cz.lon:x.lon}));
 return viz}
async function adicionarLocal(x,foco){const c=rascunho;if(!c||c.locais.some(l=>l.id===x.id||chaveLocal(l)===chaveLocal(x)))return;
 c.locais.push(x);qAuto='';sugBusca=[];sugRel=sugRel.filter(y=>y.id!==x.id);render();if(foco){const q=$('#q-local');if(q)q.focus()}
 const novos=(await relacionadosDe(x)).filter(y=>!c.locais.some(l=>l.id===y.id||chaveLocal(l)===chaveLocal(y)));
 sugRel=[...novos,...sugRel.filter(y=>!novos.some(n=>n.id===y.id))].slice(0,10);
 if(aba()==='criterios'&&rascunho===c){const q=$('#q-local');const v=q&&q.value,f=document.activeElement===q;render();const q2=$('#q-local');
  if(q2&&v){q2.value=v;if(v.trim()===qAuto&&sugBusca.length)desenharSug()}if(f&&q2)q2.focus()}}
document.addEventListener('pointerdown',e=>{const box=$('#sug');if(box&&!box.hidden&&!e.target.closest('.busca-local'))box.hidden=true});
document.addEventListener('keydown',e=>{
 if(e.target.id==='q-local'&&e.key==='Escape'){const box=$('#sug');if(box)box.hidden=true;return}
 if(e.target.id==='q-local'&&e.key==='Enter'){e.preventDefault();const b=$('#sug button');if(b)b.click();return}
 if(aba()!=='descobrir'||e.target.closest('input,dialog'))return;const top=fila()[0];if(!top)return;
 if(e.repeat)return;if(e.key==='ArrowRight')decidir(top.id,'match',true);if(e.key==='ArrowLeft')decidir(top.id,'nao',true);
 if(e.key==='Backspace')desfazer()});

document.addEventListener('click',e=>{const a=e.target.closest('a[data-portal]');if(!a)return;S.cliques=S.cliques||{};const k=a.dataset.portal;S.cliques[k]=(S.cliques[k]||0)+1;salvar()},true);
/* ================= início ================= */
const voltaEmail=/access_token|type=recovery|error_description/.test(location.hash);
let contas=CFG.SUPABASE_URL&&CFG.SUPABASE_ANON_KEY?'carregando':'off';
function iniciarContas(){if(!window.supabase){contas='off';return}
 try{sb=window.supabase.createClient(CFG.SUPABASE_URL,CFG.SUPABASE_ANON_KEY);contas='ok';
 sb.auth.onAuthStateChange((ev,ses)=>{if(ev==='PASSWORD_RECOVERY'){user=ses&&ses.user;marcaConta();$('#d-nova').showModal()}
  if(voltaEmail&&/access_token|type=recovery/.test(location.hash))history.replaceState(null,'',location.pathname+(ev==='PASSWORD_RECOVERY'?'#conta':'#descobrir'));});
 sb.auth.getSession().then(async({data})=>{if(!data||!data.session)return;
  const r=await sb.auth.getUser();if(r.data&&r.data.user)aoEntrar(r.data.user);else{await sb.auth.signOut();user=null;marcaConta()}})}catch(e){sb=null;contas='off'}
 marcaContas()}
// sem contas (rede bloqueada), some o "Entrar" para não levar a um beco sem saída
function marcaContas(){$('#app').classList.toggle('sem-contas',contas==='off');if(['conta','inicio'].includes(aba()))render(true)}
// 1º a cópia servida pelo próprio site (docs/vendor, baixada e conferida pelo workflow vendorizar-supabase); CDNs como reserva
if(contas==='carregando'){const fontes=['vendor/supabase.min.js','https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/dist/umd/supabase.min.js','https://unpkg.com/@supabase/supabase-js@2.45.4/dist/umd/supabase.min.js'];
 const tenta=i=>{if(i>=fontes.length){contas='off';marcaContas();return}const sc=document.createElement('script');sc.src=fontes[i];sc.async=true;sc.onload=iniciarContas;sc.onerror=()=>{sc.remove();tenta(i+1)};document.head.appendChild(sc)};
 tenta(0)}
if(voltaEmail&&/error_description/.test(location.hash)){history.replaceState(null,'',location.pathname+'#conta');setTimeout(()=>toast('O link expirou ou já foi usado. Peça um novo.'),300)}
migrarCrit(S.criterios);(S.historico||[]).forEach(h=>migrarCrit(h.c));
if(!S.criterios&&!location.hash)location.hash='#inicio';
render();marcaEstado();
acordar().then(ok=>{if(ok&&S.criterios&&(!fila().length||Date.now()-S.ultimaBusca>3*3600e3))buscar()});
}
