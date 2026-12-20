import httpx
from utils.auth_utils import require_explicit_user_id
from utils.logger import get_logger
from typing import Optional, Literal
from utils.auth_utils import require_config_value

logger = get_logger("notification_service")

class NotificationService:
    """
    A service to handle outgoing notifications with rich features.
    Currently supports Bark (iOS).
    """
    
    @staticmethod
    async def send_bark_notification(
        body: str,
        title: Optional[str] = None,
        subtitle: Optional[str] = None,
        level: Literal["active", "timeSensitive", "passive", "critical"] = "active",
        sound: Optional[str] = None,
        icon: Optional[str] = None,
        group: Optional[str] = None,
        url: Optional[str] = None,
        is_archive: bool = True,
        copy_text: Optional[str] = None,
        badge: Optional[int] = None,
        bark_url: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> bool:
        """
        Sends a rich notification via Bark.

        Args:
            bark_url: The authenticated user's Bark device URL.
        """
        target_url = require_config_value("user Bark URL", bark_url)

        # Construct the payload
        payload = {
            "body": body,
            "title": title,
            "subtitle": subtitle,
            "level": level,
            "sound": sound,
            "icon": icon,
            "group": group,
            "url": url,
            "isArchive": 1 if is_archive else 0,
            "copy": copy_text,
            "badge": badge
        }

        # Clean up None values
        payload = {k: v for k, v in payload.items() if v is not None}

        if user_id:
            user_id = require_explicit_user_id(user_id)
        logger.info("[Bark] Sending notification for an authenticated user")

        async def record(status: str, error: str = "") -> None:
            if not user_id:
                return
            try:
                from db.notifications import add_notification_history

                await add_notification_history(
                    user_id,
                    title=title or "OpenAlfred 通知",
                    body=body,
                    status=status,
                    error=error,
                )
            except Exception:
                logger.exception("Could not record Bark delivery history")

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(target_url, json=payload, timeout=10.0)

            if response.status_code == 200:
                logger.info(f"[Bark] SUCCESS: Notification '{title or body[:20]}' sent.")
                await record("sent")
                return True
            else:
                logger.error(f"[Bark] ERROR: HTTP {response.status_code}")
                await record("failed", f"Bark 服务返回 HTTP {response.status_code}")
                return False
        except Exception as e:
            logger.error("[Bark] EXCEPTION: notification request failed (%s)", type(e).__name__)
            await record("failed", "Bark 服务暂时不可用")
            return False

    @classmethod
    async def send_todo_reminder(cls, todo: dict, bark_url: Optional[str] = None, user_id: Optional[str] = None):
        """Send a rich notification specifically for a Todo item."""
        title = f"🎯 任务提醒: {todo.get('title')}"
        body = todo.get('description') or "是时候开始这项任务了！"

        icon = "https://cdn-icons-png.flaticon.com/512/4697/4697260.png"
        group = "OpenAlfred-Todos"
        level = "timeSensitive"
        url = "http://localhost:3000"

        return await cls.send_bark_notification(
            body=body,
            title=title,
            icon=icon,
            group=group,
            level=level,
            url=url,
            sound="birdsong",
            bark_url=bark_url,
            user_id=user_id,
        )

notification_service = NotificationService()
