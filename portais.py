"""
portais.py — busca de apartamentos para alugar no ZAP Imóveis, Viva Real, QuintoAndar e OLX.

É o mesmo motor do script original (busca, filtros, deduplicação), com três acréscimos:
  - locais por bairro, por zona (Zona Sul, Centro, Zona Norte, Zona Oeste) ou a cidade toda;
  - fotos de cada anúncio;
  - cada anúncio guarda o link e o nome do portal de origem (o cliente sempre fecha no portal).
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field, asdict
from typing import Optional

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
NOMES_FONTES = {"zap": "ZAP Imóveis", "vivareal": "Viva Real", "quintoandar": "QuintoAndar", "olx": "OLX"}
ALUGUEL_MINIMO = 700
COMPACTOS = re.compile(r"kit\s*-?\s*net|kitinete|quitinete|quitinet|kitchenette|studio|estudio|\bloft|conjugad")


def norm(texto) -> str:
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in texto if not unicodedata.combining(c)).lower().strip()


def slug(texto) -> str:
    return re.sub(r"[^a-z0-9]+", "-", norm(texto)).strip("-")


def num(valor) -> Optional[float]:
    if valor is None:
        return None
    if isinstance(valor, (list, tuple)):
        return num(valor[0]) if valor else None
    if isinstance(valor, (int, float)):
        return float(valor) if valor > 0 else None
    s = re.sub(r"[^\d,.]", "", str(valor))
    if not s:
        return None
    s = s.replace(".", "").replace(",", ".")
    try:
        v = float(s)
    except ValueError:
        return None
    return v if v > 0 else None


def inteiro(valor) -> Optional[int]:
    v = num(valor)
    return int(v) if v is not None else None


def brl(v) -> str:
    return "—" if v is None else "R$ " + f"{v:,.0f}".replace(",", ".")


# ----------------------------------------------------------------------------
# Locais
# ----------------------------------------------------------------------------
ZONAS = {
    "zona-sul":   {"nome": "Zona Sul",   "zap": "Zona Sul",   "olx": "zona-sul",   "lat": -22.965, "lon": -43.195,
                   "bbox": (-23.005, -22.915, -43.270, -43.150)},
    "centro":     {"nome": "Centro",     "zap": "Centro",     "olx": "centro",     "lat": -22.910, "lon": -43.190,
                   "bbox": (-22.930, -22.890, -43.215, -43.165)},
    "zona-norte": {"nome": "Zona Norte", "zap": "Zona Norte", "olx": "zona-norte", "lat": -22.880, "lon": -43.280,
                   "bbox": (-22.935, -22.790, -43.380, -43.200)},
    "zona-oeste": {"nome": "Zona Oeste", "zap": "Zona Oeste", "olx": "zona-oeste", "lat": -22.960, "lon": -43.420,
                   "bbox": (-23.030, -22.880, -43.600, -43.290)},
}
CIDADE = {"id": "rio", "nome": "Rio de Janeiro (cidade toda)", "lat": -22.9068, "lon": -43.1729,
          "bbox": (-23.08, -22.75, -43.80, -43.10)}

_B = [  # nome, zona, lat, lon
    ("Flamengo", "zona-sul", -22.9329, -43.1757), ("Laranjeiras", "zona-sul", -22.9353, -43.1870),
    ("Catete", "zona-sul", -22.9264, -43.1771), ("Glória", "zona-sul", -22.9205, -43.1760),
    ("Botafogo", "zona-sul", -22.9519, -43.1840), ("Cosme Velho", "zona-sul", -22.9405, -43.1985),
    ("Humaitá", "zona-sul", -22.9560, -43.1990), ("Urca", "zona-sul", -22.9490, -43.1650),
    ("Leme", "zona-sul", -22.9631, -43.1680), ("Copacabana", "zona-sul", -22.9711, -43.1822),
    ("Ipanema", "zona-sul", -22.9838, -43.2096), ("Leblon", "zona-sul", -22.9844, -43.2233),
    ("Lagoa", "zona-sul", -22.9732, -43.2031), ("Jardim Botânico", "zona-sul", -22.9668, -43.2235),
    ("Gávea", "zona-sul", -22.9790, -43.2318), ("São Conrado", "zona-sul", -22.9969, -43.2627),
    ("Centro", "centro", -22.9068, -43.1780), ("Lapa", "centro", -22.9133, -43.1808),
    ("Santa Teresa", "centro", -22.9213, -43.1870), ("Rio Comprido", "centro", -22.9230, -43.2090),
    ("Estácio", "centro", -22.9150, -43.2050), ("Cidade Nova", "centro", -22.9110, -43.2010),
    ("Gamboa", "centro", -22.8970, -43.1930), ("Saúde", "centro", -22.8970, -43.1840),
    ("Santo Cristo", "centro", -22.8980, -43.2040), ("Catumbi", "centro", -22.9170, -43.1980),
    ("Tijuca", "zona-norte", -22.9250, -43.2330), ("Grajaú", "zona-norte", -22.9230, -43.2620),
    ("Vila Isabel", "zona-norte", -22.9160, -43.2470), ("Maracanã", "zona-norte", -22.9120, -43.2300),
    ("Andaraí", "zona-norte", -22.9290, -43.2490), ("Praça da Bandeira", "zona-norte", -22.9110, -43.2170),
    ("São Cristóvão", "zona-norte", -22.8990, -43.2230), ("Méier", "zona-norte", -22.9020, -43.2800),
    ("Engenho Novo", "zona-norte", -22.9050, -43.2650), ("Cachambi", "zona-norte", -22.8880, -43.2770),
    ("Todos os Santos", "zona-norte", -22.8960, -43.2820), ("Penha", "zona-norte", -22.8420, -43.2770),
    ("Vila da Penha", "zona-norte", -22.8420, -43.3100), ("Madureira", "zona-norte", -22.8730, -43.3380),
    ("Jardim Guanabara", "zona-norte", -22.8130, -43.2010),
    ("Barra da Tijuca", "zona-oeste", -23.0004, -43.3659), ("Recreio dos Bandeirantes", "zona-oeste", -23.0190, -43.4640),
    ("Jacarepaguá", "zona-oeste", -22.9640, -43.3900), ("Freguesia (Jacarepaguá)", "zona-oeste", -22.9410, -43.3420),
    ("Taquara", "zona-oeste", -22.9220, -43.3720), ("Pechincha", "zona-oeste", -22.9300, -43.3530),
    ("Itanhangá", "zona-oeste", -22.9960, -43.3050), ("Campo Grande", "zona-oeste", -22.9020, -43.5620),
]
BAIRROS = {slug(n): {"nome": n, "zona": z, "lat": la, "lon": lo} for n, z, la, lo in _B}


EXTRAS = {norm(n): z for z, ns in {
    "zona-sul": ["Rocinha", "Vidigal", "Lagoa Rodrigo de Freitas", "Jardim Botanico"],
    "centro": ["Paquetá", "Benfica", "Mangueira", "Caju", "Vasco da Gama", "Rio Comprido"],
    "zona-norte": ["Rocha", "Riachuelo", "Sampaio", "Engenho de Dentro", "Lins de Vasconcelos", "Abolição",
                   "Piedade", "Encantado", "Pilares", "Água Santa", "Del Castilho", "Higienópolis", "Bonsucesso",
                   "Ramos", "Olaria", "Irajá", "Vista Alegre", "Vicente de Carvalho", "Tomás Coelho", "Cascadura",
                   "Campinho", "Oswaldo Cruz", "Bento Ribeiro", "Marechal Hermes", "Ilha do Governador", "Tauá",
                   "Cocotá", "Portuguesa", "Freguesia (Ilha do Governador)", "Pechincha", "Alto da Boa Vista",
                   "Usina", "Benfica", "São Francisco Xavier", "Jacaré", "Maria da Graça", "Inhaúma"],
    "zona-oeste": ["Vargem Pequena", "Vargem Grande", "Camorim", "Anil", "Gardênia Azul", "Curicica",
                   "Tanque", "Praça Seca", "Vila Valqueire", "Bangu", "Realengo", "Santa Cruz", "Guaratiba",
                   "Sepetiba", "Grumari", "Joá", "Cidade de Deus", "Freguesia"],
}.items() for n in ns}


def catalogo() -> list[dict]:
    """Locais que o site oferece, na ordem em que aparecem."""
    out = [{"id": "rio", "tipo": "cidade", "nome": CIDADE["nome"]}]
    out += [{"id": k, "tipo": "zona", "nome": v["nome"]} for k, v in ZONAS.items()]
    out += [{"id": k, "tipo": "bairro", "nome": v["nome"], "zona": ZONAS[v["zona"]]["nome"]}
            for k, v in BAIRROS.items()]
    return out


@dataclass
class Local:
    id: str                       # chave única (locationId do portal)
    tipo: str                     # bairro | zona | cidade
    nome: str
    zona: Optional[str] = None    # id da zona no catálogo do Rio (só para a OLX)
    lat: float = 0.0
    lon: float = 0.0
    bbox: Optional[tuple] = None
    cidade: str = "Rio de Janeiro"
    uf: str = "RJ"
    estado: str = "Rio de Janeiro"
    zona_nome: str = ""           # "Zona Sul", "Centro"... como o portal chama
    bairro: str = ""
    location_id: str = ""


RAIO = {"bairro": 0.015, "zona": 0.07, "cidade": 0.16}


def _caixa(lat, lon, tipo):
    d = RAIO.get(tipo, 0.02)
    return (lat - d, lat + d, lon - d, lon + d)


def local_por_id(lid: str) -> Optional[Local]:
    """Locais antigos do catálogo do Rio (versão 1 do site)."""
    base = {"cidade": "Rio de Janeiro", "uf": "RJ", "estado": "Rio de Janeiro"}
    if lid == "rio":
        return Local("BR>Rio de Janeiro>NULL>Rio de Janeiro", "cidade", "Rio de Janeiro", None, CIDADE["lat"],
                     CIDADE["lon"], CIDADE["bbox"], location_id="BR>Rio de Janeiro>NULL>Rio de Janeiro", **base)
    if lid in ZONAS:
        z = ZONAS[lid]
        loc_id = f"BR>Rio de Janeiro>NULL>Rio de Janeiro>{z['zap']}"
        return Local(loc_id, "zona", z["nome"], lid, z["lat"], z["lon"], z["bbox"], zona_nome=z["zap"],
                     location_id=loc_id, **base)
    if lid in BAIRROS:
        b = BAIRROS[lid]
        zn = ZONAS[b["zona"]]["zap"]
        loc_id = f"BR>Rio de Janeiro>NULL>Rio de Janeiro>{zn}>{b['nome']}"
        return Local(loc_id, "bairro", b["nome"], b["zona"], b["lat"], b["lon"], _caixa(b["lat"], b["lon"], "bairro"),
                     zona_nome=zn, bairro=b["nome"], location_id=loc_id, **base)
    return None


def local_de_dict(d) -> Optional[Local]:
    """Local escolhido no site (vem do autocompletar do portal)."""
    if isinstance(d, str):
        return local_por_id(d)
    if not isinstance(d, dict):
        return None
    if d.get("antigo"):
        return local_por_id(str(d["antigo"]))
    tipo = d.get("tipo") if d.get("tipo") in ("bairro", "zona", "cidade") else "cidade"
    cidade, uf = str(d.get("cidade") or "").strip(), str(d.get("uf") or "").strip().upper()
    if not cidade:
        return None
    def coord(v):
        try:
            return float(v) if v not in (None, "") else None
        except (TypeError, ValueError):
            return None
    lat, lon = coord(d.get("lat")), coord(d.get("lon"))
    zona_nome, bairro = str(d.get("zona") or ""), str(d.get("bairro") or "")
    zid = None
    if norm(cidade) == "rio de janeiro":
        zid = next((k for k, v in ZONAS.items() if norm(v["zap"]) == norm(zona_nome)), None)
        cat = BAIRROS.get(slug(bairro))
        if cat:
            zid = zid or cat["zona"]
            lat, lon = lat or cat["lat"], lon or cat["lon"]
    if lat is None or lon is None:
        return None
    loc_id = str(d.get("locationId") or d.get("id") or "")
    nome = bairro if tipo == "bairro" else (zona_nome if tipo == "zona" else cidade)
    return Local(loc_id or f"{uf}>{cidade}>{zona_nome}>{bairro}", tipo, nome, zid, lat, lon, _caixa(lat, lon, tipo),
                 cidade=cidade, uf=uf, estado=str(d.get("estado") or ""), zona_nome=zona_nome, bairro=bairro,
                 location_id=loc_id)


# ----------------------------------------------------------------------------
# Autocompletar de locais (o mesmo que o ZAP usa na busca) e sugestões
# ----------------------------------------------------------------------------
LOC_API = "https://glue-api.zapimoveis.com.br/v3/locations"
_cache_loc: dict = {}


def _loc_api(http, q: str, tamanho: int = 20) -> dict:
    chave = (norm(q), tamanho)
    hit = _cache_loc.get(chave)
    if hit and time.time() - hit[0] < 86400:
        return hit[1]
    r = http.req("GET", LOC_API, params={"portal": "ZAP", "fields": "neighborhood,city,zone", "size": tamanho, "q": q},
                 headers={"Accept": "application/json"}, timeout=12)
    data = r.json()
    if len(_cache_loc) > 3000:
        _cache_loc.clear()
    _cache_loc[chave] = (time.time(), data)
    return data


def _para_local(tipo: str, a: dict) -> Optional[dict]:
    pt = a.get("point") or {}
    if not a.get("city") or not a.get("locationId") or not pt.get("lat"):
        return None
    cidade, uf, zona, bairro = a["city"], a.get("stateAcronym") or "", a.get("zone") or "", a.get("neighborhood") or ""
    t = {"neighborhood": "bairro", "zone": "zona", "city": "cidade"}[tipo]
    nome = {"bairro": bairro, "zona": zona, "cidade": cidade}[t]
    if not nome:
        return None
    sub = {"bairro": f"{zona + ' · ' if zona else ''}{cidade}, {uf}", "zona": f"Região · {cidade}, {uf}",
           "cidade": f"Cidade · {a.get('state') or uf}"}[t]
    return {"id": a["locationId"], "locationId": a["locationId"], "tipo": t, "nome": nome, "sub": sub,
            "cidade": cidade, "uf": uf, "estado": a.get("state") or "", "zona": zona, "bairro": bairro,
            "lat": round(pt["lat"], 6), "lon": round(pt["lon"], 6)}


def buscar_locais(http, q: str, limite: int = 10) -> list[dict]:
    data = _loc_api(http, q)
    vistos, out = set(), []
    for tipo in ("city", "zone", "neighborhood"):
        for l in ((data.get(tipo) or {}).get("result") or {}).get("locations") or []:
            item = _para_local(tipo, l.get("address") or {})
            if item and item["id"] not in vistos:
                vistos.add(item["id"])
                out.append(item)
    # cidades e regiões primeiro, mas sem esconder um bairro que bate exatamente com o texto
    exato = [x for x in out if norm(x["nome"]) == norm(q)]
    resto = [x for x in out if x not in exato]
    return (exato + resto)[:limite]


def _dist(a, b) -> float:
    return ((a["lat"] - b["lat"]) ** 2 + ((a["lon"] - b["lon"]) * 0.92) ** 2) ** 0.5


def relacionados(http, d: dict, limite: int = 8) -> list[dict]:
    """Sugestões a partir de um local escolhido: bairros vizinhos, a região e a cidade inteira."""
    if not isinstance(d, dict) or not d.get("cidade"):
        return []
    cidade, uf, zona = d["cidade"], d.get("uf", ""), d.get("zona") or ""
    prefixo_cidade = "BR>" + str(d.get("locationId", "")).split("BR>", 1)[-1].split(">")[0] if d.get("locationId") else ""
    sug, vistos = [], {d.get("id")}

    def poe(x):
        if x and x["id"] not in vistos and norm(x["cidade"]) == norm(cidade):
            vistos.add(x["id"])
            sug.append(x)

    consulta = f"{zona} {cidade}" if (d.get("tipo") == "bairro" and zona) else cidade
    try:
        achados = buscar_locais(http, consulta, limite=40)
    except Exception:
        achados = []
    vizinhos = [x for x in achados if x["tipo"] == "bairro" and norm(x["cidade"]) == norm(cidade)
                and (not zona or d.get("tipo") != "bairro" or x["zona"] == zona or not x["zona"])]
    if d.get("tipo") == "bairro":
        vizinhos.sort(key=lambda x: _dist(x, d))
    for x in vizinhos[:5]:
        poe(x)
    if d.get("tipo") == "bairro" and zona:
        poe(next((x for x in achados if x["tipo"] == "zona" and x["zona"] == zona), None))
    if d.get("tipo") != "cidade":
        poe(next((x for x in achados if x["tipo"] == "cidade"), None) or next(
            (x for x in buscar_locais(http, f"{cidade} {uf}", limite=10) if x["tipo"] == "cidade"), None))
    else:
        for x in achados:
            if x["tipo"] == "zona":
                poe(x)
    return sug[:limite]


# ----------------------------------------------------------------------------
# Anúncio
# ----------------------------------------------------------------------------
@dataclass
class Anuncio:
    fonte: str
    id: str
    bairro: str
    endereco: str
    area: Optional[float]
    aluguel: Optional[float]
    condominio: Optional[float] = None
    iptu: Optional[float] = None
    total_informado: Optional[float] = None
    quartos: Optional[int] = None
    banheiros: Optional[int] = None
    vagas: Optional[int] = None
    titulo: str = ""
    link: str = ""
    tipo: str = ""
    municipio: str = ""
    fotos: list = field(default_factory=list)
    obs: str = ""
    local_id: str = ""
    outras_fontes: list = field(default_factory=list)  # [(fonte, link)]

    @property
    def total(self) -> Optional[float]:
        if self.total_informado:
            return self.total_informado
        if self.aluguel is None:
            return None
        return self.aluguel + (self.condominio or 0) + (self.iptu or 0)

    @property
    def chave(self) -> str:
        return f"{self.fonte}:{self.id}"

    def para_dict(self) -> dict:
        r = lambda v: round(v) if v else None  # noqa: E731
        return {
            "id": self.chave, "fonte": self.fonte, "portal": NOMES_FONTES.get(self.fonte, self.fonte),
            "link": self.link, "bairro": self.bairro, "rua": self.endereco or "", "municipio": self.municipio,
            "area": r(self.area), "quartos": self.quartos, "banheiros": self.banheiros, "vagas": self.vagas,
            "aluguel": r(self.aluguel), "condominio": r(self.condominio), "iptu": r(self.iptu),
            "total": r(self.total), "total_inclui_taxas": bool(self.total_informado),
            "titulo": self.titulo, "tipo": self.tipo, "fotos": self.fotos[:12], "obs": self.obs,
            "tambem_em": [{"fonte": f, "portal": NOMES_FONTES.get(f, f), "link": l} for f, l in self.outras_fontes],
            "chave_imovel": [norm(self.bairro), round(self.area or 0), round((self.aluguel or 0) / 10)],
            "local_id": self.local_id,
        }


# ----------------------------------------------------------------------------
# HTTP
# ----------------------------------------------------------------------------
class Http:
    def __init__(self):
        try:
            from curl_cffi import requests as creq
            self.s = creq.Session(impersonate="chrome")
            self.motor = "curl_cffi"
        except ImportError:
            import requests
            self.s = requests.Session()
            self.s.headers["User-Agent"] = UA
            self.motor = "requests"
        self.s.headers["Accept-Language"] = "pt-BR,pt;q=0.9,en;q=0.8"

    def req(self, metodo, url, **kw):
        kw.setdefault("timeout", 25)
        r = self.s.request(metodo, url, **kw)
        if r.status_code >= 400:
            motivo = re.sub(r"\s+", " ", r.text or "")[:160]
            raise RuntimeError(f"HTTP {r.status_code} — {motivo}")
        return r


# ----------------------------------------------------------------------------
# ZAP e Viva Real (glue-api do Grupo OLX)
# ----------------------------------------------------------------------------
GLUE = {
    "zap": ("https://glue-api.zapimoveis.com.br/v2/listings", ".zapimoveis.com.br", "https://www.zapimoveis.com.br"),
    "vivareal": ("https://glue-api.vivareal.com/v2/listings", ".vivareal.com.br", "https://www.vivareal.com.br"),
}
TIPOS_OK_SLUG = re.compile(r"/imovel/aluguel-(apartamento|flat|cobertura)")
TIPOS_OK_API = {"APARTMENT", "FLAT", "PENTHOUSE"}


def _glue_local(loc: Local, sem_zona: bool = False) -> dict:
    base = {"addressCountry": "Brasil", "addressState": loc.estado or "", "addressCity": loc.cidade,
            "addressPointLat": loc.lat, "addressPointLon": loc.lon, "addressLocationId": loc.location_id}
    if loc.tipo == "cidade":
        return {**base, "addressType": "city"}
    if loc.tipo == "zona":
        return {**base, "addressZone": loc.zona_nome, "addressType": "zone"}
    out = {**base, "addressNeighborhood": loc.bairro or loc.nome, "addressType": "neighborhood"}
    if loc.zona_nome and not sem_zona:
        out["addressZone"] = loc.zona_nome
    if sem_zona:
        out.pop("addressLocationId", None)
    return out


def fotos_glue(it: dict, l: dict) -> list:
    out = []
    for m in (it.get("medias") or l.get("medias") or []):
        if not isinstance(m, dict) or (m.get("type") and str(m["type"]).upper() not in ("IMAGE", "PHOTO")):
            continue
        u = str(m.get("url") or "")
        u = u.replace("{action}", "crop").replace("{width}x{height}", "800x600")
        u = u.replace("{width}", "800").replace("{height}", "600").replace("{description}", "foto")
        if u.startswith("http"):
            out.append(u)
    return out


def buscar_glue(http: Http, loc: Local, f: dict, fonte: str, max_paginas: int, pausa: float) -> list[Anuncio]:
    out = _buscar_glue(http, loc, f, fonte, max_paginas, pausa, False)
    if not out and loc.tipo == "bairro":   # alguns bairros só respondem sem a zona
        out = _buscar_glue(http, loc, f, fonte, max_paginas, pausa, True)
    return out


def _buscar_glue(http, loc, f, fonte, max_paginas, pausa, sem_zona) -> list[Anuncio]:
    api, dominio, site = GLUE[fonte]
    headers = {"x-domain": dominio, "Origin": site, "Referer": site + "/", "Accept": "application/json"}
    tamanhos = [30, 24, 20, 15, 10]
    out, offset = [], 0
    for pagina in range(max_paginas):
        params = {"business": "RENTAL", "listingType": "USED", "unitTypes": "APARTMENT",
                  "usageTypes": "RESIDENTIAL", "categoryPage": "RESULT", **_glue_local(loc, sem_zona),
                  "priceMax": int(f["max_preco"]), "usableAreasMin": int(f["area_min"]),
                  "size": tamanhos[0], "from": offset, "page": pagina + 1}
        while True:
            try:
                r = http.req("GET", api, params=params, headers=headers)
                break
            except RuntimeError as ex:
                if "Size is above" in str(ex) and len(tamanhos) > 1:
                    tamanhos.pop(0)
                    params["size"] = tamanhos[0]
                    continue
                raise
        data = r.json()
        busca = data.get("search") or {}
        itens = (busca.get("result") or {}).get("listings") or []
        total = busca.get("totalCount") or 0
        for it in itens:
            a = parse_glue(it, fonte, site, loc)
            if a:
                out.append(a)
        offset += len(itens)
        if not itens or offset >= total:
            break
        time.sleep(pausa)
    return out


def parse_glue(it: dict, fonte: str, site: str, loc: Local) -> Optional[Anuncio]:
    l = it.get("listing") or {}
    p = next((x for x in (l.get("pricingInfos") or []) if x.get("businessType") == "RENTAL"), None)
    if not p:
        return None
    end = l.get("address") or {}
    rua = ", ".join(str(x) for x in (end.get("street"), end.get("streetNumber")) if x)
    href = (it.get("link") or {}).get("href") or ""
    if href.startswith("/"):
        href = site + href
    usos = {str(u).upper() for u in (l.get("usageTypes") or [])}
    if "COMMERCIAL" in usos:
        return None
    if "/imovel/aluguel-" in href:
        if not TIPOS_OK_SLUG.search(href):
            return None
    else:
        tipos = {str(t).upper() for t in (l.get("unitTypes") or [])}
        if tipos and not (tipos & TIPOS_OK_API):
            return None
    iptu_anual = num(p.get("yearlyIptu"))
    return Anuncio(
        fonte=fonte, id=str(l.get("id") or ""), bairro=end.get("neighborhood") or loc.nome,
        endereco=rua, area=num(l.get("usableAreas")) or num(l.get("totalAreas")),
        aluguel=num(p.get("price")), condominio=num(p.get("monthlyCondoFee")),
        iptu=iptu_anual / 12 if iptu_anual else None, quartos=inteiro(l.get("bedrooms")),
        banheiros=inteiro(l.get("bathrooms")), vagas=inteiro(l.get("parkingSpaces")),
        titulo=l.get("title") or "", link=href or site, municipio=end.get("city") or "",
        tipo=" ".join(str(t) for t in (l.get("unitTypes") or []) + (l.get("unitSubTypes") or [])),
        fotos=fotos_glue(it, l), local_id=loc.id,
    )


# ----------------------------------------------------------------------------
# QuintoAndar
# ----------------------------------------------------------------------------
QA_URL = "https://apigw.prod.quintoandar.com.br/house-listing-search/v2/search/list"
QA_CAMPOS = ["id", "rent", "totalCost", "iptuPlusCondominium", "area", "address", "regionName", "city",
             "neighbourhood", "type", "forRent", "bedrooms", "parkingSpaces", "bathrooms", "isFurnished",
             "coverImage", "imageList", "photos"]
QA_IMG = "https://www.quintoandar.com.br/img/med/"


def fotos_qa(s: dict) -> list:
    nomes = []
    for k in ("imageList", "photos"):
        v = s.get(k)
        if isinstance(v, list):
            for x in v:
                if isinstance(x, dict):
                    x = x.get("url") or x.get("name") or x.get("fileName")
                if x:
                    nomes.append(str(x))
    if s.get("coverImage") and not nomes:
        nomes.append(str(s["coverImage"]))
    out = []
    for n in dict.fromkeys(nomes):
        out.append(n if n.startswith("http") else QA_IMG + n.lstrip("/"))
    return out


def buscar_quintoandar(http: Http, loc: Local, f: dict, max_paginas: int, pausa: float) -> list[Anuncio]:
    site = "https://www.quintoandar.com.br"
    headers = {"Content-Type": "application/json", "Accept": "application/json", "Origin": site, "Referer": site + "/"}
    s_, n_, w_, e_ = loc.bbox
    slug_cidade = f"{slug(loc.cidade)}-{loc.uf.lower()}-brasil"
    slug_qa = f"{slug(loc.bairro or loc.nome)}-{slug_cidade}" if loc.tipo == "bairro" else slug_cidade
    out, offset = [], 0
    for pagina in range(max_paginas):
        body = {
            "context": {"mapShowing": True, "listShowing": True, "numPhotos": 12, "isSSR": False},
            "filters": {
                "businessContext": "RENT", "blocklist": [], "selectedHouses": [],
                "location": {"coordinate": {"lat": loc.lat, "lng": loc.lon},
                             "viewport": {"east": e_, "north": n_, "south": s_, "west": w_},
                             "neighborhoods": [], "countryCode": "BR"},
                "priceRange": [], "specialConditions": [], "excludedSpecialConditions": [],
                "houseSpecs": {"area": {"range": {}}, "houseTypes": [], "amenities": [], "installations": [],
                               "bathrooms": {"range": {}}, "bedrooms": {"range": {}},
                               "parkingSpace": {"range": {}}, "suites": {"range": {}}},
                "availability": "ANY", "occupancy": "ANY", "partnerIds": [], "categories": [],
            },
            "sorting": {"criteria": "RELEVANCE", "order": "DESC"},
            "pagination": {"pageSize": 60, "offset": offset},
            "slug": slug_qa, "fields": QA_CAMPOS,
            "locationDescriptions": [{"description": slug_qa}], "topics": [],
        }
        r = http.req("POST", QA_URL, json=body, headers=headers)
        hits_obj = (r.json().get("hits") or {})
        hits = hits_obj.get("hits") or []
        total = hits_obj.get("total")
        total = total.get("value") if isinstance(total, dict) else (total or 0)
        for h in hits:
            a = parse_quintoandar(h.get("_source") or {}, loc)
            if a:
                out.append(a)
        offset += len(hits)
        if not hits or offset >= total:
            break
        time.sleep(pausa)
    return out


def parse_quintoandar(s: dict, loc: Local) -> Optional[Anuncio]:
    if "casa" in norm(s.get("type")) or s.get("forRent") is False:
        return None
    hid = str(s.get("id") or "")
    return Anuncio(
        fonte="quintoandar", id=hid, bairro=s.get("neighbourhood") or s.get("regionName") or loc.nome,
        endereco=s.get("address") or "", area=num(s.get("area")), aluguel=num(s.get("rent")),
        condominio=num(s.get("iptuPlusCondominium")), total_informado=num(s.get("totalCost")),
        quartos=inteiro(s.get("bedrooms")), banheiros=inteiro(s.get("bathrooms")),
        vagas=inteiro(s.get("parkingSpaces")), titulo=s.get("type") or "",
        link=f"https://www.quintoandar.com.br/imovel/{hid}", municipio=s.get("city") or "",
        obs="total do QuintoAndar inclui seguro e taxa de serviço", tipo=s.get("type") or "",
        fotos=fotos_qa(s), local_id=loc.id,
    )


# ----------------------------------------------------------------------------
# OLX (JSON embutido na página de resultados)
# ----------------------------------------------------------------------------
OLX_BASE = "https://www.olx.com.br/imoveis/aluguel/apartamentos/estado-rj/rio-de-janeiro-e-regiao"


def _olx_url(loc: Local) -> str:
    if norm(loc.cidade) != "rio de janeiro" or (loc.tipo != "cidade" and not loc.zona):
        raise RuntimeError("OLX: por enquanto só na cidade do Rio")
    if loc.tipo == "cidade":
        return OLX_BASE
    z = ZONAS[loc.zona]["olx"]
    return f"{OLX_BASE}/{z}" if loc.tipo == "zona" else f"{OLX_BASE}/{z}/{slug(loc.nome)}"


def buscar_olx(http: Http, loc: Local, f: dict, max_paginas: int, pausa: float) -> list[Anuncio]:
    out, base = [], _olx_url(loc)
    for pagina in range(1, max_paginas + 1):
        params = {"pe": int(f["max_preco"])}
        if pagina > 1:
            params["o"] = pagina
        r = http.req("GET", base, params=params, headers={"Accept": "text/html,application/xhtml+xml"})
        ads = extrair_ads_olx(r.text)
        if ads is None:
            raise RuntimeError("página da OLX sem dados (layout mudou ou bloqueio)")
        ads = [a for a in ads if isinstance(a, dict) and a.get("subject")]
        no_local = 0
        for ad in ads:
            a = parse_olx(ad, loc)
            if a:
                out.append(a)
                no_local += loc.tipo != "bairro" or norm(loc.nome) in norm(a.bairro)
        m = re.search(r'"offerCount"\s*:\s*(\d+)', r.text)
        if m and pagina * 50 >= int(m.group(1)):
            break
        if len(ads) < 10 or no_local == 0:
            break
        time.sleep(pausa)
    return out


def extrair_ads_olx(pagina_html: str) -> Optional[list]:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', pagina_html, re.S)
    if m:
        data = json.loads(m.group(1))
        return ((data.get("props") or {}).get("pageProps") or {}).get("ads") or []
    pedacos = re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', pagina_html)
    texto = "".join(json.loads('"' + p + '"') for p in pedacos)
    i = texto.find('"ads":[')
    if i < 0:
        return None
    ads, _ = json.JSONDecoder().raw_decode(texto, i + len('"ads":'))
    return ads


def parse_olx(ad: dict, loc: Local) -> Optional[Anuncio]:
    props = {p["name"]: p.get("value") for p in (ad.get("properties") or []) if isinstance(p, dict) and p.get("name")}
    aluguel = num(ad.get("price") or ad.get("priceValue"))
    iptu = num(props.get("iptu"))
    if iptu and aluguel and iptu > 0.3 * aluguel:
        iptu = iptu / 12  # muita gente informa o IPTU anual
    det = ad.get("locationDetails") or {}
    bairro = det.get("neighbourhood")
    if not bairro and ad.get("location"):
        bairro = str(ad["location"]).split(",")[-1].strip()
    fotos = [i.get("original") or i.get("originalWebp") for i in (ad.get("images") or []) if isinstance(i, dict)]
    return Anuncio(
        fonte="olx", id=str(ad.get("listId") or ad.get("url") or ""), bairro=bairro or loc.nome,
        endereco=det.get("address") or "", area=num(props.get("size")), aluguel=aluguel,
        condominio=num(props.get("condominio")), iptu=iptu, quartos=inteiro(props.get("rooms")),
        banheiros=inteiro(props.get("bathrooms")), vagas=inteiro(props.get("garage_spaces")),
        titulo=ad.get("subject") or "", link=ad.get("url") or "", municipio=det.get("municipality") or "",
        tipo=" ".join(str(props.get(k) or "") for k in ("real_estate_type", "re_types", "category")),
        fotos=[u for u in fotos if u], local_id=loc.id,
    )


FONTES = {
    "zap": lambda h, l, f, mp, pa: buscar_glue(h, l, f, "zap", mp, pa),
    "vivareal": lambda h, l, f, mp, pa: buscar_glue(h, l, f, "vivareal", mp, pa),
    "quintoandar": buscar_quintoandar,
    "olx": buscar_olx,
}


# ----------------------------------------------------------------------------
# Filtro e deduplicação (mesma regra do script original)
# ----------------------------------------------------------------------------
def filtrar(anuncios: list[Anuncio], locais: list[Local], f: dict) -> tuple[list[Anuncio], Counter]:
    por_id = {l.id: l for l in locais}
    # bairros que o ZAP/Viva Real devolveram para cada região: servem para validar o QuintoAndar,
    # que busca por mapa e pode trazer imóveis de fora da região
    bairros_da_regiao = defaultdict(set)
    for a in anuncios:
        l = por_id.get(a.local_id)
        if l and l.tipo == "zona" and a.fonte in ("zap", "vivareal", "olx"):
            bairros_da_regiao[l.id].add(norm(a.bairro))
    ok, desc = [], Counter()
    for a in anuncios:
        nb = norm(a.bairro)

        def bate(loc: Local) -> bool:
            if a.municipio and norm(a.municipio) != norm(loc.cidade):
                return False
            if loc.tipo == "cidade":
                return True
            alvo = norm(loc.bairro or loc.nome)
            if loc.tipo == "bairro":
                return bool(nb) and (alvo in nb or nb in alvo) or (a.local_id == loc.id and a.fonte != "quintoandar")
            # região: o ZAP/Viva Real já devolvem só imóveis dela; o QuintoAndar é conferido pelos bairros
            if a.fonte == "quintoandar":
                return nb in bairros_da_regiao[loc.id]
            return a.local_id == loc.id or nb in bairros_da_regiao[loc.id]

        if not any(bate(x) for x in locais):
            desc["fora dos locais"] += 1
            continue
        if COMPACTOS.search(norm(f"{a.tipo} {a.titulo} {a.link}")):
            desc["kitnet/estúdio/loft"] += 1
            continue
        if a.area is None or a.area < f["area_min"]:
            desc["área"] += 1
            continue
        if f.get("quartos_min") and (a.quartos or 0) < int(f["quartos_min"]):
            desc["quartos"] += 1
            continue
        custo = a.aluguel if f.get("so_aluguel") else a.total
        if custo is None or (a.aluguel or 0) < ALUGUEL_MINIMO:
            desc["sem preço"] += 1
            continue
        if custo > f["max_preco"]:
            desc["acima do preço"] += 1
            continue
        ok.append(a)
    return ok, desc


def mesmo_imovel(a: Anuncio, b: Anuncio) -> bool:
    conds = a.condominio and b.condominio and "quintoandar" not in (a.fonte, b.fonte)
    if conds and abs(a.condominio - b.condominio) > 50:
        return False
    if a.fonte != b.fonte:
        return True
    return norm(a.titulo) == norm(b.titulo) or bool(conds and abs(a.condominio - b.condominio) <= 10)


def deduplicar(anuncios: list[Anuncio]) -> list[Anuncio]:
    por_id = {}
    for a in anuncios:
        por_id.setdefault(a.chave, a)
    grupos: dict[tuple, list[Anuncio]] = defaultdict(list)
    resultado = []
    for a in por_id.values():
        k = (norm(a.bairro), round(a.area or 0), round((a.aluguel or 0) / 10))
        par = next((b for b in grupos[k] if mesmo_imovel(a, b)), None)
        if par:
            par.outras_fontes.append((a.fonte, a.link))
            if par.condominio is None and a.condominio is not None:
                par.condominio, par.iptu = a.condominio, a.iptu
            if not par.fotos and a.fotos:
                par.fotos = a.fotos
        else:
            grupos[k].append(a)
            resultado.append(a)
    return resultado
