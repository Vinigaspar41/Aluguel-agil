-- Contas do Aluguel Ágil (rode uma vez no SQL Editor do Supabase)
create table if not exists public.perfis (
  user_id uuid primary key references auth.users on delete cascade,
  estado jsonb not null default '{}'::jsonb,
  atualizado_em timestamptz not null default now()
);
alter table public.perfis enable row level security;
create policy "ler o próprio perfil" on public.perfis for select using (auth.uid() = user_id);
create policy "criar o próprio perfil" on public.perfis for insert with check (auth.uid() = user_id);
create policy "atualizar o próprio perfil" on public.perfis for update using (auth.uid() = user_id);
