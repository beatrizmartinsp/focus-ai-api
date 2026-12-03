from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class TaskBase(SQLModel):
    title: str = Field(max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    done: bool = False
    important: bool = False


class Task(TaskBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    order_id: int = Field(default=0, index=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
   

class TaskCreate(TaskBase):
    pass


class TaskUpdate(SQLModel):
    title: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    done: bool | None = None
    important: bool | None = None
    order_id: int | None = Field(default=None, ge=1)


class TaskRead(TaskBase):
    id: int
    created_at: datetime
    order_id: int
