-- Contas do Deu Lar (rode uma vez no SQL Editor do Supabase)
create table if not exists public.perfis (
  user_id uuid primary key references auth.users on delete cascade,
  estado jsonb not null default '{}'::jsonb,
  atualizado_em timestamptz not null default now()
);
alter table public.perfis enable row level security;
create policy "ler o proprio perfil" on public.perfis for select to authenticated using (auth.uid() = user_id);
create policy "criar o proprio perfil" on public.perfis for insert to authenticated with check (auth.uid() = user_id);
create policy "atualizar o proprio perfil" on public.perfis for update to authenticated using (auth.uid() = user_id);
grant select, insert, update on public.perfis to authenticated;

-- 25/12/2026: permite que cada pessoa apague os próprios dados (botão "Apagar meus dados")
drop policy if exists "apagar o proprio perfil" on public.perfis;
create policy "apagar o proprio perfil" on public.perfis for delete to authenticated using (auth.uid() = user_id);
grant delete on public.perfis to authenticated;
