// Deu Lar · OLX — baixa as páginas de resultados do OLX no navegador da própria pessoa.
// Só aceita endereços de busca de imóveis do OLX; a leitura dos anúncios é feita pelo site.
const PERMITIDO = /^https:\/\/www\.olx\.com\.br\/imoveis\/aluguel\/[a-z0-9\-\/]+(\?[a-z0-9=&%\-]*)?$/i;

chrome.runtime.onMessage.addListener((msg, _sender, responder) => {
  if (!msg || msg.tipo !== 'olx-pagina') return false;
  if (!PERMITIDO.test(msg.url || '')) {
    responder({ ok: false, erro: 'endereço não permitido' });
    return false;
  }
  fetch(msg.url, { credentials: 'include', cache: 'no-store' })
    .then(async (r) => responder({ ok: r.ok, status: r.status, html: r.ok ? await r.text() : '' }))
    .catch((e) => responder({ ok: false, erro: String(e && e.message || e) }));
  return true; // resposta assíncrona
});
