# Deu Lar · aluguel

O Deu Lar reúne num só lugar os apartamentos para alugar anunciados no **ZAP Imóveis**, no **Viva Real** e no
**OLX**, em qualquer cidade do Brasil. A pessoa vê um anúncio por vez, com fotos, endereço e o custo completo do
mês (aluguel + condomínio + IPTU), e decide deslizando: para a direita guarda nos Interessados, para a esquerda
passa. Depois organiza as visitas, dá notas e fecha o aluguel **no portal do anúncio**.

Site: <https://vinigaspar41.github.io/Aluguel-agil/>

> **Protótipo.** Hoje os anúncios são lidos das páginas públicas dos portais. Em produção, os dados viriam por
> acesso oficial dos portais (API ou feed com acordo), e não por leitura das páginas.

O Deu Lar não hospeda anúncios nem intermedeia locações: cada anúncio mostra de qual portal veio e leva a pessoa
para o anúncio original (com `utm_source=deular`), onde acontece o contato com o anunciante.

## Como funciona

1. **Critérios**: a pessoa escolhe cidades, bairros ou regiões (ex.: "Alto, Teresópolis", "Zona Sul, São Paulo"),
   o valor máximo por mês, o tamanho e os quartos.
2. **Busca**: o site pede a busca à API, que consulta ZAP e Viva Real em segundo plano. O site acompanha o
   andamento e recebe só os anúncios novos a cada consulta (`?desde=N`). Com a extensão instalada, o próprio
   navegador busca no OLX e junta o resultado.
3. **Filtro e junção**: preço total do mês, área, quartos, sem kitnet/estúdio/loft e sem repetidos (o mesmo
   imóvel em dois portais vira um anúncio só, com "também no ...").
4. **Descobrir, Lista, Interessados e Recuperar**: decidir um por vez, ver tudo em lista, organizar visitas e
   notas, e trazer de volta um imóvel passado sem querer.

```mermaid
flowchart LR
    N["Navegador<br/>(site Deu Lar)"]
    GP["GitHub Pages<br/>docs/: HTML, CSS, JS"]
    API["API no Render<br/>app.py + portais.py"]
    ZV["ZAP Imóveis<br/>Viva Real"]
    SB["Supabase<br/>contas (opcional)"]
    EXT["Extensão Deu Lar · OLX<br/>(no navegador)"]
    OLX["OLX"]

    N -->|"carrega o site"| GP
    N -->|"POST /api/buscar<br/>GET /api/busca/id?desde=N"| API
    API -->|"consulta os portais"| ZV
    N -->|"login e cópia dos dados"| SB
    N <-->|"postMessage"| EXT
    EXT -->|"busca no OLX"| OLX
```

- **Site** (`docs/`): HTML, CSS e JavaScript puros, sem etapa de build. Os dados da pessoa (critérios,
  interessados, notas) ficam no `localStorage` do navegador.
- **API** (`app.py`, `portais.py`): Python só com a biblioteca padrão mais `requests`/`curl_cffi`. Busca em
  segundo plano, com cache de 2 h, CORS só para as origens do site, limite de pedidos por IP e validação do
  pedido.
- **Contas** (opcional): Supabase guarda uma cópia dos dados de quem cria conta, protegida por RLS
  (`supabase.sql`). A biblioteca `supabase-js` é servida pelo próprio site (`docs/vendor/`); jsdelivr e unpkg
  ficam só como reserva. Se nenhuma carregar, o botão "Entrar" some e o site segue funcionando sem conta.
- **Extensão OLX** (`extensao-olx/`): o OLX bloqueia servidores na nuvem, então a busca no OLX roda no
  navegador da pessoa. A extensão só atua no site do Deu Lar (e em `127.0.0.1`/`localhost` para testes) e só
  baixa endereços de busca de imóveis do OLX.

## Rodar no computador

Requisitos: Python 3.12 ou mais novo.

```bash
pip install -r requirements.txt
python app.py        # site e API em http://localhost:8000
```

No computador o site usa a API do mesmo endereço (veja `docs/config.js`). Por padrão a API consulta ZAP e Viva
Real; `FONTES=zap,vivareal,olx python app.py` liga também o OLX pelo servidor, o que costuma funcionar só em
conexões residenciais.

Para testar a extensão: no Chrome, abra `chrome://extensions`, ligue o "Modo do desenvolvedor", clique em
"Carregar sem compactação" e escolha a pasta `extensao-olx/`.

## Testes

Os testes não usam internet: os portais são trocados por fontes falsas e o navegador de teste bloqueia tudo que
não é do servidor local.

```bash
pip install playwright
python -m playwright install --with-deps chromium

python testes/teste_servidor.py   # API: CORS, limites, validação, buscas com falha, ?desde=
python testes/teste_site.py       # site no Chromium: cartas, lista, detalhes, busca vazia, troca de bairro,
                                  # miniaturas, cores de reserva, extensão OLX com OLX falso
```

Cada script sai com código 1 se algum check falhar. O workflow `.github/workflows/testes.yml` roda os dois a
cada push e pull request e guarda as capturas de tela como artefato.

## Estrutura

```
app.py                  API e servidor do site (rotas no topo do arquivo)
portais.py              busca no ZAP/Viva Real/OLX, filtros e remoção de repetidos
docs/                   o site publicado no GitHub Pages
  index.html            só o HTML
  estilo.css            estilos (tema claro/escuro com light-dark() e cores de reserva)
  app.js                código do site (um bloco { }, sem variáveis globais)
  config.js             endereço da API e chave pública do Supabase
  vendor/               supabase-js servido pelo próprio site (gerado pelo workflow)
  marca/                logo e ícones
extensao-olx/           extensão do Chrome "Deu Lar · OLX"
testes/                 testes automáticos (servidor e site)
supabase.sql            tabela e regras de acesso das contas
render.yaml             configuração do serviço no Render
.github/workflows/
  testes.yml            testes a cada push e pull request
  vendorizar-supabase.yml  baixa o supabase-js, confere o SHA-256 e grava em docs/vendor/
  manter-acordado.yml   acorda a API e mantém o Supabase ativo em horários marcados
```

## Decisões

- **Sem custo de hospedagem**: site no GitHub Pages, API no plano grátis do Render (dorme após 15 min sem uso e
  leva cerca de 1 minuto para acordar; o workflow `manter-acordado.yml` cobre os horários importantes) e contas
  no plano grátis do Supabase.
- **Dados com a pessoa**: tudo fica no navegador; com conta, também no Supabase, acessível só pelo próprio
  usuário. A API não guarda nada de quem usa, só um cache temporário dos anúncios.
- **Sem build**: arquivos estáticos simples, fáceis de revisar e de publicar.
- **Busca de locais**: [Photon](https://photon.komoot.io) com dados do OpenStreetMap (© colaboradores do
  OpenStreetMap), com uma lista própria de bairros como reserva. Com muito tráfego, o ideal é uma instância
  própria do Photon.

## Publicar

- **API**: Render, plano Free (`render.yaml`).
- **Site**: GitHub Pages a partir da pasta `docs/` do branch `main`.
- **Contas (opcional)**: crie um projeto no Supabase, rode `supabase.sql`, desligue "Confirm email" em
  Authentication e coloque a URL e a chave `anon` em `docs/config.js`.
