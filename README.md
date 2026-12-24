# Deu Lar · aluguel

Encontre apartamento para alugar em **qualquer cidade do Brasil** **deslizando**, como no Tinder: os anúncios do
**ZAP Imóveis, Viva Real e OLX** aparecem um a um, com fotos, endereço e o custo
completo do mês (aluguel + condomínio + IPTU). Curtiu? Vai para os seus Interessados. Depois é só marcar a visita,
dar notas e fechar **no portal do anúncio**.

> O Deu Lar não hospeda anúncios: cada carta mostra de qual portal ela veio e leva o
> interessado direto para o anúncio original, onde acontece o contato com o anunciante.

## Como funciona

1. **Critérios**: busque qualquer cidade, bairro ou região do Brasil (ex.: "Alto, Teresópolis", "Zona Sul, São Paulo").
   O site sugere bairros vizinhos, a região e a cidade inteira. Depois, o valor máximo por mês, o tamanho e os quartos.
2. **Navegar**: arraste para a direita (tenho interesse) ou para a esquerda (passo). Toque na foto para ver as outras.
3. **Interessados**: os imóveis que você marcou, com data de visita e nota, ordenados pela nota e pela visita mais próxima.
4. **Recuperar**: traga de volta um imóvel que você passou sem querer.

O buscador junta os portais, filtra pelo preço total do mês, tira kitnets/estúdios/lofts e remove
anúncios repetidos em mais de um site.

## Locais

A busca de locais usa o [Photon](https://photon.komoot.io) com dados do OpenStreetMap (© colaboradores do OpenStreetMap).
Para uso comercial com muito tráfego, o ideal é hospedar uma instância própria do Photon.

## Estrutura

- `app.py`: servidor (busca nos portais em segundo plano e serve o site)
- `portais.py`: busca, filtros e deduplicação
- `docs/`: o site (HTML, CSS e JS puros)
- `extensao-olx/`: extensão do Chrome "Deu Lar · OLX". O OLX bloqueia servidores na nuvem, então a busca
  no OLX roda no navegador da própria pessoa: com a extensão instalada, o site passa a trazer os anúncios do OLX.
- `supabase.sql`: tabela das contas de usuário (opcional)

## Rodar no seu computador

```bash
pip install -r requirements.txt
python app.py        # abre em http://localhost:8000
```

## Publicar de graça

- **Servidor**: Render, plano Free (`render.yaml` já está pronto). Dorme após 15 min sem uso e leva
  cerca de 1 minuto para acordar.
- **Contas (opcional)**: Supabase, plano Free. Crie o projeto, rode `supabase.sql`, desligue
  "Confirm email" em Authentication e coloque a URL e a chave `anon` em `docs/config.js`.
