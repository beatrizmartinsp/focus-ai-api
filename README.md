# Focus AI API

FastAPI + MySQL + SQLModel.

## Arrancar

```bash
# 1. MySQL
docker compose up -d

# 2. Ambiente Python
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Configuração
cp .env.example .env   # ajusta se necessário

# 4. API
fastapi dev app/main.py
```

Docs interativas: http://localhost:8000/docs

## Assistente IA (chat)

Assistente com Claude (via OpenRouter) que conversa com o utilizador e consulta as tarefas e o clima.
Precisa de `OPENROUTER_API_KEY` no `.env` (e `OPENWEATHER_API_KEY` para o clima).

| Método | Rota | O quê |
|---|---|---|
| POST | `/chat/sessions` | Cria uma sessão (`{"title": "opcional"}`) |
| GET | `/chat/sessions` | Lista sessões |
| GET | `/chat/sessions/{id}/messages` | Histórico visível da sessão |
| POST | `/chat/sessions/{id}/messages` | Envia `{"content": "..."}` e devolve `{"reply": "..."}` |
| DELETE | `/chat/sessions/{id}` | Apaga a sessão |

O histórico completo (incluindo chamadas a ferramentas) fica nas tabelas `chat_session` / `chat_message`.
O assistente só **lê** tarefas; ferramentas em `app/services/assistant.py`.

## Estrutura

```
app/
  main.py         # app FastAPI + lifespan (cria tabelas)
  config.py       # settings via .env
  db.py           # engine + sessão (SessionDep)
  models/         # modelos SQLModel (tabela + schemas)
  routers/        # endpoints
```

## Adicionar um novo modelo

1. Cria `app/models/<nome>.py` com uma classe `table=True`.
2. Importa-o em `app/models/__init__.py` (para o `create_all` o detetar).
3. Cria o router em `app/routers/` e regista-o em `app/main.py`.

> As tabelas são criadas automaticamente no arranque. Para alterar tabelas já existentes, adiciona o Alembic para gerir migrações.
>
> **Base de dados criada antes de `important`/`order_id` nas tarefas?** Corre uma vez:
> `python -m scripts.migrate_task_order`
