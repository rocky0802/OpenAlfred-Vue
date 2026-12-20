from typing import Optional, Literal
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from utils.time_utils import localize_to_utc

from core.database import (
    get_all_todos,
    add_todo,
    update_todo as db_update_todo,
    delete_todo as db_delete_todo,
)
from routers.auth import get_current_user

router = APIRouter(prefix="/api/todos", tags=["todos"])

class TodoUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    emoji: Optional[str] = None
    status: Optional[Literal['pending', 'completed']] = None
    notes: Optional[str] = None
    expected_completion_at: Optional[str] = None
    scheduled_start_at: Optional[str] = None

    @field_validator("expected_completion_at", "scheduled_start_at")
    @classmethod
    def validate_time(cls, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return value
        return localize_to_utc(value)


@router.get("")
async def get_todos(user: dict = Depends(get_current_user)):
    """Get all todos for the current user."""
    todos = await get_all_todos(user_id=user["id"])
    return todos


class TodoCreateRequest(TodoUpdateRequest):
    title: str


@router.post('', status_code=201)
async def create_todo_api(req: TodoCreateRequest, user: dict = Depends(get_current_user)):
    if not req.title.strip():
        raise HTTPException(400, '任务名称不能为空')
    task_id = str(uuid4())
    await add_todo(task_id, req.title.strip(), user_id=user['id'], description=req.description or '', notes=req.notes or '', expected_completion_at=req.expected_completion_at, scheduled_start_at=req.scheduled_start_at)
    return {'id': task_id, 'status': 'created'}


@router.patch("/{todo_id}")
async def update_todo_api(
    todo_id: str,
    req: TodoUpdateRequest,
    user: dict = Depends(get_current_user),
):
    """Update a todo by ID."""
    updated = await db_update_todo(
        id=todo_id,
        user_id=user["id"],
        title=req.title,
        description=req.description,
        emoji=req.emoji,
        status=req.status,
        notes=req.notes,
        expected_completion_at=req.expected_completion_at,
        scheduled_start_at=req.scheduled_start_at,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Todo not found")
    return {"status": "updated"}


@router.delete("/{todo_id}")
async def delete_todo_api(
    todo_id: str,
    user: dict = Depends(get_current_user),
):
    """Delete a todo by ID."""
    deleted = await db_delete_todo(todo_id, user_id=user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Todo not found")
    return {"status": "deleted"}
