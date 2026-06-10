# Supabase Clone — VPS self-hosted → CLI local

Script Python para clonar um Supabase **self-hosted em produção** (VPS) para o ambiente de desenvolvimento local usando o **Supabase CLI**.

## O que ele faz

1. **Dump do banco de dados** da VPS via `supabase db dump --db-url`.
2. **Reinicia** o `supabase start` local e **restaura** o dump via `psql`.
3. **Sincroniza Storage**: recria buckets e copia arquivos do prod para o local usando `supabase-py`.
4. Exibe um resumo colorido no terminal com `rich`.

> ⚠️ **Atenção**: este script é **read-only** em relação à VPS. Ele nunca modifica a produção. No entanto, ele **destroi e recria** o banco local e pode sobrescrever Storage local.

---

## Pré-requisitos

- [Supabase CLI](https://supabase.com/docs/guides/cli/getting-started) instalada
- `psql` (cliente PostgreSQL) instalado
- Docker rodando
- Python 3.10+

---

## Instalação

```bash
# Clone este repositório (ou copie os arquivos)
cd supabase-clone

# Crie um ambiente virtual (recomendado)
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Instale as dependências
pip install -r requirements.txt
```

---

## Configuração

Copie o exemplo e edite com seus dados:

```bash
cp .env.example .env
```

### Variáveis principais

```env
# Origem: VPS self-hosted
PROD_SUPABASE_DB_URL=postgresql://postgres:SENHA@IP_DA_VPS:5432/postgres
PROD_SUPABASE_URL=http://IP_DA_VPS:8000
PROD_SUPABASE_SERVICE_ROLE_KEY=eyJ...
PROD_PGSSLMODE=disable              # use 'require' se tiver TLS válido

# Destino: Supabase CLI local
LOCAL_SUPABASE_URL=http://127.0.0.1:54321
LOCAL_SUPABASE_SERVICE_ROLE_KEY=eyJ...
```

> Dica: se o Postgres da VPS não expõe TLS, use `PROD_PGSSLMODE=disable`. A CLI do Supabase (≥ 2.40.4) ignora `sslmode` na URL, então essa variável de ambiente é necessária.

---

## Uso

### Clone completo (banco + storage)

```bash
python clone_supabase.py
```

### Apenas banco de dados

```bash
python clone_supabase.py --skip-storage
```

### Apenas Storage

```bash
python clone_supabase.py --skip-db
```

### Simulação (não executa nada)

```bash
python clone_supabase.py --dry-run
```

### Sem confirmações interativas

```bash
python clone_supabase.py --force
```

---

## Estrutura

```
supabase-clone/
├── clone_supabase.py       # Entry-point
├── core/
│   ├── config.py           # Configurações via .env
│   ├── deps.py             # Validação de dependências
│   ├── db.py               # Dump/restore do Postgres
│   ├── storage.py          # Sincronização de Storage
│   └── reporting.py        # Logs e relatórios
├── .env.example            # Template de configuração
├── requirements.txt        # Dependências Python
└── README.md               # Este arquivo
```

---

## Troubleshooting

### `supabase db dump` falha com erro de SSL

Defina no `.env`:

```env
PROD_PGSSLMODE=disable
```

### Restore falha por conflito de roles/schemas

O dump de uma instância self-hosted pode conter roles e schemas que já existem no local. O script tenta restaurar com `ON_ERROR_STOP=1`. Se houver conflitos menores, você pode:

1. Editar manualmente `tmp/prod_dump.sql` e comentar/adjustar as linhas problemáticas.
2. Ou mudar para `ON_ERROR_STOP=0` no `core/db.py` (aceita erros e continua).

### Storage muito grande

Para bases com centenas de GB em Storage, a sincronização via API pode ser lenta. Nesse caso, prefira acesso direto ao S3/MinIO (usando `aws s3 sync` ou `mc mirror`) e adapte o `core/storage.py`.

### Auth não funciona após o clone

Usuários do `auth.users` vêm no dump, mas os **secrets JWT** do ambiente local são diferentes dos da VPS. Para testar login localmente, você precisa:

- Usar as mesmas chaves JWT no `config.toml` do Supabase CLI local, ou
- Criar usuários de teste separados no ambiente local.

Configurações de provedores OAuth (Google, GitHub etc.) também precisam ser replicadas manualmente no `.env` / `docker-compose` do local.

---

## Licença

MIT — use por sua conta e risco. Sempre valide backups antes de rodar em produção.
