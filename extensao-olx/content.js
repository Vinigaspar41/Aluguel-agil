// Ponte entre a página do Deu Lar e a extensão.
// Só funciona no site do Deu Lar (e em 127.0.0.1/localhost, para testes) e só repassa pedidos
// no formato esperado: { deular: 'olx-pedido', id: número, url: busca de imóveis do OLX }.
const VERSAO = chrome.runtime.getManifest().version;
const ORIGEM_OK = (o) => o === 'https://vinigaspar41.github.io' || /^http:\/\/(127\.0\.0\.1|localhost)(:\d{1,5})?$/.test(o);
const URL_OK = (u) => typeof u === 'string' && u.length <= 500 && u.startsWith('https://www.olx.com.br/imoveis/');

function avisar() {
  if (!document.documentElement) return false;
  document.documentElement.dataset.deularOlx = VERSAO;
  window.postMessage({ deular: 'olx-pronta', versao: VERSAO }, location.origin);
  return true;
}

if (ORIGEM_OK(window.location.origin)) {
  window.addEventListener('message', (e) => {
    // só a própria página (mesma janela e mesma origem); iframes e outras abas ficam de fora
    if (e.source !== window || e.origin !== window.location.origin) return;
    const d = e.data;
    if (!d || typeof d !== 'object' || d.deular !== 'olx-pedido') return;
    if (!Number.isSafeInteger(d.id) || d.id < 0 || !URL_OK(d.url)) return;
    const { id, url } = d;
    chrome.runtime.sendMessage({ tipo: 'olx-pagina', url }, (resp) => {
      const r = resp || { ok: false, erro: (chrome.runtime.lastError || {}).message || 'sem resposta' };
      window.postMessage({ deular: 'olx-resposta', id, ok: !!r.ok, status: r.status, erro: r.erro, html: r.html },
        window.location.origin);
    });
  });

  avisar();
  document.addEventListener('DOMContentLoaded', avisar, { once: true });
}
