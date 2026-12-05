"""Assistente IA (Claude via OpenRouter) que conversa com o utilizador e consulta
tarefas e clima.

O loop de ferramentas corre aqui: o modelo pede uma ferramenta (tool_calls), a API
executa-a contra a base de dados / OpenWeather e devolve o resultado (role "tool"),
até o modelo responder com texto final.
"""

import json
from typing import Any

import httpx
from fastapi import HTTPException
from sqlmodel import Session, select

from app.config import settings
from app.models import Task
from app.routers.weather import weather_by_city, weather_by_coords

MAX_TOOL_ROUNDS = 8
MAX_TOKENS = 16000

SYSTEM_PROMPT = """You are the assistant for Focus AI, a productivity app.
You help the user plan their day: you look up their tasks and the weather, and give \
practical suggestions (for example, which tasks to do first, or whether the weather is \
good for tasks outside the house).

- Use the tools to get real data; never make up tasks or weather values.
- For the weather you need a city or coordinates; if the user hasn't given one, ask.
- You can only look up tasks, not create, change or delete them. If asked to, explain \
that this can be done in the app.
- Reply in the user's language, briefly and directly."""


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False,
            },
        },
    }


TOOLS: list[dict[str, Any]] = [
    _fn(
        "list_tasks",
        "Lista as tarefas do utilizador pela ordem definida na app (order_id, 1 = primeira), "
        "com id, título, descrição, estado (done), se é importante (important) e data de "
        "criação. Usa para responder a perguntas sobre o que há para fazer.",
        {
            "status": {
                "type": "string",
                "enum": ["all", "pending", "done"],
                "description": "Filtrar por estado: todas, só pendentes ou só concluídas.",
            }
        },
        ["status"],
    ),
    _fn(
        "get_task",
        "Obtém os detalhes de uma tarefa pelo id.",
        {"task_id": {"type": "integer"}},
        ["task_id"],
    ),
    _fn(
        "get_weather",
        "Clima atual de uma cidade (temperatura em °C, sensação térmica, humidade, "
        "descrição, vento em m/s). Ex.: 'São Paulo', 'Lisboa'.",
        {"city": {"type": "string", "description": "Nome da cidade."}},
        ["city"],
    ),
    _fn(
        "get_weather_by_coords",
        "Clima atual numas coordenadas (latitude/longitude).",
        {"lat": {"type": "number"}, "lon": {"type": "number"}},
        ["lat", "lon"],
    ),
]


# ---------- Ferramentas ----------

def _task_to_dict(task: Task) -> dict[str, Any]:
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "done": task.done,
        "important": task.important,
        "order_id": task.order_id,
        "created_at": task.created_at.isoformat(),
    }


async def _run_tool(name: str, args: dict[str, Any], db: Session) -> str:
    """Executa uma ferramenta e devolve o resultado em texto (os erros também,
    para o modelo poder explicá-los ao utilizador)."""
    try:
        if name == "list_tasks":
            query = select(Task).order_by(Task.order_id)
            status = args.get("status", "all")
            if status == "pending":
                query = query.where(Task.done == False)  # noqa: E712
            elif status == "done":
                query = query.where(Task.done == True)  # noqa: E712
            tasks = db.exec(query.limit(100)).all()
            return json.dumps([_task_to_dict(t) for t in tasks], ensure_ascii=False)

        if name == "get_task":
            task = db.get(Task, int(args["task_id"]))
            if not task:
                return f"Erro: tarefa {args['task_id']} não encontrada."
            return json.dumps(_task_to_dict(task), ensure_ascii=False)

        if name == "get_weather":
            weather = await weather_by_city(city=str(args["city"]))
            return weather.model_dump_json()

        if name == "get_weather_by_coords":
            weather = await weather_by_coords(lat=float(args["lat"]), lon=float(args["lon"]))
            return weather.model_dump_json()

        return f"Erro: ferramenta desconhecida: {name}"
    except HTTPException as e:
        return f"Erro: {e.detail}"
    except (KeyError, TypeError, ValueError) as e:
        return f"Erro: argumentos inválidos para {name}: {e}"


# ---------- Loop de conversa ----------

def text_of(message: dict[str, Any]) -> str:
    """Texto visível de uma mensagem (vazio para resultados de ferramentas)."""
    if message.get("role") not in ("user", "assistant"):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "\n".join(p.get("text", "") for p in content if p.get("type") == "text").strip()
    return ""


async def _complete(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Um pedido ao OpenRouter. Devolve a mensagem do assistente."""
    if not settings.openrouter_api_key:
        raise HTTPException(status_code=500, detail="OPENROUTER_API_KEY não configurada")

    payload = {
        "model": settings.openrouter_model,
        "max_tokens": MAX_TOKENS,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *messages],
        "tools": TOOLS,
        "reasoning": {"effort": settings.ai_reasoning_effort},
    }
    headers = {"Authorization": f"Bearer {settings.openrouter_api_key}", "X-Title": "Focus AI"}

    try:
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                f"{settings.openrouter_api_url}/chat/completions", json=payload, headers=headers
            )
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="Falha ao contatar o serviço de IA")

    if resp.status_code == 401:
        raise HTTPException(status_code=500, detail="OPENROUTER_API_KEY inválida")
    if resp.status_code == 402:
        raise HTTPException(status_code=502, detail="Sem créditos no OpenRouter")
    if resp.status_code == 429:
        raise HTTPException(status_code=429, detail="Assistente ocupado, tenta novamente daqui a pouco")
    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Erro no serviço de IA ({resp.status_code})")

    data = resp.json()
    if "error" in data or not data.get("choices"):
        raise HTTPException(status_code=502, detail="Erro no serviço de IA")

    msg = data["choices"][0]["message"]
    # Só os campos que reenviamos no pedido seguinte
    # (reasoning_details preserva o raciocínio do modelo entre chamadas).
    keep: dict[str, Any] = {"role": "assistant", "content": msg.get("content") or ""}
    for field in ("tool_calls", "reasoning_details"):
        if msg.get(field):
            keep[field] = msg[field]
    return keep


async def run_turn(
    history: list[dict[str, Any]], user_text: str, db: Session
) -> list[dict[str, Any]]:
    """Corre um turno do utilizador e devolve as mensagens novas a guardar
    (a do utilizador, as do assistente e os resultados das ferramentas)."""
    new_messages: list[dict[str, Any]] = [{"role": "user", "content": user_text}]

    for _ in range(MAX_TOOL_ROUNDS):
        assistant = await _complete(history + new_messages)
        new_messages.append(assistant)

        tool_calls = assistant.get("tool_calls")
        if not tool_calls:
            return new_messages

        for call in tool_calls:
            fn = call.get("function", {})
            try:
                args = json.loads(fn.get("arguments") or "{}")
                output = await _run_tool(fn.get("name", ""), args, db)
            except json.JSONDecodeError:
                output = "Erro: argumentos em JSON inválido."
            new_messages.append({"role": "tool", "tool_call_id": call["id"], "content": output})

    # Demasiadas voltas de ferramentas: fecha o turno com uma resposta visível.
    new_messages.append({
        "role": "assistant",
        "content": "Desculpa, não consegui concluir esta consulta. Podes reformular?",
    })
    return new_messages
