"""Tenant-scoped notification delivery history."""

import uuid
from datetime import datetime, timezone

from db.connection import get_db
from utils.auth_utils import require_explicit_user_id


async def add_notification_history(
    user_id: str,
    *,
    title: str,
    body: str,
    status: str,
    error: str = "",
    delivery_method: str = "push",
) -> None:
    user_id = require_explicit_user_id(user_id)
    async with get_db() as db:
        await db.execute(
            """
            INSERT INTO notification_history
                (id, user_id, title, body, delivery_method, status, error, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                user_id,
                title[:200],
                body[:4000],
                delivery_method,
                status,
                error[:300],
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        await db.execute(
            """
            DELETE FROM notification_history
            WHERE user_id = ? AND id NOT IN (
                SELECT id FROM notification_history
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT 100
            )
            """,
            (user_id, user_id),
        )
        await db.commit()


async def get_notification_history(user_id: str, limit: int = 50) -> list[dict]:
    user_id = require_explicit_user_id(user_id)
    async with get_db() as db:
        async with db.execute(
            """
            SELECT id, title, body, delivery_method, status, error, created_at
            FROM notification_history
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ) as cursor:
            return [dict(row) for row in await cursor.fetchall()]
