"""Migração única: adiciona `important` e `order_id` à tabela `task` já existente.

`SQLModel.metadata.create_all` só cria tabelas novas — não acrescenta colunas a
tabelas que já existem. Corre isto uma vez em cada base de dados criada antes
desta alteração:

    python -m scripts.migrate_task_order

É idempotente: pode ser corrido várias vezes sem problema.
"""
from sqlalchemy import inspect, text

from app.db import engine


def main() -> None:
    columns = {c["name"] for c in inspect(engine).get_columns("task")}

    with engine.begin() as conn:
        if "important" not in columns:
            conn.execute(text("ALTER TABLE task ADD COLUMN important BOOL NOT NULL DEFAULT 0"))
            print("+ coluna important")
        if "order_id" not in columns:
            conn.execute(text("ALTER TABLE task ADD COLUMN order_id INT NOT NULL DEFAULT 0"))
            conn.execute(text("CREATE INDEX ix_task_order_id ON task (order_id)"))
            print("+ coluna order_id")

        # Renumera 1..N (pela ordem atual, depois data de criação) para não haver
        # tarefas com order_id 0 nem repetidos — a reordenação assume posições contínuas.
        conn.execute(text("SET @pos := 0"))
        n = conn.execute(text(
            "UPDATE task SET order_id = (@pos := @pos + 1) "
            "ORDER BY order_id = 0, order_id, created_at, id"
        )).rowcount
        print(f"order_id renumerado em {n} tarefas")


if __name__ == "__main__":
    main()
