// Configuração do Deu Lar. (O endereço do servidor ainda usa o nome antigo do serviço no Render.)
// API: endereço do servidor de busca (Render). No próprio Render o site usa o mesmo endereço.
// SUPABASE_*: contas de usuário (grátis em supabase.com). Vazio = o site funciona sem conta,
// guardando tudo só no navegador.
window.AA_CONFIG = {
  API: location.hostname.endsWith("onrender.com") || ["localhost","127.0.0.1"].includes(location.hostname) ? "" : "https://aluguel-agil.onrender.com",
  SUPABASE_URL: "https://pwdsujmgbueniuianclb.supabase.co",
  // chave pública (anon): feita para ficar no navegador; os dados são protegidos pelas regras RLS em supabase.sql
  SUPABASE_ANON_KEY: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InB3ZHN1am1nYnVlbml1aWFuY2xiIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTcwMjY0MDgsImV4cCI6MjExMjYwMjQwOH0.CjhfeS5NtYhYuFnuh9iUbymvOj1qNTyOWj9LLuLjGTs"
};
