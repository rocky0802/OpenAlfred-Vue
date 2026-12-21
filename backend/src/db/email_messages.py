"""Persist inbox and sent-message records for each user and mail account."""

from datetime import datetime, timezone

from db.connection import get_db


async def upsert_email_message(
    *,
    message_id: str,
    user_id: str,
    account_id: str,
    folder: str,
    message_key: str,
    from_address: str,
    to_address: str,
    subject: str,
    date: str,
    body: str,
    html_body: str = "",
) -> str:
    """Insert a message or refresh its cached content, returning its local ID."""
    now = datetime.now(timezone.utc).isoformat()
    async with get_db() as db:
        await db.execute(
            """
            INSERT INTO email_messages (
                id, user_id, account_id, folder, message_key, from_address,
                to_address, subject, date, body, html_body, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id, folder, message_key) DO UPDATE SET
                user_id = excluded.user_id,
                from_address = excluded.from_address,
                to_address = excluded.to_address,
                subject = excluded.subject,
                date = excluded.date,
                body = excluded.body,
                html_body = excluded.html_body,
                updated_at = excluded.updated_at
            """,
            (
                message_id,
                user_id,
                account_id,
                folder,
                message_key,
                from_address,
                to_address,
                subject,
                date,
                body,
                html_body,
                now,
                now,
            ),
        )
        async with db.execute(
            "SELECT id FROM email_messages WHERE account_id = ? AND folder = ? AND message_key = ?",
            (account_id, folder, message_key),
        ) as cursor:
            row = await cursor.fetchone()
        await db.commit()
        return row[0]


async def get_email_messages(
    user_id: str, folder: str, limit: int = 30, account_ids: list[str] | None = None
) -> list[dict]:
    async with get_db() as db:
        query = """
            SELECT messages.id, messages.account_id, messages.folder,
                   accounts.email_address AS account_email,
                   messages.from_address AS 'from', messages.to_address AS 'to',
                   messages.subject, messages.date, messages.body, messages.html_body
            FROM email_messages AS messages
            LEFT JOIN email_credentials AS accounts
              ON accounts.account_id = messages.account_id
            WHERE messages.user_id = ? AND messages.folder = ?
        """
        params: list = [user_id, folder]
        if account_ids:
            placeholders = ",".join("?" for _ in account_ids)
            query += f" AND messages.account_id IN ({placeholders})"
            params.extend(account_ids)
        query += " ORDER BY messages.date DESC, messages.created_at DESC LIMIT ?"
        params.append(limit)
        async with db.execute(query, params) as cursor:
            return [dict(row) for row in await cursor.fetchall()]


async def get_email_message(user_id: str, message_id: str) -> dict | None:
    async with get_db() as db:
        async with db.execute(
            """
            SELECT messages.id, messages.account_id, messages.folder,
                   messages.from_address AS 'from', messages.to_address AS 'to',
                   accounts.email_address AS account_email,
                   messages.subject, messages.date, messages.body, messages.html_body
            FROM email_messages AS messages
            LEFT JOIN email_credentials AS accounts
              ON accounts.account_id = messages.account_id
            WHERE messages.id = ? AND messages.user_id = ?
            """,
            (message_id, user_id),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None
