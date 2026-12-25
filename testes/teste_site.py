"""Testes do site (docs/) num navegador de verdade (Playwright + Chromium), sem internet.

O servidor real (app.py) roda numa porta livre com os portais trocados por fontes falsas; tudo que não for
do próprio servidor é bloqueado (CDNs, fontes do Google, Photon, Supabase), então o resultado é o mesmo
no computador e no GitHub Actions. A extensão do OLX é testada com o content.js e o background.js reais,
ligados por um chrome.runtime falso e um OLX falso.

    python testes/teste_site.py      # sai com código 1 se algum check falhar

Capturas de tela ficam em <pasta temporária>/deular-testes/.
"""
import hashlib, json, re, socket, sys, tempfile, threading, time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
import portais as P, app
from playwright.sync_api import sync_playwright

TELAS = Path(tempfile.gettempdir()) / 'deular-testes'
TELAS.mkdir(exist_ok=True)
VENDOR = RAIZ / 'docs' / 'vendor' / 'supabase.min.js'
SHA_VENDOR = '96277ec00e19df476d7396a8a2586b41ed1033dcf680f5aa79b0c556059792b8'
RESIZER = 'https://resizedimgs.zapimoveis.com.br/crop/800x600/named.images.sp/teste/'

# ---------------------------------------------------------------- portais falsos
MODO = {'vazio': False, 'espera': 0.6, 'atraso_vr': 0}
cores = ['#e8c07a', '#9fb8a8', '#c9a7a0', '#a9b7d6', '#d8b48c']
def svg(i):
    c = cores[i % len(cores)]
    return "data:image/svg+xml;utf8," + ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 300'><rect width='400' height='300' fill='%s'/><text x='20' y='40' font-size='28'>foto %d</text></svg>" % (c, i)).replace('#', '%23')

def fotos_de(fonte, k):
    if k == 1:
        return []
    if k == 0:  # fotos do redimensionador do ZAP/VR: a do Viva Real falha no tamanho menor (testa a reserva)
        nome = 'falha' if fonte == 'vivareal' else 'ok'
        return [RESIZER + f'{nome}/foto{j}.jpg' for j in range(3)]
    return [svg(k + j) for j in range(3)]

def fake(fonte):
    def f(h, loc, filtros, mp, pa):
        time.sleep(MODO['espera'] + (MODO['atraso_vr'] if fonte == 'vivareal' else 0))
        if MODO['vazio']:
            return []
        return [P.Anuncio(fonte=fonte, id=f'{fonte}{loc.id}{k}', bairro=loc.nome if loc.tipo == 'bairro' else 'Botafogo',
                          endereco=f'Rua Exemplo {k}', area=[40, 48, 60, 72, 55][k], aluguel=[2200, 2600, 2900, 3100, 2400][k] + (7 if fonte == 'zap' else 0),
                          condominio=[500, None, 600, 700, 450][k], iptu=90, quartos=2, banheiros=1, vagas=1, titulo='Apartamento claro',
                          link=f'https://www.exemplo.com/{fonte}/{k}?x=1', municipio='Rio de Janeiro', fotos=fotos_de(fonte, k), local_id=loc.id)
                for k in range(5)]
    return f
P.FONTES = {k: fake(k) for k in P.FONTES}
# o teste abre o site dezenas de vezes do mesmo IP: o limite por IP é testado em teste_servidor.py
app.LIMITE_GETS = (100000, 60); app.LIMITE_BUSCAS = (100000, 600)

s = socket.socket(); s.bind(('127.0.0.1', 0)); PORTA = s.getsockname()[1]; s.close()
srv = app.ThreadingHTTPServer(('127.0.0.1', PORTA), app.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
U = f'http://127.0.0.1:{PORTA}/'
COPA = {'tipo': 'bairro', 'cidade': 'Rio de Janeiro', 'uf': 'RJ', 'estado': 'Rio de Janeiro', 'zona': 'Zona Sul', 'bairro': 'Copacabana',
        'nome': 'Copacabana', 'sub': 'Zona Sul · Rio de Janeiro, RJ', 'id': 'bairro:RJ:rio-de-janeiro:zona-sul:copacabana', 'lat': -22.97, 'lon': -43.18}

ok, falha = [], []
def check(nome, cond, extra=''):
    (ok if cond else falha).append(nome + (' ' + str(extra)[:160] if extra and not cond else ''))

SVG_FOTO = "<svg xmlns='http://www.w3.org/2000/svg' width='400' height='300'><rect width='400' height='300' fill='#a9b7d6'/></svg>"
pedidos = []  # (url) de tudo que o site pediu

def rotear(bloquear_vendor):
    def h(route):
        url = route.request.url
        if url.startswith(U):
            if bloquear_vendor and '/vendor/supabase.min.js' in url:
                return route.abort()
            return route.continue_()
        if url.startswith('https://resizedimgs.zapimoveis.com.br/'):
            if '/falha/' in url and '/crop/600x450/' in url:
                return route.fulfill(status=404, body='')
            return route.fulfill(status=200, content_type='image/svg+xml', body=SVG_FOTO)
        return route.abort()  # sem internet: CDNs, fontes, Photon, Supabase
    return h

def estado(pg): return pg.evaluate("JSON.parse(localStorage.getItem('aluguel-agil-v1')||'{}')")
def prepara(pg, crit):
    # grava o estado numa página do mesmo endereço que não roda o site (senão o site, ao sair, regrava o estado antigo)
    pg.goto(U + 'config.js')
    pg.evaluate("c=>{localStorage.clear();localStorage.setItem('aluguel-agil-v1',JSON.stringify({v:1,criterios:c,imoveis:{},vistos:{},historico:[],ultimaBusca:0,ord:0}))}", crit)

# ---------------------------------------------------------------- extensão OLX (arquivos reais)
EXT_DIR = RAIZ / 'extensao-olx'
OLX_FALSO = r"""
window.__olxUrls = [];
function adOlx(id,bairro,area,preco,tipo,cond){return {subject:'Apartamento OLX '+id,priceValue:'R$ '+preco.toLocaleString('pt-BR'),listId:id,
 images:[{original:'data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 width=%22400%22 height=%22300%22%3E%3Crect width=%22400%22 height=%22300%22 fill=%22%237b2ff7%22/%3E%3C/svg%3E'}],
 properties:[{name:'real_estate_type',value:tipo},{name:'size',value:area+'m²'},{name:'rooms',value:'2'},{name:'bathrooms',value:'1'},{name:'garage_spaces',value:'1'},{name:'condominio',value:'R$ '+cond},{name:'iptu',value:'R$ 90'}],
 locationDetails:{municipality:'Rio de Janeiro',neighbourhood:bairro,uf:'RJ'},url:'https://rj.olx.com.br/x/'+id}}
async function fetchOlxFalso(url){window.__olxUrls.push(url);
 const SS=JSON.parse(localStorage.getItem('aluguel-agil-v1')||'{}');const z=Object.values(SS.imoveis||{}).find(a=>a.fonte==='zap'&&a.area);
 const ads=[adOlx(111,'Copacabana',70,3000,'Aluguel - apartamento padrão',600),adOlx(222,'Copacabana',40,2000,'Aluguel - apartamento kitchenette',300),adOlx(333,'Ipanema',70,3000,'Aluguel - apartamento padrão',600)];
 if(z)ads.push(adOlx(444,z.bairro,z.area,z.aluguel,'Aluguel - apartamento padrão',z.condominio||0));
 const html='<html><script>self.__next_f.push([1,'+JSON.stringify('9:'+JSON.stringify({ads}))+'])</'+'script></html>';
 await new Promise(r=>setTimeout(r,200));return {ok:true,status:200,url,text:async()=>html}}
"""
def init_extensao():
    manifesto = json.loads((EXT_DIR / 'manifest.json').read_text(encoding='utf-8'))
    return (OLX_FALSO + """
(()=>{const ouvintes=[];const MANIFESTO=%s;
 const runtime={id:'deular-teste',lastError:null,getManifest:()=>MANIFESTO,onMessage:{addListener:f=>ouvintes.push(f)},
  sendMessage:(msg,cb)=>{const sender={id:'deular-teste',origin:location.origin,url:location.href};let feito=false;
   for(const f of ouvintes)f(JSON.parse(JSON.stringify(msg)),sender,r=>{if(!feito){feito=true;setTimeout(()=>cb(JSON.parse(JSON.stringify(r))),0)}})}};
 window.chrome=window.chrome||{};Object.defineProperty(window.chrome,'runtime',{value:runtime,configurable:true});
 (function(fetch){%s
 })(fetchOlxFalso);
 (function(){%s
 })();
})();
""" % (json.dumps(manifesto), (EXT_DIR / 'background.js').read_text(encoding='utf-8'), (EXT_DIR / 'content.js').read_text(encoding='utf-8')))

# ---------------------------------------------------------------- checagens estáticas
css = (RAIZ / 'docs' / 'estilo.css').read_text(encoding='utf-8')
html = (RAIZ / 'docs' / 'index.html').read_text(encoding='utf-8')
check('index.html sem <style> e sem script grande', '<style' not in html and not re.search(r'<script>\s*\{', html))
check('config.js antes do app.js', 0 <= html.find('src="config.js"') < html.find('<script src="app.js'))
sem_reserva = []
for m in re.finditer(r'(?<=[{;])\s*([a-z][a-z-]*)\s*:([^;{}]*light-dark\([^;{}]*)', css):
    antes = css[:m.start()].rstrip(';')
    anterior = re.split(r'[{;]', antes)[-1].strip()
    if not anterior.startswith(m.group(1) + ':') or 'light-dark(' in anterior:
        sem_reserva.append(m.group(1))
check('toda declaração com light-dark() tem reserva antes', not sem_reserva, sem_reserva)
vars_ld = set(re.findall(r'(--[\w-]+)\s*:\s*[^;{}]*light-dark\(', css))
bloco = re.search(r'@supports not \(color:light-dark\(#000,#fff\)\)\{:root\{([^}]*)\}\}', css)
check('variáveis com light-dark() têm reserva no @supports', bool(vars_ld) and bloco and vars_ld <= set(re.findall(r'(--[\w-]+):', bloco.group(1))), vars_ld)
manif = json.loads((EXT_DIR / 'manifest.json').read_text(encoding='utf-8'))
check('extensão: só no site e em 127.0.0.1/localhost', manif['content_scripts'][0]['matches'] == ['https://vinigaspar41.github.io/*', 'http://127.0.0.1:*/*', 'http://localhost:*/*'], manif['content_scripts'][0]['matches'])
check('extensão: host_permissions só no OLX imóveis', manif['host_permissions'] == ['https://www.olx.com.br/imoveis/*'], manif['host_permissions'])

# ---------------------------------------------------------------- navegador
with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    def nova(bloquear_vendor=True, **kw):
        ctx = b.new_context(**kw); ctx.route('**/*', rotear(bloquear_vendor))
        pg = ctx.new_page(); pg.on('pageerror', lambda e: errs.append(str(e)))
        return pg
    pg = nova(viewport={'width': 1280, 'height': 860})
    # esperar com wait_for_timeout (não time.sleep): o Playwright síncrono só atende as rotas enquanto está numa chamada
    def dorme(seg): pg.wait_for_timeout(seg * 1000)
    pg.on('request', lambda r: pedidos.append(r.url))
    crit = {'locais': [COPA], 'max_preco': 4500, 'area_min': 30, 'quartos_min': 0}
    # T1: a busca termina e não fica "procurando" (o Viva Real chega depois: testa a atualização leve)
    MODO['atraso_vr'] = 2.0
    prepara(pg, crit); pg.goto(U + '?t=1#descobrir'); dorme(1.0)
    pg.screenshot(path=str(TELAS / 'espera.png'))
    dorme(4.5); MODO['atraso_vr'] = 0
    check('carta aparece', pg.locator('.carta.topo').count() == 1)
    check('dica na 1a carta', pg.locator('.carta.topo .dica').count() == 1)
    href = pg.locator('a.ver').get_attribute('href') or ''
    check('utm no link', ('utm_source=deular' in href and 'x=1' in href), href)
    check('cores: fundo claro calculado', pg.evaluate("getComputedStyle(document.body).backgroundColor") == 'rgb(245, 247, 251)')
    pg.screenshot(path=str(TELAS / 'carta.png'))
    pg.goto(U + '#itens'); dorme(.8)
    t = pg.inner_text('#tela'); check('lista sem "procurando mais" depois do fim', 'procurando mais' not in t)
    check('lista com + cond.', '+ cond.' in t)
    n_fila = len([a for a in estado(pg)['imoveis'].values() if a['status'] == 'fila'])
    check('atualização leve: chegaram os 10 anúncios (ZAP antes, Viva Real depois)', n_fila == 10, n_fila)
    dorme(.8)
    mini = pg.evaluate("[...document.querySelectorAll('.lista .th img')].map(i=>({src:i.getAttribute('src'),g:i.dataset.g||'',ok:i.complete&&i.naturalWidth>0})).filter(i=>i.src.includes('resizedimgs'))")
    check('miniatura menor (600x450) na lista', any('/crop/600x450/' in i['src'] and '/ok/' in i['src'] and i['g'] and i['ok'] for i in mini), mini)
    check('miniatura: se o tamanho menor falha, usa o grande', any('/crop/800x600/' in i['src'] and '/falha/' in i['src'] and not i['g'] and i['ok'] for i in mini), mini)
    pg.click('.item[data-det^="zap:"][data-det$="Copacabana0"]'); dorme(.6)
    det = pg.evaluate("[...document.querySelectorAll('#d-det .fotos img')].map(i=>i.getAttribute('src'))")
    check('detalhes com a foto grande (800x600)', len(det) == 3 and all('/crop/800x600/' in s for s in det), det)
    pg.click('#d-det .fechar'); dorme(.4)
    sb = [u for u in pedidos if 'supabase' in u]
    check('contas: tenta primeiro a cópia do próprio site', sb and sb[0].startswith(U) and sb[0].endswith('vendor/supabase.min.js'), sb[:3])
    pg.goto(U + '#descobrir'); dorme(.6)
    # T4: duplo clique no "quero"
    pg.click('#b-sim'); pg.click('#b-sim', force=True); dorme(1.2)
    st = estado(pg); n_int = len([a for a in st['imoveis'].values() if a['status'] == 'match'])
    check('duplo clique marca 1 só', n_int == 1, n_int)
    check('dica some depois da 1a decisão', pg.locator('.carta.topo .dica').count() == 0)
    # T5: detalhes, X fixo e voltar do navegador
    box = pg.locator('.carta.topo').bounding_box(); pg.mouse.click(box['x'] + box['width'] / 2, box['y'] + box['height'] * 0.85); dorme(.6)
    check('detalhes abre', pg.evaluate("document.querySelector('#d-det').open"))
    pg.evaluate("document.querySelector('#d-det').scrollTop=2000"); dorme(.3)
    fb = pg.locator('#d-det .fechar').bounding_box(); check('X visível após rolar', fb is not None and 0 <= fb['y'] < 200, fb)
    ab = pg.locator('#d-det .acoes-det').bounding_box(); check('ações fixas embaixo', ab is not None, ab)
    pg.screenshot(path=str(TELAS / 'detalhes.png'))
    pg.go_back(); dorme(.6)
    check('voltar fecha detalhes', not pg.evaluate("document.querySelector('#d-det').open"))
    check('voltar mantém a tela', pg.url.endswith('#descobrir'), pg.url)
    # fim da fila
    for i in range(20):
        if pg.locator('.carta.topo').count() == 0:
            break
        pg.keyboard.press('ArrowLeft'); dorme(.45)
    dorme(.6); t = pg.inner_text('#tela')
    check('fim da fila com mensagem certa', 'Você viu todos desta busca' in t, t[:120])
    check('fim sem "procurando"', 'Consultando' not in t and 'Conectando' not in t)
    pg.screenshot(path=str(TELAS / 'fim.png'))
    # T2: nenhum resultado
    MODO['vazio'] = True
    prepara(pg, dict(crit, quartos_min=2, max_preco=4300)); pg.goto(U + '?t=2#descobrir'); dorme(4)
    t = pg.inner_text('#tela'); check('zero resultados explica', 'Nenhum imóvel com esses critérios' in t, t[:150])
    check('atalhos aparecem', pg.locator('[data-atalho]').count() >= 2)
    pg.screenshot(path=str(TELAS / 'vazio.png'))
    pg.click('[data-atalho=preco]'); dorme(.3)
    st = estado(pg); check('atalho aumenta o preço', st['criterios']['max_preco'] == 5200, st['criterios']['max_preco'])
    dorme(3); MODO['vazio'] = False
    # T3: trocar de bairro no meio da busca
    MODO['espera'] = 2.5
    prepara(pg, dict(crit, max_preco=4100)); pg.goto(U + '?t=3#descobrir'); dorme(.8)
    pg.goto(U + '#criterios'); dorme(.5)
    pg.click('[data-tira]'); pg.fill('#q-local', 'tijuca'); dorme(2.0)
    sug = pg.inner_text('#sug') if pg.locator('#sug').is_visible() else ''
    check('reserva sugere Tijuca sem o serviço de mapas', 'Tijuca' in sug, sug[:80])
    pg.keyboard.press('Enter'); dorme(.3); pg.click('#ir'); dorme(7)
    st = estado(pg); fila = [a for a in st['imoveis'].values() if a['status'] == 'fila' and not a.get('velho')]
    bairros = sorted(set(a['bairro'] for a in fila))
    check('troca de bairro não mistura', bairros == ['Tijuca'], bairros)
    MODO['espera'] = 0.6
    desdes = [int(m.group(1)) for u in pedidos for m in [re.search(r'/api/busca/\w+\?desde=(\d+)', u)] if m]
    check('atualização leve: consultas com ?desde= e depois só o que falta', desdes and desdes[0] == 0 and max(desdes) > 0, desdes)
    # T8: sem a biblioteca de contas -> sem "Entrar"
    check('Entrar some sem contas', not pg.locator('.lado .perfil').is_visible())
    # T7: navegador cheio
    q = nova(viewport={'width': 1280, 'height': 860}); prepara(q, crit)
    q.add_init_script("const _s=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(k==='aluguel-agil-v1'&&String(v).length>200)throw new DOMException('cheio','QuotaExceededError');return _s.call(this,k,v)}")
    q.goto(U + '?t=q#descobrir'); dorme(2.2)
    check('avisa quando o navegador enche', 'sem espaço' in q.inner_text('#toast'), q.inner_text('#toast'))
    # biblioteca de contas servida pelo próprio site (docs/vendor, criada pelo workflow vendorizar-supabase)
    if VENDOR.exists():
        check('vendor/supabase.min.js com o SHA-256 esperado', hashlib.sha256(VENDOR.read_bytes()).hexdigest() == SHA_VENDOR)
        v = nova(bloquear_vendor=False, viewport={'width': 1280, 'height': 860}); prepara(v, crit)
        v.goto(U + '?t=v#descobrir'); dorme(2.5)
        check('contas: biblioteca local carrega e "Entrar" aparece', v.evaluate("typeof window.supabase==='object'") and v.locator('.lado .perfil').is_visible())
    else:
        print('(docs/vendor/supabase.min.js ainda não existe: teste da cópia local pulado)')
    # OLX pela extensão (content.js e background.js reais)
    o = nova(viewport={'width': 1280, 'height': 820}); o.add_init_script(init_extensao())
    o.goto(U + 'config.js')
    o.evaluate("c=>{localStorage.clear();localStorage.setItem('aluguel-agil-v1',JSON.stringify({v:1,criterios:{locais:[c],max_preco:4500,area_min:30,quartos_min:0},imoveis:{},vistos:{},historico:[],ultimaBusca:0,ord:0}))}", COPA)
    o.goto(U + '?r=1#itens'); dorme(8)
    r = o.evaluate("""(()=>{const S=JSON.parse(localStorage.getItem('aluguel-agil-v1'));return {urls:window.__olxUrls,fontes:document.querySelector('#fontes-txt')?.textContent,
      olx:Object.values(S.imoveis).filter(a=>a.fonte==='olx').map(a=>a.id),
      tambem:Object.values(S.imoveis).filter(a=>(a.tambem_em||[]).some(x=>x.fonte==='olx')).map(a=>a.fonte),
      versao:document.documentElement.dataset.deularOlx}})()""")
    check('OLX: extensão avisa a versão', r['versao'] == manif['version'], r['versao'])
    check('OLX: pede a página de busca certa', r['urls'][:1] == ['https://www.olx.com.br/imoveis/aluguel/apartamentos/estado-rj/rio-de-janeiro/copacabana?pe=4500'], r['urls'])
    check('OLX: anúncio do OLX listado (sem kitnet e sem outro bairro)', r['olx'] == ['olx:111'], r['olx'])
    check('OLX: repetido vira "também no OLX" de um anúncio do ZAP', r['tambem'] == ['zap'], r['tambem'])
    check('OLX: aparece nas fontes', 'OLX' in (r['fontes'] or ''), r['fontes'])
    o.screenshot(path=str(TELAS / 'olx.png'))
    resp = o.evaluate("""async()=>{const got=[];const h=e=>{if(e.data&&e.data.deular==='olx-resposta')got.push(e.data)};window.addEventListener('message',h);
      window.postMessage({deular:'olx-pedido',id:9001,url:'https://exemplo.com/imoveis/'},location.origin);
      window.postMessage({deular:'olx-pedido',id:'abc',url:'https://www.olx.com.br/imoveis/aluguel/x'},location.origin);
      window.postMessage({deular:'olx-pedido',id:9002,url:'https://www.olx.com.br/imoveis/aluguel/x?a=<b>'},location.origin);
      window.postMessage({deular:'olx-pedido',id:9003,url:'https://www.olx.com.br/imoveis/aluguel/x'},location.origin);
      await new Promise(r=>setTimeout(r,900));window.removeEventListener('message',h);return got.map(g=>[g.id,g.ok,g.erro||''])}""")
    ids = [x[0] for x in resp]
    check('extensão: ignora URL fora do OLX imóveis e id inválido', 9001 not in ids and 'abc' not in ids, resp)
    check('extensão: background recusa endereço fora do padrão', [9002, False, 'endereço não permitido'] in resp, resp)
    check('extensão: pedido válido é respondido', any(x[0] == 9003 and x[1] for x in resp), resp)
    # celular (só capturas de tela)
    m = nova(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    prepara(m, crit); m.goto(U + '#inicio'); dorme(.6); m.screenshot(path=str(TELAS / 'm_inicio.png'), full_page=True)
    m.goto(U + '?t=m#descobrir'); dorme(4); m.screenshot(path=str(TELAS / 'm_carta.png'))
    m.click('#b-sim'); dorme(1); m.click('#b-sim'); dorme(1)
    m.goto(U + '#visitas'); dorme(.6); m.screenshot(path=str(TELAS / 'm_interessados.png'))
    check('sem erros de JavaScript', not errs, errs)
    b.close()

srv.shutdown()
print('OK', len(ok)); print('\n'.join('  ✓ ' + x for x in ok))
print('FALHAS', len(falha)); print('\n'.join('  ✗ ' + x for x in falha))
print('capturas em', TELAS)
sys.exit(1 if falha else 0)
