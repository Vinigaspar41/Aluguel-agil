#!/usr/bin/env python3
"""
app.py — servidor do Deu Lar.

  python app.py            # local: http://localhost:8000
  (no Render: PORT vem do ambiente)

Rotas:
  GET  /                      o site (pasta docs/)
  GET  /api/status            saúde do servidor + catálogo de locais
  POST /api/buscar            começa uma busca e devolve {id}
  GET  /api/busca/<id>        andamento e anúncios encontrados até agora
                              (?desde=N: só o que chegou depois dos N primeiros; ver _resposta_busca)
  GET  /api/diagnostico       testa cada portal (só com ?chave= igual a DIAG_CHAVE; sem ela, 404)

Proteções: CORS só para as origens do site, limite de pedidos por IP e validação do POST.

Só usa a biblioteca padrão + requests/curl_cffi.
"""
from __future__ import annotations

import hmac
import json
import math
import os
import re
import sys
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import portais as P

PASTA = Path(__file__).resolve().parent
SITE = PASTA / "docs"
MAX_PAGINAS = int(os.environ.get("MAX_PAGINAS", "3"))
PAUSA = float(os.environ.get("PAUSA", "1.0"))
CACHE_TTL = 2 * 3600
# Portais do Grupo OLX. A OLX bloqueia servidores na nuvem; ligue com FONTES=zap,vivareal,olx se rodar em casa
ATIVAS = [f for f in os.environ.get("FONTES", "zap,vivareal").split(",") if f in P.FONTES]
JOB_TTL = 3600
JOB_LIMITE = 600          # uma busca que passe disso é encerrada (não fica "rodando" para sempre)

# --- proteções do servidor -------------------------------------------------
# Origens que podem chamar a API pelo navegador. O próprio servidor (site aberto no Render) também vale.
ORIGENS = {"https://vinigaspar41.github.io", "https://aluguel-agil.onrender.com"}
ORIGEM_LOCAL = re.compile(r"^http://(127\.0\.0\.1|localhost)(:\d{1,5})?$")   # testes no computador
MAX_CORPO = 20 * 1024     # bytes do POST /api/buscar
MAX_LOCAIS = 8
MAX_TEXTO = 80            # caracteres de cada campo de texto de um local
LIMITE_BUSCAS = (12, 600)  # POST /api/buscar: 12 a cada 10 min por IP
LIMITE_GETS = (120, 60)    # GET: 120 por minuto por IP
MSG_LIMITE = "muitas buscas seguidas, tente em alguns minutos"
MSG_INTERNO = "erro interno, tente de novo em instantes"

_pool = ThreadPoolExecutor(max_workers=3)          # no máximo 3 consultas aos portais ao mesmo tempo
_cache: dict[tuple, tuple[float, list]] = {}       # (fonte, local, preço, área) -> (quando, anúncios)
_jobs: dict[str, dict] = {}
_trava = threading.Lock()


class Limitador:
    """Janela deslizante por (balde, IP), em memória e segura entre threads."""

    LIMPEZA = 60        # segundos entre limpezas
    MAX_CHAVES = 50_000  # proteção de memória (ex.: X-Forwarded-For inventado a cada pedido)

    def __init__(self):
        self._trava = threading.Lock()
        self._hits: dict[tuple, deque] = {}
        self._janelas: dict[str, float] = {}
        self._ultima_limpeza = time.monotonic()

    def permitir(self, balde: str, ip: str, maximo: int, janela: float) -> bool:
        agora = time.monotonic()
        with self._trava:
            self._janelas[balde] = janela
            if agora - self._ultima_limpeza > self.LIMPEZA or len(self._hits) > self.MAX_CHAVES:
                self._limpar(agora)
            fila = self._hits.setdefault((balde, ip), deque())
            while fila and agora - fila[0] >= janela:
                fila.popleft()
            if len(fila) >= maximo:
                return False
            fila.append(agora)
            return True

    def _limpar(self, agora: float) -> None:
        for chave in list(self._hits):
            fila, janela = self._hits[chave], self._janelas.get(chave[0], 0)
            while fila and agora - fila[0] >= janela:
                fila.popleft()
            if not fila:
                del self._hits[chave]
        if len(self._hits) > self.MAX_CHAVES:  # ainda grande demais: recomeça a contagem
            self._hits.clear()
        self._ultima_limpeza = agora

    def zerar(self) -> None:
        with self._trava:
            self._hits.clear()


limitador = Limitador()


class PedidoInvalido(Exception):
    """Erro de validação: a mensagem vai para quem chamou (400)."""


def _numero(p: dict, campo: str, padrao: float, minimo: float, maximo: float, rotulo: str) -> float:
    v = p.get(campo)
    if v in (None, "", 0, False):
        return float(padrao)
    if isinstance(v, bool):
        raise PedidoInvalido(f"{rotulo} inválido")
    try:
        n = float(v)
    except (TypeError, ValueError):
        raise PedidoInvalido(f"{rotulo} inválido") from None
    if not math.isfinite(n) or not minimo <= n <= maximo:
        raise PedidoInvalido(f"{rotulo} precisa estar entre {minimo:g} e {maximo:g}")
    return n


def _cortar_textos(item):
    """Corta os textos de um local (vindo do navegador) em MAX_TEXTO caracteres."""
    if isinstance(item, str):
        return item[:MAX_TEXTO]
    if isinstance(item, dict):
        return {str(k)[:40]: (v[:MAX_TEXTO] if isinstance(v, str) else v) for k, v in list(item.items())[:30]
                if v is None or isinstance(v, (str, int, float, bool))}
    return None


def validar_busca(p) -> tuple[list, dict, list]:
    """Confere o corpo do POST /api/buscar. Devolve (locais, filtros, fontes) ou lança PedidoInvalido."""
    if not isinstance(p, dict):
        raise PedidoInvalido("pedido inválido")
    brutos = p.get("locais") or []
    if not isinstance(brutos, list):
        raise PedidoInvalido("pedido inválido")
    if len(brutos) > MAX_LOCAIS:
        raise PedidoInvalido(f"escolha no máximo {MAX_LOCAIS} locais")
    locais = [l for l in (P.local_de_dict(_cortar_textos(i)) for i in brutos) if l]
    if not locais:
        raise PedidoInvalido("escolha pelo menos um local")
    filtros = {"max_preco": _numero(p, "max_preco", 4500, 300, 100000, "o valor máximo"),
               "min_preco": _numero(p, "min_preco", 0, 0, 100000, "o valor mínimo"),
               "area_min": _numero(p, "area_min", 0, 0, 2000, "o tamanho mínimo"),
               "area_max": _numero(p, "area_max", 0, 0, 2000, "o tamanho máximo"),
               "quartos_min": int(_numero(p, "quartos_min", 0, 0, 6, "o número de quartos")),
               "so_aluguel": bool(p.get("so_aluguel"))}
    pedidas = p.get("fontes") if isinstance(p.get("fontes"), list) else ATIVAS
    fontes = [f for f in pedidas if isinstance(f, str) and f in ATIVAS] or ATIVAS
    return locais, filtros, fontes


def _msg_fonte(ex: Exception) -> str:
    """Mensagem de erro de um portal sem detalhes internos (corpo da resposta, caminhos, etc.)."""
    texto = str(ex)
    m = re.match(r"HTTP (\d{3})", texto)
    if m:
        return f"o portal respondeu HTTP {m.group(1)}"
    if isinstance(ex, RuntimeError) and texto and len(texto) <= 120 and "\n" not in texto:
        return texto  # mensagens escritas por nós em portais.py
    return "falha ao consultar o portal"


def _limpar_antigos():
    agora = time.time()
    with _trava:
        for k in [k for k, (t, _) in _cache.items() if agora - t > CACHE_TTL]:
            _cache.pop(k, None)
        for k in [k for k, j in _jobs.items() if agora - j["criado"] > JOB_TTL]:
            _jobs.pop(k, None)


def _consultar(fonte: str, loc: P.Local, filtros: dict) -> list:
    chave = (fonte, loc.id, int(filtros["max_preco"]), int(filtros["area_min"]), int(filtros.get("min_preco") or 0),
             int(filtros.get("area_max") or 0))
    with _trava:
        hit = _cache.get(chave)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]
    achados = P.FONTES[fonte](P.Http(), loc, filtros, MAX_PAGINAS, PAUSA)
    with _trava:
        _cache[chave] = (time.time(), achados)
    return achados


def _rodar_job(jid: str, locais: list, filtros: dict, fontes: list):
    job = _jobs[jid]
    try:
        _rodar_job_seguro(job, locais, filtros, fontes)
        job["status"] = "pronto"
    except Exception:  # qualquer surpresa: a busca termina com erro em vez de ficar "rodando" para sempre
        traceback.print_exc(file=sys.stderr)
        job["erros"].append("a busca falhou por um erro interno; tente de novo")
        job["status"] = "erro"


def _rodar_job_seguro(job: dict, locais: list, filtros: dict, fontes: list):
    brutos = []
    tarefas = {(f, l.id): _pool.submit(_consultar, f, l, filtros) for f in fontes for l in locais}
    pendentes = dict(tarefas)
    while pendentes:
        if time.time() - job["criado"] > JOB_LIMITE:  # algum portal travou: encerra o que faltou
            for (fonte, lid), fut in pendentes.items():
                fut.cancel()
                job["erros"].append(f"{P.NOMES_FONTES.get(fonte, fonte)} ({lid}): demorou demais")
                job["resumo"].setdefault(fonte, 0)
                job["feitos"] += 1
            break
        for k, fut in list(pendentes.items()):
            if not fut.done():
                continue
            pendentes.pop(k)
            fonte = k[0]
            try:
                achados = fut.result()
                brutos.extend(achados)
                job["resumo"][fonte] = job["resumo"].get(fonte, 0) + len(achados)
            except Exception as ex:  # uma fonte falhar não derruba as outras
                print(f"[busca] {fonte} {k[1]}: {ex!r}"[:500], file=sys.stderr)
                job["erros"].append(f"{P.NOMES_FONTES.get(fonte, fonte)} ({k[1]}): {_msg_fonte(ex)}")
                job["resumo"].setdefault(fonte, 0)
            job["feitos"] += 1
            ok, desc = P.filtrar(brutos, locais, filtros)
            finais = P.deduplicar([P.Anuncio(**{**a.__dict__, "outras_fontes": []}) for a in ok])
            finais.sort(key=lambda a: (a.total or 9e9))
            job["anuncios"] = [a.para_dict() for a in finais]
            _registrar(job, job["anuncios"])
            job["descartes"] = dict(desc)
        time.sleep(0.3)


def _registrar(job: dict, anuncios: list) -> None:
    """Acrescenta ao registro da busca (job["registro"], só cresce) os anúncios novos ou que mudaram.

    A lista final é reordenada e re-deduplicada a cada portal que termina, então não dá para cortar
    job["anuncios"] por posição. O registro guarda a ordem de chegada: quem já recebeu N itens pede
    ?desde=N e recebe só o resto. Um anúncio que mudou (ex.: ganhou "também no ZAP") entra de novo
    no fim, e o site atualiza a cópia que já tinha.
    """
    enviados = job.setdefault("_enviados", {})
    for a in anuncios:
        if enviados.get(a["id"]) != a:
            enviados[a["id"]] = a
            job["registro"].append(a)


def _resposta_busca(job: dict, consulta: str) -> dict:
    """Corpo do GET /api/busca/<id>.

    Sem ?desde: a lista final inteira, como sempre foi (o robô de aquecimento usa assim).
    Com ?desde=N: só registro[N:]. Em ambos, n e n_total = total de anúncios únicos da busca e
    registro = tamanho do registro (o próximo desde).
    """
    base = {k: job[k] for k in ("status", "feitos", "total", "resumo", "erros", "descartes")}
    final = job["anuncios"]
    registro = job["registro"]
    tam = len(registro)
    bruto = (parse_qs(consulta).get("desde") or [""])[0]
    if bruto.isdigit():
        desde = min(int(bruto), tam)
        anuncios = registro[desde:tam]
    else:
        desde, anuncios = None, final
    return base | {"anuncios": anuncios, "n": len(final), "n_total": len(final), "registro": tam, "desde": desde}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(SITE), **kw)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path.split("?")[0]))

    # --- origem / IP ---------------------------------------------------------
    def _origem_ok(self, origem: str) -> bool:
        if origem in ORIGENS or ORIGEM_LOCAL.match(origem):
            return True
        host = (self.headers.get("Host") or "").strip().lower()
        return bool(host) and urlsplit(origem).netloc.lower() == host  # o site servido por este mesmo servidor

    def _ip(self) -> str:
        xff = self.headers.get("X-Forwarded-For") or ""
        primeiro = xff.split(",")[0].strip()
        return primeiro[:64] or self.client_address[0]

    def _limitar(self, balde: str, regra: tuple) -> bool:
        """True se passou do limite (e já respondeu 429)."""
        if limitador.permitir(balde, self._ip(), *regra):
            return False
        self._json(429, {"erro": MSG_LIMITE}, {"Retry-After": str(int(regra[1] // 2) or 60)})
        return True

    def end_headers(self):
        hdrs = getattr(self, "headers", None)  # pode faltar se o pedido veio malformado
        origem = hdrs.get("Origin") if hdrs else None
        if origem and self._origem_ok(origem):
            self.send_header("Access-Control-Allow-Origin", origem)
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Vary", "Origin")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _json(self, codigo: int, dados, extras: dict | None = None) -> None:
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extras or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_HEAD(self):
        if self.path.startswith("/api/"):
            self.send_response(200)
            self.end_headers()
            return
        super().do_HEAD()

    def do_GET(self):
        try:
            caminho = self.path.split("?")[0]
            # /api/status fica fora do limite: é o teste de saúde do Render e o "acordar" do site/robô
            if caminho != "/api/status" and self._limitar("get", LIMITE_GETS):
                return
            return self._get(caminho)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self._erro_interno()

    def do_POST(self):
        try:
            return self._post()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            self._erro_interno()

    def _erro_interno(self):
        traceback.print_exc(file=sys.stderr)  # detalhe só no log do servidor
        try:
            self._json(500, {"erro": MSG_INTERNO})
        except Exception:
            pass

    def _get(self, caminho: str):
        if caminho == "/api/status":
            return self._json(200, {"ok": True, "motor": P.Http().motor, "versao": 2,
                                    "fontes": {f: P.NOMES_FONTES[f] for f in ATIVAS}})
        if caminho.startswith("/api/busca/"):
            job = _jobs.get(caminho.rsplit("/", 1)[-1])
            if not job:
                return self._json(404, {"erro": "busca não encontrada (o servidor pode ter reiniciado)"})
            return self._json(200, _resposta_busca(job, urlsplit(self.path).query))
        if caminho == "/api/diagnostico":
            segredo = os.environ.get("DIAG_CHAVE") or ""
            chave = (parse_qs(urlsplit(self.path).query).get("chave") or [""])[0]
            if not segredo or not hmac.compare_digest(chave.encode(), segredo.encode()):
                return self._json(404, {"erro": "não encontrado"})
            lid = "flamengo"
            if "local=" in self.path:
                lid = self.path.split("local=")[1].split("&")[0]
            return self._json(200, diagnostico(lid))
        return super().do_GET()

    def _post(self):
        rota = self.path.split("?")[0]
        if rota != "/api/buscar":
            return self._json(404, {"erro": "não encontrado"})
        origem = self.headers.get("Origin")
        if origem and not self._origem_ok(origem):  # outro site tentando usar a API pelo navegador de alguém
            return self._json(403, {"erro": "origem não permitida"})
        if self._limitar("buscar", LIMITE_BUSCAS):
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._json(400, {"erro": "pedido inválido"})
        if n < 0:
            return self._json(400, {"erro": "pedido inválido"})
        if n > MAX_CORPO:
            self.close_connection = True  # não lê o corpo grande
            return self._json(413, {"erro": "pedido grande demais"})
        try:
            p = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, UnicodeDecodeError):
            return self._json(400, {"erro": "pedido inválido"})
        try:
            locais, filtros, fontes = validar_busca(p)
        except PedidoInvalido as ex:
            return self._json(400, {"erro": str(ex)})
        _limpar_antigos()
        jid = uuid.uuid4().hex[:12]
        _jobs[jid] = {"criado": time.time(), "status": "rodando", "feitos": 0, "total": len(locais) * len(fontes),
                      "resumo": {}, "erros": [], "descartes": {}, "anuncios": [], "registro": []}
        threading.Thread(target=_rodar_job, args=(jid, locais, filtros, fontes), daemon=True).start()
        return self._json(200, {"id": jid})


def diagnostico(lid: str = "flamengo") -> dict:
    """Uma consulta curta em cada portal (1 página) para ver se o servidor é bloqueado."""
    loc = P.local_por_id(lid) or P.local_por_id("flamengo")
    if "|" in lid:  # teste de outra cidade: tipo|cidade|uf|estado|zona|bairro|locationId|lat|lon
        t, c, uf, est, zn, b, li, la, lo = (lid.split("|") + [""] * 9)[:9]
        from urllib.parse import unquote
        loc = P.local_de_dict({"tipo": t, "cidade": unquote(c), "uf": uf, "estado": unquote(est), "zona": unquote(zn),
                               "bairro": unquote(b), "locationId": unquote(li), "lat": la, "lon": lo}) or loc
    filtros = {"max_preco": 6000, "area_min": 20}
    out = {"motor": P.Http().motor, "local": loc.nome}
    for f in P.FONTES:
        t0 = time.time()
        try:
            achados = P.FONTES[f](P.Http(), loc, filtros, 1, 0)
            com_foto = sum(1 for a in achados if a.fotos)
            out[f] = {"ok": True, "anuncios": len(achados), "com_foto": com_foto,
                      "segundos": round(time.time() - t0, 1),
                      "exemplo": achados[0].para_dict() if achados else None}
        except Exception as ex:
            out[f] = {"ok": False, "erro": str(ex)[:300], "segundos": round(time.time() - t0, 1),
                      "detalhe": traceback.format_exc()[-400:]}
    return out


def main():
    porta = int(os.environ.get("PORT", "8000"))
    srv = ThreadingHTTPServer(("0.0.0.0", porta), Handler)
    print(f"Deu Lar no ar na porta {porta}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
