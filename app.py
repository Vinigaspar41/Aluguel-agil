#!/usr/bin/env python3
"""
app.py — servidor do Aluguel Ágil.

  python app.py            # local: http://localhost:8000
  (no Render: PORT vem do ambiente)

Rotas:
  GET  /                      o site (pasta docs/)
  GET  /api/status            saúde do servidor + catálogo de locais
  POST /api/buscar            começa uma busca e devolve {id}
  GET  /api/busca/<id>        andamento e anúncios encontrados até agora
  GET  /api/diagnostico       testa cada portal (usado para checar bloqueios)

Só usa a biblioteca padrão + requests/curl_cffi.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import portais as P

PASTA = Path(__file__).resolve().parent
SITE = PASTA / "docs"
MAX_PAGINAS = int(os.environ.get("MAX_PAGINAS", "3"))
PAUSA = float(os.environ.get("PAUSA", "1.0"))
CACHE_TTL = 2 * 3600
# OLX bloqueia servidores na nuvem; ligue com FONTES=zap,vivareal,quintoandar,olx se rodar em casa
ATIVAS = [f for f in os.environ.get("FONTES", "zap,vivareal,quintoandar").split(",") if f in P.FONTES]
JOB_TTL = 3600

_pool = ThreadPoolExecutor(max_workers=3)          # no máximo 3 consultas aos portais ao mesmo tempo
_cache: dict[tuple, tuple[float, list]] = {}       # (fonte, local, preço, área) -> (quando, anúncios)
_jobs: dict[str, dict] = {}
_trava = threading.Lock()


def _limpar_antigos():
    agora = time.time()
    with _trava:
        for k in [k for k, (t, _) in _cache.items() if agora - t > CACHE_TTL]:
            _cache.pop(k, None)
        for k in [k for k, j in _jobs.items() if agora - j["criado"] > JOB_TTL]:
            _jobs.pop(k, None)


def _consultar(fonte: str, loc: P.Local, filtros: dict) -> list:
    chave = (fonte, loc.id, int(filtros["max_preco"]), int(filtros["area_min"]))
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
    brutos = []
    tarefas = {(f, l.id): _pool.submit(_consultar, f, l, filtros) for f in fontes for l in locais}
    pendentes = dict(tarefas)
    while pendentes:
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
                job["erros"].append(f"{P.NOMES_FONTES[fonte]} ({k[1]}): {str(ex)[:120]}")
                job["resumo"].setdefault(fonte, 0)
            job["feitos"] += 1
            ok, desc = P.filtrar(brutos, locais, filtros)
            finais = P.deduplicar([P.Anuncio(**{**a.__dict__, "outras_fontes": []}) for a in ok])
            finais.sort(key=lambda a: (a.total or 9e9))
            job["anuncios"] = [a.para_dict() for a in finais]
            job["descartes"] = dict(desc)
        time.sleep(0.3)
    job["status"] = "pronto"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(SITE), **kw)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path.split("?")[0]))

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def _json(self, codigo: int, dados) -> None:
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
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
        caminho = self.path.split("?")[0]
        if caminho == "/api/status":
            return self._json(200, {"ok": True, "motor": P.Http().motor, "versao": 2,
                                    "fontes": {f: P.NOMES_FONTES[f] for f in ATIVAS}})
        if caminho.startswith("/api/busca/"):
            job = _jobs.get(caminho.rsplit("/", 1)[-1])
            if not job:
                return self._json(404, {"erro": "busca não encontrada (o servidor pode ter reiniciado)"})
            desde = 0
            if "?" in self.path and "desde=" in self.path:
                try:
                    desde = int(self.path.split("desde=")[1].split("&")[0])
                except ValueError:
                    desde = 0
            return self._json(200, {k: job[k] for k in ("status", "feitos", "total", "resumo", "erros",
                                                        "descartes")} | {"anuncios": job["anuncios"],
                                                                         "n": len(job["anuncios"]), "desde": desde})
        if caminho == "/api/locais":
            from urllib.parse import parse_qs, urlparse
            q = (parse_qs(urlparse(self.path).query).get("q") or [""])[0].strip()
            if len(q) < 2:
                return self._json(200, {"locais": []})
            try:
                return self._json(200, {"locais": P.buscar_locais(P.Http(), q[:80])})
            except Exception as ex:
                return self._json(502, {"erro": f"não consegui buscar locais agora ({str(ex)[:100]})"})
        if caminho == "/api/diagnostico":
            lid = "flamengo"
            if "local=" in self.path:
                lid = self.path.split("local=")[1].split("&")[0]
            return self._json(200, diagnostico(lid))
        return super().do_GET()

    def do_POST(self):
        rota = self.path.split("?")[0]
        if rota not in ("/api/buscar", "/api/relacionados"):
            return self._json(404, {"erro": "não encontrado"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            p = json.loads(self.rfile.read(n) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self._json(400, {"erro": "pedido inválido"})
        if rota == "/api/relacionados":
            try:
                return self._json(200, {"locais": P.relacionados(P.Http(), p.get("local") or {})})
            except Exception as ex:
                return self._json(200, {"locais": [], "erro": str(ex)[:100]})
        locais = [l for l in (P.local_de_dict(i) for i in (p.get("locais") or [])[:8]) if l]
        if not locais:
            return self._json(400, {"erro": "escolha pelo menos um local"})
        filtros = {"max_preco": float(p.get("max_preco") or 4500), "area_min": float(p.get("area_min") or 30),
                   "quartos_min": int(p.get("quartos_min") or 0), "so_aluguel": bool(p.get("so_aluguel"))}
        fontes = [f for f in (p.get("fontes") or ATIVAS) if f in ATIVAS] or ATIVAS
        _limpar_antigos()
        jid = uuid.uuid4().hex[:12]
        _jobs[jid] = {"criado": time.time(), "status": "rodando", "feitos": 0, "total": len(locais) * len(fontes),
                      "resumo": {}, "erros": [], "descartes": {}, "anuncios": []}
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
    print(f"Aluguel Ágil no ar na porta {porta}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
