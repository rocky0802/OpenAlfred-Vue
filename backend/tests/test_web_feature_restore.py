"""Regression tests for the reconnected web assistant workflows."""

import base64
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import FastAPI
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from db import connection  # noqa: E402
from db.notifications import add_notification_history, get_notification_history  # noqa: E402
from db.reminder import get_all_reminders  # noqa: E402
from routers.auth import get_current_user  # noqa: E402
from routers.reminders import router as reminders_router  # noqa: E402
from routers.threads import ChatRequest  # noqa: E402


class TestChatImageRequest(unittest.TestCase):
    def test_accepts_small_supported_image(self):
        data = base64.b64encode(b"image-bytes").decode("ascii")
        request = ChatRequest(
            message="这是什么？",
            model_selection="gpt-cloud",
            images=[f"data:image/png;base64,{data}"],
        )

        self.assertEqual(len(request.images), 1)

    def test_rejects_unsupported_image_and_oversized_image(self):
        with self.assertRaises(ValidationError):
            ChatRequest(
                message="看一下",
                model_selection="gpt-cloud",
                images=["data:image/gif;base64,YQ=="],
            )

        large_data = base64.b64encode(b"x" * (8 * 1024 * 1024 + 1)).decode("ascii")
        with self.assertRaises(ValidationError):
            ChatRequest(
                message="看一下",
                model_selection="gpt-cloud",
                images=[f"data:image/jpeg;base64,{large_data}"],
            )


class TestReminderDeliverySettings(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_patch = patch.object(
            connection,
            "DATABASE_PATH",
            str(Path(self.temporary_directory.name) / "assistant.db"),
        )
        self.database_patch.start()
        await connection.init_db()
        self.app = FastAPI()
        self.app.include_router(reminders_router)
        self.app.dependency_overrides[get_current_user] = lambda: {"id": "user-a"}

    async def asyncTearDown(self):
        self.database_patch.stop()
        self.temporary_directory.cleanup()

    async def test_reminder_form_options_reach_persistent_reminder(self):
        with patch("db.reminder.event_bus.publish", new_callable=AsyncMock), patch(
            "db.reminder.event_bus.schedule", new_callable=AsyncMock
        ):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app), base_url="http://test"
            ) as client:
                response = await client.post(
                    "/api/reminders",
                    json={
                        "title": "复习提醒",
                        "body": "开始复习",
                        "scheduled_at": "2035-01-01T10:00:00+08:00",
                        "subtitle": "课程设计",
                        "level": "timeSensitive",
                        "sound": "birdsong",
                        "delivery_method": "call",
                    },
                )

        self.assertEqual(response.status_code, 201)
        reminders = await get_all_reminders(user_id="user-a")
        self.assertEqual(reminders[0]["subtitle"], "课程设计")
        self.assertEqual(reminders[0]["level"], "timeSensitive")
        self.assertEqual(reminders[0]["sound"], "birdsong")
        self.assertEqual(reminders[0]["delivery_method"], "call")


class TestNotificationHistory(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_patch = patch.object(
            connection,
            "DATABASE_PATH",
            str(Path(self.temporary_directory.name) / "assistant.db"),
        )
        self.database_patch.start()
        await connection.init_db()

    async def asyncTearDown(self):
        self.database_patch.stop()
        self.temporary_directory.cleanup()

    async def test_history_is_scoped_to_authenticated_user(self):
        await add_notification_history(
            "user-a",
            title="测试推送",
            body="提醒内容",
            status="failed",
            error="Bark 服务暂时不可用",
        )

        history = await get_notification_history("user-a")
        self.assertEqual(history[0]["title"], "测试推送")
        self.assertEqual(history[0]["status"], "failed")
        self.assertEqual(await get_notification_history("user-b"), [])
