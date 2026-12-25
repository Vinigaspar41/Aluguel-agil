// Deu Lar · OLX — baixa as páginas de resultados do OLX no navegador da própria pessoa.
// Só aceita endereços de busca de imóveis do OLX (https://www.olx.com.br/imoveis/aluguel/...) vindos
// do content.js rodando no site do Deu Lar; a leitura dos anúncios é feita pelo site.
const PREFIXO = 'https://www.olx.com.br/imoveis/';
const PERMITIDO = /^https:\/\/www\.olx\.com\.br\/imoveis\/aluguel\/[a-z0-9\-\/]+(\?[a-z0-9=&%\-]*)?$/i;
const ORIGEM_OK = (o) => o === 'https://vinigaspar41.github.io' || /^http:\/\/(127\.0\.0\.1|localhost)(:\d{1,5})?$/.test(o || '');

function origemDe(sender) {
  if (sender.origin) return sender.origin;
  try { return new URL(sender.url || '').origin; } catch (e) { return ''; }
}

chrome.runtime.onMessage.addListener((msg, sender, responder) => {
  if (!msg || msg.tipo !== 'olx-pagina') return false;
  if (sender.id !== chrome.runtime.id || !ORIGEM_OK(origemDe(sender))) {
    responder({ ok: false, erro: 'origem não permitida' });
    return false;
  }
  const url = typeof msg.url === 'string' ? msg.url : '';
  if (!url.startsWith(PREFIXO) || !PERMITIDO.test(url)) {
    responder({ ok: false, erro: 'endereço não permitido' });
    return false;
  }
  fetch(url, { credentials: 'include', cache: 'no-store' })
    .then(async (r) => responder({ ok: r.ok, status: r.status, html: r.ok ? await r.text() : '' }))
    .catch((e) => responder({ ok: false, erro: String(e && e.message || e) }));
  return true; // resposta assíncrona
});
