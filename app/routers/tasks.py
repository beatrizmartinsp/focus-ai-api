from fastapi import APIRouter, HTTPException, Query
from sqlmodel import func, select

from app.db import SessionDep
from app.models import Task, TaskCreate, TaskRead, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", response_model=TaskRead, status_code=201)
def create_task(data: TaskCreate, session: SessionDep):
    # A tarefa nova vai para o fim da fila
    last_order = session.exec(select(func.max(Task.order_id))).one()
    task = Task.model_validate(data, update={"order_id": (last_order or 0) + 1})
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


@router.get("", response_model=list[TaskRead])
def list_tasks(
    session: SessionDep,
    important: bool | None = None,
    done: bool | None = None,
    offset: int = 0,
    limit: int = Query(default=50, le=100),
):
    # A lista sai em ordem de prioridade; os filtros mantêm essa ordem
    query = select(Task).order_by(Task.order_id)
    if important is not None:
        query = query.where(Task.important == important)
    if done is not None:
        query = query.where(Task.done == done)
    return session.exec(query.offset(offset).limit(limit)).all()


@router.get("/{task_id}", response_model=TaskRead)
def get_task(task_id: int, session: SessionDep):
    task = session.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.patch("/{task_id}", response_model=TaskRead)
def update_task(task_id: int, data: TaskUpdate, session: SessionDep):
    task = session.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    changes = data.model_dump(exclude_unset=True)
    new_order = changes.pop("order_id", None)
    task.sqlmodel_update(changes)

    if new_order is not None:
        total = session.exec(select(func.count(Task.id))).one()
        new_order = min(new_order, total)  # nunca maior que o numero de tarefas
        old_order = task.order_id

        if new_order < old_order:
            # Sobe na fila: quem estava no caminho desce uma posicao
            others = session.exec(
                select(Task).where(
                    Task.order_id >= new_order, Task.order_id < old_order
                )
            ).all()
            for other in others:
                other.order_id += 1
                session.add(other)
        elif new_order > old_order:
            # Desce na fila: quem estava no caminho sobe uma posicao
            others = session.exec(
                select(Task).where(
                    Task.order_id > old_order, Task.order_id <= new_order
                )
            ).all()
            for other in others:
                other.order_id -= 1
                session.add(other)

        task.order_id = new_order

    session.add(task)
    session.commit()
    session.refresh(task)
    return task


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: int, session: SessionDep):
    task = session.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    removed_order = task.order_id
    session.delete(task)

    # Fecha o buraco: quem estava depois sobe uma posicao
    others = session.exec(select(Task).where(Task.order_id > removed_order)).all()
    for other in others:
        other.order_id -= 1
        session.add(other)

    session.commit()
