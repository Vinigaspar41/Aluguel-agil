// Configuração do Aluguel Ágil.
// API: endereço do servidor de busca (Render). No próprio Render o site usa o mesmo endereço.
// SUPABASE_*: contas de usuário (grátis em supabase.com). Vazio = o site funciona sem conta,
// guardando tudo só no navegador.
window.AA_CONFIG = {
  API: location.hostname.endsWith("onrender.com") || location.hostname === "localhost" ? "" : "https://aluguel-agil.onrender.com",
  SUPABASE_URL: "",
  SUPABASE_ANON_KEY: ""
};
