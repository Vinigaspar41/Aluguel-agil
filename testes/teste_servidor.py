"""Testes do servidor (app.py) sem internet: os portais são trocados por fontes falsas.

Cobre CORS, limite de pedidos por IP, validação do POST, diagnóstico protegido, buscas com falhas
e a atualização leve (GET /api/busca/<id>?desde=N).

    python testes/teste_servidor.py      # sai com código 1 se algum check falhar
"""
import json, os, socket, sys, threading, time, urllib.request, urllib.error
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
import portais as P, app

OK = []; FALHAS = []
def check(nome, cond, extra=''):
    (OK if cond else FALHAS).append(nome)
    print(('OK   ' if cond else 'FALHA ') + nome + (f'  [{extra}]' if extra and not cond else ''))

def fake(fonte, falha=None):
    def f(h, loc, filtros, mp, pa):
        time.sleep(.2)
        if falha: raise falha
        return [P.Anuncio(fonte=fonte, id=f'{fonte}{k}', bairro=loc.nome, endereco=f'Rua {k}', area=50, aluguel=2000 + k,
                          condominio=300, iptu=50, quartos=2, banheiros=1, vagas=0, titulo='Apto', link=f'https://x/{fonte}/{k}',
                          municipio='Rio de Janeiro', fotos=[], local_id=loc.id) for k in range(3)]
    return f

P.FONTES['zap'] = fake('zap')
P.FONTES['vivareal'] = fake('vivareal', ValueError('/srv/segredo.py linha 12: chave=abc'))
app.ATIVAS[:] = ['zap', 'vivareal']

s = socket.socket(); s.bind(('127.0.0.1', 0)); PORTA = s.getsockname()[1]; s.close()
srv = app.ThreadingHTTPServer(('127.0.0.1', PORTA), app.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{PORTA}'

def req(metodo, caminho, corpo=None, headers=None, bruto=None):
    dados = bruto if bruto is not None else (json.dumps(corpo).encode() if corpo is not None else None)
    r = urllib.request.Request(BASE + caminho, data=dados, method=metodo, headers=headers or {})
    if dados is not None: r.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            b = resp.read(); return resp.status, dict(resp.headers), (json.loads(b) if b and 'json' in resp.headers.get('Content-Type', '') else b)
    except urllib.error.HTTPError as e:
        b = e.read(); return e.code, dict(e.headers), (json.loads(b) if b and 'json' in (e.headers.get('Content-Type') or '') else b)

FLA = {"tipo": "bairro", "cidade": "Rio de Janeiro", "uf": "RJ", "estado": "Rio de Janeiro", "bairro": "Flamengo", "nome": "Flamengo", "id": "flamengo"}
BUSCA = {"locais": [FLA], "max_preco": 4500, "area_min": 30}
ipn = [0]
def ip():  # IP novo por teste (via X-Forwarded-For) para um teste não gastar o limite do outro
    ipn[0] += 1; return {'X-Forwarded-For': f'10.0.0.{ipn[0]}, 172.16.0.1'}

# ---- CORS
for o in ['https://vinigaspar41.github.io', 'http://127.0.0.1:5500', 'http://localhost:8000', 'http://localhost']:
    c, h, _ = req('GET', '/api/status', headers={'Origin': o})
    check(f'CORS permitida {o}', c == 200 and h.get('Access-Control-Allow-Origin') == o, h.get('Access-Control-Allow-Origin'))
for o in ['https://malicioso.com', 'https://vinigaspar41.github.io.evil.com', 'http://127.0.0.1.evil.com', 'null', 'https://localhost:8000']:
    c, h, _ = req('GET', '/api/status', headers={'Origin': o})
    check(f'CORS negada {o}', 'Access-Control-Allow-Origin' not in h, h.get('Access-Control-Allow-Origin'))
c, h, _ = req('GET', '/api/status')
check('sem Origin funciona e sem ACAO', c == 200 and 'Access-Control-Allow-Origin' not in h)
c, h, _ = req('OPTIONS', '/api/buscar', headers={'Origin': 'https://vinigaspar41.github.io', 'Access-Control-Request-Method': 'POST'})
check('preflight permitido', c == 204 and h.get('Access-Control-Allow-Origin') == 'https://vinigaspar41.github.io' and 'POST' in h.get('Access-Control-Allow-Methods', ''))
c, h, b = req('POST', '/api/buscar', BUSCA, headers={'Origin': 'https://malicioso.com', **ip()})
check('POST de origem negada -> 403', c == 403, (c, b))
c, h, b = req('POST', '/api/buscar', BUSCA, headers={'Origin': 'https://aluguel-agil.onrender.com', **ip()})
check('POST do próprio onrender permitido', c == 200, (c, b))
c, h, b = req('POST', '/api/buscar', BUSCA, headers={'Origin': BASE, **ip()})
check('POST mesma origem (Host) permitido', c == 200, (c, b))

# ---- validação
casos = [
    ('JSON inválido', None, b'{nao json', 400),
    ('corpo lista', [1, 2], None, 400),
    ('sem locais', {"locais": []}, None, 400),
    ('9 locais', {"locais": [FLA] * 9}, None, 400),
    ('8 locais ok', {"locais": [FLA] * 8}, None, 200),
    ('max_preco 299', {**BUSCA, "max_preco": 299}, None, 400),
    ('max_preco 300 ok', {**BUSCA, "max_preco": 300}, None, 200),
    ('max_preco 100001', {**BUSCA, "max_preco": 100001}, None, 400),
    ('max_preco texto', {**BUSCA, "max_preco": "abc"}, None, 400),
    ('max_preco NaN', None, b'{"locais":[{"tipo":"bairro","cidade":"Rio de Janeiro","uf":"RJ","bairro":"Flamengo"}],"max_preco":NaN}', 400),
    ('max_preco ausente -> 4500 ok', {"locais": [FLA]}, None, 200),
    ('area_min -1', {**BUSCA, "area_min": -1}, None, 400),
    ('area_max 2001', {**BUSCA, "area_max": 2001}, None, 400),
    ('area_max 2000 ok', {**BUSCA, "area_max": 2000}, None, 200),
    ('quartos 7', {**BUSCA, "quartos_min": 7}, None, 400),
    ('quartos 6 ok', {**BUSCA, "quartos_min": 6}, None, 200),
    ('fontes não-lista ok', {**BUSCA, "fontes": 5}, None, 200),
    ('local string catálogo ok', {"locais": ["flamengo"], "max_preco": 4500}, None, 200),
]
for nome, corpo, bruto, esperado in casos:
    c, h, b = req('POST', '/api/buscar', corpo, headers=ip(), bruto=bruto)
    check(f'validação: {nome} -> {esperado}', c == esperado, (c, b))
grande = {**BUSCA, "lixo": "x" * 21000}
c, h, b = req('POST', '/api/buscar', grande, headers=ip())
check('corpo > 20KB -> 413', c == 413, (c, b))
# textos cortados em 80
longo = {**FLA, "bairro": "Flamengo", "nome": "N" * 500, "zona": "Z" * 500}
loc = app.validar_busca({"locais": [longo]})[0][0]
check('textos cortados em 80', len(loc.zona_nome) <= 80, len(loc.zona_nome))

# ---- jobs: uma fonte falha, a outra não; mensagem sem detalhe interno
c, h, b = req('POST', '/api/buscar', BUSCA, headers=ip())
jid = b['id']
for _ in range(40):
    _, _, j = req('GET', f'/api/busca/{jid}', headers=ip())
    if j['status'] != 'rodando': break
    time.sleep(.3)
check('job com fonte falhando termina "pronto"', j['status'] == 'pronto', j['status'])
check('outra fonte trouxe anúncios', j['resumo'].get('zap') == 3 and j['n'] >= 1, j['resumo'])
check('erro da fonte registrado sem detalhe interno', len(j['erros']) == 1 and 'segredo' not in j['erros'][0] and 'Viva' in j['erros'][0], j['erros'])
print('   erros:', j['erros'])
# HTTP 403 com corpo do portal -> só o código
check('_msg_fonte HTTP', app._msg_fonte(RuntimeError('HTTP 403 — <html>cloudflare ray id 123</html>')) == 'o portal respondeu HTTP 403')

# exceção inesperada fora das fontes (ex.: filtrar quebra) -> job "erro"
orig = P.filtrar
P.filtrar = lambda *a, **k: (_ for _ in ()).throw(KeyError('quebrou'))
c, h, b = req('POST', '/api/buscar', BUSCA, headers=ip()); jid = b['id']
for _ in range(40):
    _, _, j = req('GET', f'/api/busca/{jid}', headers=ip())
    if j['status'] != 'rodando': break
    time.sleep(.3)
P.filtrar = orig
check('exceção inesperada no job -> status "erro"', j['status'] == 'erro' and j['erros'] and 'quebrou' not in ' '.join(j['erros']), (j['status'], j['erros']))
# todas as fontes falham -> pronto com erros (não trava)
P.FONTES['zap'] = fake('zap', RuntimeError('HTTP 500 — x')); app._cache.clear()
c, h, b = req('POST', '/api/buscar', BUSCA, headers=ip()); jid = b['id']
for _ in range(40):
    _, _, j = req('GET', f'/api/busca/{jid}', headers=ip())
    if j['status'] != 'rodando': break
    time.sleep(.3)
check('todas as fontes falham -> termina com 2 erros', j['status'] == 'pronto' and len(j['erros']) == 2, (j['status'], j['erros']))
P.FONTES['zap'] = fake('zap')
# limite de tempo do job
app.JOB_LIMITE, antigo = 1, app.JOB_LIMITE
P.FONTES['zap'] = lambda *a: time.sleep(4) or []; app._cache.clear()
c, h, b = req('POST', '/api/buscar', BUSCA, headers=ip()); jid = b['id']
time.sleep(2.5); _, _, j = req('GET', f'/api/busca/{jid}', headers=ip())
check('job que trava é encerrado pelo JOB_LIMITE', j['status'] == 'pronto' and any('demorou' in e for e in j['erros']), (j['status'], j['erros']))
app.JOB_LIMITE = antigo; P.FONTES['zap'] = fake('zap')
time.sleep(2)

# ---- atualização leve: ?desde=N
def fake_lento(fonte, espera, itens):
    def f(h, loc, filtros, mp, pa):
        time.sleep(espera)
        return [P.Anuncio(fonte=fonte, id=i, bairro=loc.nome, endereco='Rua', area=area, aluguel=aluguel, condominio=400,
                          iptu=50, quartos=2, banheiros=1, vagas=0, titulo=f'Apto {i}', link=f'https://x/{fonte}/{i}',
                          municipio='Rio de Janeiro', fotos=[], local_id=loc.id) for i, area, aluguel in itens]
    return f
# o ZAP chega primeiro; o Viva Real chega depois com um anúncio novo e um repetido do ZAP (z1 ganha "também no Viva Real")
P.FONTES['zap'] = fake_lento('zap', .1, [('z1', 60, 3000), ('z2', 55, 2500), ('z3', 70, 3500)])
P.FONTES['vivareal'] = fake_lento('vivareal', 1.5, [('v1', 60, 3002), ('v2', 45, 1800)])
app._cache.clear()
c, h, b = req('POST', '/api/buscar', BUSCA, headers=ip()); jid = b['id']
recebidos, rec, tamanhos, viu_parcial = {}, 0, [], False
for _ in range(60):
    _, _, j = req('GET', f'/api/busca/{jid}?desde={rec}', headers=ip())
    check_ok = j.get('desde') == rec and isinstance(j.get('n_total'), int) and j.get('registro') == rec + len(j['anuncios'])
    if not check_ok:
        break
    for a in j['anuncios']:
        recebidos[a['id']] = a
    rec += len(j['anuncios']); tamanhos.append(len(j['anuncios']))
    if j['status'] == 'rodando' and recebidos:
        viu_parcial = True
    if j['status'] != 'rodando':
        break
    time.sleep(.2)
check('desde: resposta com desde, n_total e registro coerentes', check_ok, j)
_, _, inteira = req('GET', f'/api/busca/{jid}', headers=ip())
final_ids = {a['id'] for a in inteira['anuncios']}
check('desde: recebeu algo antes do fim (busca parcial)', viu_parcial)
check('desde: juntando os pedaços dá a lista final', set(recebidos) == final_ids, (sorted(recebidos), sorted(final_ids)))
check('desde: n_total = total da lista final', j['n_total'] == len(final_ids) == inteira['n'] == inteira['n_total'], (j['n_total'], len(final_ids)))
z1 = recebidos.get('zap:z1') or {}
check('desde: anúncio que mudou é reenviado (z1 também no Viva Real)', [t['fonte'] for t in z1.get('tambem_em', [])] == ['vivareal'], z1.get('tambem_em'))
check('desde: anúncio repetido não chega como item separado', 'vivareal:v1' not in recebidos, sorted(recebidos))
_, _, vazio = req('GET', f'/api/busca/{jid}?desde={rec}', headers=ip())
check('desde: nada novo -> lista vazia, mas com o total', vazio['anuncios'] == [] and vazio['n_total'] == len(final_ids), vazio)
_, _, alem = req('GET', f'/api/busca/{jid}?desde=99999', headers=ip())
check('desde: valor além do fim -> vazio, desde ajustado', alem['anuncios'] == [] and alem['desde'] == rec, (alem['desde'], rec))
_, _, ruim = req('GET', f'/api/busca/{jid}?desde=abc', headers=ip())
check('desde inválido -> lista inteira (como sem desde)', ruim['desde'] is None and len(ruim['anuncios']) == len(final_ids))
_, _, zero = req('GET', f'/api/busca/{jid}?desde=0', headers=ip())
check('desde=0 -> registro inteiro', len(zero['anuncios']) == zero['registro'] == rec)
check('sem desde: formato antigo (n e anuncios = lista final)', inteira['desde'] is None and inteira['n'] == len(inteira['anuncios']))
P.FONTES['zap'] = fake('zap'); P.FONTES['vivareal'] = fake('vivareal', ValueError('/srv/segredo.py linha 12: chave=abc'))
app._cache.clear()

# ---- diagnóstico
os.environ.pop('DIAG_CHAVE', None)
c, _, b = req('GET', '/api/diagnostico', headers=ip()); check('diagnóstico sem DIAG_CHAVE -> 404', c == 404, c)
c, _, b = req('GET', '/api/diagnostico?chave=', headers=ip()); check('diagnóstico chave vazia sem env -> 404', c == 404, c)
os.environ['DIAG_CHAVE'] = 's3gredo'
app.diagnostico, diag_orig = (lambda lid='flamengo': {"ok": True, "lid": lid}), app.diagnostico
c, _, b = req('GET', '/api/diagnostico', headers=ip()); check('diagnóstico sem chave -> 404', c == 404, c)
c, _, b = req('GET', '/api/diagnostico?chave=errada', headers=ip()); check('diagnóstico chave errada -> 404', c == 404, c)
c, _, b = req('GET', '/api/diagnostico?chave=s3gredo&local=botafogo', headers=ip()); check('diagnóstico chave certa -> 200', c == 200 and b.get('lid') == 'botafogo', (c, b))
app.diagnostico = diag_orig

# ---- erro interno genérico
orig_status = app.Handler._get
def boom(self, caminho):
    if caminho == '/api/status': raise RuntimeError('/home/segredo/caminho interno')
    return orig_status(self, caminho)
app.Handler._get = boom
c, _, b = req('GET', '/api/status'); check('exceção na rota -> 500 genérico', c == 500 and 'segredo' not in json.dumps(b), (c, b))
app.Handler._get = orig_status

# ---- limite por IP
app.limitador.zerar()
H = {'X-Forwarded-For': '203.0.113.7, 10.0.0.1'}
codes = [req('POST', '/api/buscar', BUSCA, headers=H)[0] for _ in range(13)]
check('12 POST ok e o 13º -> 429', codes[:12] == [200] * 12 and codes[12] == 429, codes)
c, h, b = req('POST', '/api/buscar', BUSCA, headers=H)
check('429 com mensagem certa', c == 429 and b == {"erro": "muitas buscas seguidas, tente em alguns minutos"} and h.get('Retry-After'), (c, b))
c, h, b = req('POST', '/api/buscar', BUSCA, headers={'X-Forwarded-For': '203.0.113.8'})
check('outro IP não é afetado', c == 200, c)
c, h, b = req('POST', '/api/buscar', BUSCA, headers={'Origin': 'https://vinigaspar41.github.io', **H})
check('429 legível pelo site (tem CORS)', c == 429 and h.get('Access-Control-Allow-Origin') == 'https://vinigaspar41.github.io')
H2 = {'X-Forwarded-For': '198.51.100.9'}
codes = [req('GET', '/api/busca/inexistente', headers=H2)[0] for _ in range(121)]
check('120 GET ok e o 121º -> 429', codes[:120] == [404] * 120 and codes[120] == 429, codes[-3:])
check('/api/status fora do limite de GET', req('GET', '/api/status', headers=H2)[0] == 200)
c = req('GET', '/', headers=H2)[0]; check('estático também limitado', c == 429, c)
# sem X-Forwarded-For usa client_address
app.limitador.zerar()
codes = [req('POST', '/api/buscar', BUSCA)[0] for _ in range(13)]
check('sem XFF: limite pelo IP da conexão', codes[12] == 429 and codes[11] == 200, codes)
# janela expira (limitador isolado, janela curta)
L = app.Limitador()
r1 = [L.permitir('t', 'a', 2, 0.5) for _ in range(3)]; time.sleep(.6); r2 = L.permitir('t', 'a', 2, 0.5)
check('janela desliza/expira', r1 == [True, True, False] and r2)
L.LIMPEZA = 0; L.permitir('t', 'b', 2, 0.5); time.sleep(.6); L.permitir('t', 'c', 2, 0.5)
check('limpeza periódica remove IPs inativos', ('t', 'b') not in L._hits and ('t', 'a') not in L._hits, list(L._hits))
# thread-safety: 50 threads x 10 pedidos no mesmo IP, limite 100 -> exatamente 100 aceitos
L = app.Limitador(); aceitos = []
def bater():
    for _ in range(10): aceitos.append(L.permitir('x', 'ip', 100, 60))
ts = [threading.Thread(target=bater) for _ in range(50)]; [t.start() for t in ts]; [t.join() for t in ts]
check('thread-safe (500 tentativas, 100 aceitas)', sum(aceitos) == 100, sum(aceitos))

# ---- robô: /api/status a cada 10 min + 1 POST + ~36 polls em 3 min ficam abaixo dos limites
app.limitador.zerar(); R = {'X-Forwarded-For': '140.82.112.1'}
okr = req('GET', '/api/status', headers=R)[0] == 200 and req('POST', '/api/buscar', BUSCA, headers=R)[0] == 200
okr = okr and all(req('GET', '/api/busca/x', headers=R)[0] == 404 for _ in range(40))
check('padrão do robô não toma 429', okr)

srv.shutdown()
print(f'\n{len(OK)} ok, {len(FALHAS)} falhas', FALHAS)
sys.exit(1 if FALHAS else 0)
