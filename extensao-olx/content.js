// Ponte entre a página do Deu Lar e a extensão.
const VERSAO = chrome.runtime.getManifest().version;

function avisar() {
  if (!document.documentElement) return false;
  document.documentElement.dataset.deularOlx = VERSAO;
  window.postMessage({ deular: 'olx-pronta', versao: VERSAO }, location.origin);
  return true;
}

window.addEventListener('message', (e) => {
  if (e.source !== window || !e.data || e.data.deular !== 'olx-pedido') return;
  const { id, url } = e.data;
  chrome.runtime.sendMessage({ tipo: 'olx-pagina', url }, (resp) => {
    const r = resp || { ok: false, erro: (chrome.runtime.lastError || {}).message || 'sem resposta' };
    window.postMessage({ deular: 'olx-resposta', id, ...r }, location.origin);
  });
});

avisar();
document.addEventListener('DOMContentLoaded', avisar, { once: true });
