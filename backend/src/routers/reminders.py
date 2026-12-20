from typing import Optional, Literal
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core.database import (
    get_all_reminders,
    add_reminder,
    update_reminder as db_update_reminder,
    delete_reminder as db_delete_reminder,
)
from routers.auth import get_current_user

router = APIRouter(prefix="/api/reminders", tags=["reminders"])

class ReminderUpdateRequest(BaseModel):
    scheduled_at: Optional[str] = None
    title: Optional[str] = None
    body: Optional[str] = None
    subtitle: Optional[str] = None
    level: Optional[Literal["active", "timeSensitive", "passive", "critical"]] = None
    sound: Optional[str] = None
    delivery_method: Optional[Literal["push", "call"]] = None


class ReminderCreateRequest(BaseModel):
    title: str
    body: str
    scheduled_at: str
    subtitle: str = ""
    level: Literal["active", "timeSensitive", "passive", "critical"] = "active"
    sound: str = "birdsong"
    delivery_method: Literal["push", "call"] = "push"


@router.post('', status_code=201)
async def create_reminder_api(req: ReminderCreateRequest, user: dict = Depends(get_current_user)):
    from utils.time_utils import localize_to_utc
    from datetime import datetime, timezone
    try:
        scheduled = localize_to_utc(req.scheduled_at)
        if datetime.fromisoformat(scheduled) <= datetime.now(timezone.utc):
            raise ValueError('提醒时间应在未来')
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not req.body.strip():
        raise HTTPException(400, '提醒内容不能为空')
    reminder_id = str(uuid4())
    await add_reminder(
        reminder_id,
        req.body.strip(),
        scheduled,
        user_id=user["id"],
        title=req.title.strip(),
        subtitle=req.subtitle.strip(),
        level=req.level,
        sound=req.sound.strip() or None,
        delivery_method=req.delivery_method,
    )
    return {'id': reminder_id, 'status': 'created'}


@router.get("")
async def get_reminders(user: dict = Depends(get_current_user)):
    """Get all reminders for the current user."""
    reminders = await get_all_reminders(user_id=user["id"])
    return reminders


@router.patch("/{reminder_id}")
async def update_reminder_api(
    reminder_id: str,
    req: ReminderUpdateRequest,
    user: dict = Depends(get_current_user),
):
    """Update a reminder by ID."""
    updated = await db_update_reminder(
        id=reminder_id,
        user_id=user["id"],
        scheduled_at=req.scheduled_at,
        title=req.title,
        body=req.body,
        subtitle=req.subtitle,
        level=req.level,
        sound=req.sound,
        delivery_method=req.delivery_method,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return {"status": "updated"}


@router.delete("/{reminder_id}")
async def delete_reminder_api(
    reminder_id: str,
    user: dict = Depends(get_current_user),
):
    """Delete a reminder by ID."""
    deleted = await db_delete_reminder(reminder_id, user_id=user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return {"status": "deleted"}
