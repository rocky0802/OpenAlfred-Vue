import email
import asyncio
import hashlib
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from email.message import EmailMessage
from email.header import decode_header
from email.utils import format_datetime, make_msgid, parsedate_to_datetime
import aioimaplib
from aioimaplib.aioimaplib import Command, extract_exists, quoted
import aiosmtplib
from core.database import (
    get_email_credentials,
    get_email_message,
    get_email_messages,
    upsert_email_message,
)
from utils.crypto import decrypt_password
from utils.logger import get_logger

logger = get_logger("email-service")

# NetEase (163/126/yeah) rejects SELECT unless RFC 2971 ID is sent after LOGIN.
# Official Java sample: https://help.mail.163.com/faqDetail.do?code=d7a5dc8471cd0c0e8b4b8f4f8e49998b374173cfe9171305fa1ce630d7f67ac2eda07326646e6eb0
IMAP_TIMEOUT = 30.0
IMAP_CLIENT_ID = {
    "name": "OpenAlfred",
    "version": "1.0.0",
    "vendor": "OpenAlfred",
    "support-email": "openalfred@localhost",
}
_ID_REQUIRED_MARKERS = ("163.com", "126.com", "yeah.net", "188.com", "qq.com")


def build_imap_id_arg(fields: dict[str, str]) -> str:
    """Build the ID argument NetEase/JavaMail send as a single atom.

    Wire form: ("name" "OpenAlfred" "version" "1.0.0" "vendor" "OpenAlfred" ...)
    aioimaplib.id() instead emits: ( "name" "OpenAlfred" ... ) with split parens,
    which 163 treats as missing ID and answers SELECT Unsafe Login.
    """
    parts: list[str] = []
    for key, value in fields.items():
        parts.append(quoted(str(key)))
        parts.append("NIL" if value is None else quoted(str(value)))
    return "(" + " ".join(parts) + ")"


def requires_imap_id(host: str, email_address: str = "") -> bool:
    blob = f"{host} {email_address}".lower()
    return any(marker in blob for marker in _ID_REQUIRED_MARKERS)


class EmailServiceException(Exception):
    pass

async def _get_credentials(user_id: str, account_id: str = None) -> dict:
    """Helper to fetch and decrypt email credentials for a given user."""
    creds_list = await get_email_credentials(user_id)
    if not creds_list:
        raise EmailServiceException("No email accounts configured for this user.")
        
    if account_id == "undefined" or account_id == "":
        account_id = None
        
    creds = creds_list[0] if account_id is None else next((c for c in creds_list if c["account_id"] == account_id), None)
    
    if not creds:
        raise EmailServiceException(f"Account with ID {account_id} not found.")
        
    plain_password = decrypt_password(creds["encrypted_password"])
    creds["password"] = plain_password
    return creds

def _decode_header_str(header_str) -> str:
    """Decodes email header text according to its encoding."""
    if not header_str:
        return ""
    parts = decode_header(header_str)
    decoded = ""
    for part, encoding in parts:
        if isinstance(part, bytes):
            decoded += part.decode(encoding or "utf-8", errors="replace")
        else:
            decoded += part
    return decoded


def _parse_email_date(date_str: str) -> str:
    if not date_str:
        return ""
    try:
        return parsedate_to_datetime(date_str).isoformat()
    except Exception:
        return date_str


def _date_sort_key(item: dict) -> datetime:
    raw = item.get("date") or ""
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except Exception:
        try:
            return parsedate_to_datetime(raw)
        except Exception:
            return datetime.min.replace(tzinfo=timezone.utc)


def _extract_rfc822_bytes(lines) -> bytes:
    """Pull RFC822/header literals out of an aioimaplib FETCH response."""
    chunks = []
    for part in lines or []:
        if isinstance(part, tuple) and len(part) >= 2:
            part = part[1]
        if not isinstance(part, (bytes, bytearray)):
            continue
        data = bytes(part)
        stripped = data.strip()
        if not stripped or stripped in (b")", b"OK", b"NO", b"BAD"):
            continue
        upper = stripped.upper()
        if upper.startswith(b"* ") or b" FETCH (" in upper or upper.endswith(b" FETCH"):
            continue
        chunks.append(data)
    return b"".join(chunks)


def _response_text(resp) -> str:
    parts = []
    for line in getattr(resp, "lines", None) or []:
        if isinstance(line, (bytes, bytearray)):
            parts.append(line.decode("utf-8", errors="replace"))
        else:
            parts.append(str(line))
    return " ".join(parts)


async def _send_imap_id(imap: aioimaplib.IMAP4, *, required: bool = False) -> None:
    """Send RFC 2971 ID in the single-atom form NetEase documents."""
    payload = build_imap_id_arg(IMAP_CLIENT_ID)
    cmd = Command("ID", imap.protocol.new_tag(), payload, loop=imap.protocol.loop)
    try:
        resp = await asyncio.wait_for(imap.protocol.execute(cmd), IMAP_TIMEOUT)
    except Exception as e:
        if required:
            raise EmailServiceException(f"IMAP ID command failed: {e}") from e
        logger.warning("IMAP ID command failed (continuing): %s", e)
        return

    if resp.result != "OK":
        detail = _response_text(resp)
        if required:
            raise EmailServiceException(f"IMAP ID rejected: {detail}")
        logger.warning("IMAP ID rejected (continuing): %s", detail)
        return
    logger.info("IMAP ID accepted")


@asynccontextmanager
async def _imap_session(
    host: str,
    port: int,
    email_address: str,
    password: str,
    *,
    select_mailbox: str | None = "INBOX",
):
    imap = aioimaplib.IMAP4_SSL(host=host, port=port, timeout=IMAP_TIMEOUT)
    id_required = requires_imap_id(host, email_address)
    try:
        await imap.wait_hello_from_server()
        login_resp = await imap.login(email_address, password)
        if login_resp.result != "OK":
            raise EmailServiceException(
                f"IMAP login failed for {email_address}: {_response_text(login_resp)}"
            )
        await _send_imap_id(imap, required=id_required)

        exists = None
        if select_mailbox:
            select_resp = await imap.select(quoted(select_mailbox))
            if select_resp.result != "OK":
                raise EmailServiceException(
                    f"IMAP SELECT {select_mailbox} failed for {email_address}: {_response_text(select_resp)}"
                )
            exists = extract_exists(select_resp) or 0
        yield imap, exists
    finally:
        try:
            await imap.logout()
        except Exception:
            logger.debug("IMAP logout failed for %s", email_address, exc_info=True)


async def verify_account(imap_server, imap_port, smtp_server, smtp_port, email_address, password):
    """Verifies that the provided IMAP and SMTP settings work."""
    try:
        async with _imap_session(
            imap_server, imap_port, email_address, password, select_mailbox="INBOX"
        ) as (_imap, _exists):
            pass
    except EmailServiceException:
        raise
    except Exception as e:
        raise EmailServiceException(f"IMAP Verification failed: {str(e)}")

    # Test SMTP
    try:
        smtp = aiosmtplib.SMTP(hostname=smtp_server, port=smtp_port, use_tls=True)
        await smtp.connect()
        await smtp.login(email_address, password)
        await smtp.quit()
    except Exception as e:
        # Retry with STARTTLS if implicit SSL fails (common for 587 port)
        try:
            smtp = aiosmtplib.SMTP(hostname=smtp_server, port=smtp_port, use_tls=False)
            await smtp.connect()
            await smtp.starttls()
            await smtp.login(email_address, password)
            await smtp.quit()
        except Exception as e2:
            raise EmailServiceException(f"SMTP Verification failed: {str(e2)}") from e

    return True


def _parse_email_message(raw_email: bytes) -> dict:
    msg = email.message_from_bytes(raw_email)
    body_text = ""
    html_body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_disposition() == "attachment":
                continue
            content_type = part.get_content_type()
            if content_type not in ("text/plain", "text/html"):
                continue
            try:
                payload = part.get_payload(decode=True) or b""
                decoded = payload.decode(
                    part.get_content_charset() or "utf-8", errors="replace"
                )
            except Exception:
                continue
            if content_type == "text/plain" and not body_text:
                body_text = decoded
            elif content_type == "text/html" and not html_body:
                html_body = decoded
    else:
        try:
            payload = msg.get_payload(decode=True) or b""
            decoded = payload.decode(
                msg.get_content_charset() or "utf-8", errors="replace"
            )
        except Exception:
            decoded = str(msg.get_payload())
        if msg.get_content_type() == "text/html":
            html_body = decoded
        else:
            body_text = decoded

    if not body_text and html_body:
        import html as html_lib

        text = re.sub(r"<style.*?>.*?</style>", " ", html_body, flags=re.I | re.S)
        text = re.sub(r"<script.*?>.*?</script>", " ", text, flags=re.I | re.S)
        text = re.sub(r"<[^>]+>", " ", text)
        body_text = " ".join(html_lib.unescape(text).split())

    return {
        "message_key": _decode_header_str(msg.get("Message-ID", "")).strip(),
        "subject": _decode_header_str(msg.get("Subject", "")),
        "from": _decode_header_str(msg.get("From", "")),
        "to": _decode_header_str(msg.get("To", "")),
        "date": _parse_email_date(msg.get("Date", "")),
        "body": body_text,
        "html_body": html_body,
    }


def _sent_mailbox_names(response) -> list[str]:
    names = []
    token_pattern = re.compile(r'"((?:\\.|[^"])*)"|(\S+)')
    for line in getattr(response, "lines", None) or []:
        text = line.decode("utf-8", errors="replace") if isinstance(line, bytes) else str(line)
        tokens = token_pattern.findall(text)
        if tokens:
            quoted_name, bare_name = tokens[-1]
            name = quoted_name.replace('\\"', '"') if quoted_name else bare_name
            flagged_sent = re.search(r"\\sent(?:\s|\))", text, re.IGNORECASE)
            if name and (flagged_sent or _is_sent_mailbox(name)) and name not in names:
                names.append(name)
    return names


def _is_sent_mailbox(name: str) -> bool:
    leaf = name.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[-1]
    leaf = leaf.casefold().strip()
    return (
        leaf in {"sent", "sent items", "sent mail", "sent messages"}
        or any(marker in leaf for marker in ("已发送", "发件箱", "已发邮件"))
    )


async def _sync_mailbox(
    user_id: str, creds: dict, folder: str, mailbox: str, limit: int
) -> int:
    address = creds["email_address"]
    synced = 0
    async with _imap_session(
        creds["imap_server"],
        creds["imap_port"],
        address,
        creds["password"],
        select_mailbox=mailbox,
    ) as (imap, exists):
        if not exists:
            return 0
        start = max(1, exists - limit + 1)
        for sequence in range(exists, start - 1, -1):
            response = await imap.fetch(str(sequence), "(BODY.PEEK[])")
            if response.result != "OK":
                continue
            raw_email = _extract_rfc822_bytes(response.lines)
            if not raw_email:
                continue
            parsed = _parse_email_message(raw_email)
            message_key = parsed["message_key"] or (
                f"content:{hashlib.sha256(raw_email).hexdigest()}"
            )
            await upsert_email_message(
                message_id=str(uuid.uuid4()),
                user_id=user_id,
                account_id=creds["account_id"],
                folder=folder,
                message_key=message_key,
                from_address=parsed["from"],
                to_address=parsed["to"],
                subject=parsed["subject"],
                date=parsed["date"],
                body=parsed["body"],
                html_body=parsed["html_body"],
            )
            synced += 1
    return synced


async def _sync_account_folder(user_id: str, creds: dict, folder: str, limit: int) -> None:
    address = creds["email_address"]
    creds["password"] = decrypt_password(creds["encrypted_password"])
    try:
        if folder == "inbox":
            mailboxes = ["INBOX"]
        else:
            async with _imap_session(
                creds["imap_server"],
                creds["imap_port"],
                address,
                creds["password"],
                select_mailbox=None,
            ) as (imap, _exists):
                response = await imap.list('""', '"*"')
                mailboxes = _sent_mailbox_names(response)
            if not mailboxes:
                logger.info("No sent mailbox found for %s; keeping locally sent messages", address)
                return

        for mailbox in mailboxes:
            try:
                count = await _sync_mailbox(user_id, creds, folder, mailbox, limit)
                logger.info("Synced %d %s messages from %s", count, folder, address)
            except Exception as e:
                logger.warning("Could not sync %s mailbox %s for %s: %s", folder, mailbox, address, e)
    except Exception as e:
        logger.warning("Could not sync %s mail for %s: %s", folder, address, e)


async def get_mailbox_messages(
    user_id: str,
    folder: str = "inbox",
    limit: int = 30,
    account_ids: list[str] | None = None,
) -> list[dict]:
    """Sync a mailbox when available, then return its persistent local records."""
    if folder not in {"inbox", "sent"}:
        raise EmailServiceException("Folder must be inbox or sent.")
    creds_list = await get_email_credentials(user_id)
    if not creds_list:
        return []
    if account_ids:
        creds_list = [c for c in creds_list if c["account_id"] in account_ids]
    if not creds_list:
        return []
    await asyncio.gather(
        *(_sync_account_folder(user_id, creds, folder, limit) for creds in creds_list)
    )
    return await get_email_messages(
        user_id=user_id, folder=folder, limit=limit,
        account_ids=[c["account_id"] for c in creds_list],
    )


async def get_recent_emails(user_id: str, limit: int = 10, account_ids: list[str] = None) -> list:
    """Return the user's recent inbox messages after syncing their IMAP account."""
    return await get_mailbox_messages(user_id, "inbox", limit, account_ids)

async def read_email(user_id: str, email_id: str, account_id: str = None) -> dict:
    """Reads the full content of a specific email."""
    stored = await get_email_message(user_id, email_id)
    if stored and (account_id is None or stored["account_id"] == account_id):
        return stored
    creds = await _get_credentials(user_id, account_id)
    address = creds["email_address"]

    try:
        async with _imap_session(
            creds["imap_server"],
            creds["imap_port"],
            address,
            creds["password"],
        ) as (imap, _exists):
            res = await imap.fetch(str(email_id), "(RFC822)")
            if res.result != "OK":
                raise EmailServiceException(f"Failed to fetch email {email_id}.")

            raw_email = _extract_rfc822_bytes(res.lines)
            if not raw_email:
                raise EmailServiceException(f"Empty FETCH payload for email {email_id}.")

            msg = email.message_from_bytes(raw_email)

            body_text = ""
            html_body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    content_type = part.get_content_type()
                    if content_type == "text/plain" and not body_text:
                        try:
                            body_text = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="replace")
                        except Exception:
                            pass
                    elif content_type == "text/html" and not html_body:
                        try:
                            html_body = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="replace")
                        except Exception:
                            pass
            else:
                content_type = msg.get_content_type()
                try:
                    payload = msg.get_payload(decode=True)
                    decoded = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
                    if content_type == "text/html":
                        html_body = decoded
                    else:
                        body_text = decoded
                except Exception:
                    body_text = str(msg.get_payload())

            if not html_body and body_text:
                html_body = f"<pre style='font-family: inherit; white-space: pre-wrap;'>{body_text}</pre>"

            if not body_text and html_body:
                import re
                import html as html_lib
                text = re.sub(r'<style.*?>.*?</style>', ' ', html_body, flags=re.IGNORECASE | re.DOTALL)
                text = re.sub(r'<script.*?>.*?</script>', ' ', text, flags=re.IGNORECASE | re.DOTALL)
                text = re.sub(r'<[^>]+>', ' ', text)
                text = html_lib.unescape(text)
                body_text = ' '.join(text.split())

            return {
                "id": email_id,
                "account_id": creds["account_id"],
                "account_email": address,
                "subject": _decode_header_str(msg.get("Subject", "")),
                "from": _decode_header_str(msg.get("From", "")),
                "date": _parse_email_date(msg.get("Date", "")),
                "body": body_text,
                "html_body": html_body,
            }
    except EmailServiceException:
        raise
    except Exception as e:
        raise EmailServiceException(f"Error reading email: {str(e)}") from e

async def draft_and_send_email(user_id: str, to: str, subject: str, body: str, account_id: str = None):
    """Sends an email using the user's SMTP credentials."""
    creds = await _get_credentials(user_id, account_id)
    
    msg = EmailMessage()
    msg.set_content(body)
    msg['Subject'] = subject
    msg['From'] = creds["email_address"]
    msg['To'] = to
    msg['Date'] = format_datetime(datetime.now(timezone.utc))
    msg['Message-ID'] = make_msgid()
    
    try:
        if creds["smtp_port"] == 465:
            # implicit TLS
            smtp = aiosmtplib.SMTP(hostname=creds["smtp_server"], port=creds["smtp_port"], use_tls=True)
            await smtp.connect()
            await smtp.login(creds["email_address"], creds["password"])
            await smtp.send_message(msg)
            await smtp.quit()
        else:
            # explicit TLS
            smtp = aiosmtplib.SMTP(hostname=creds["smtp_server"], port=creds["smtp_port"], use_tls=False)
            await smtp.connect()
            await smtp.starttls()
            await smtp.login(creds["email_address"], creds["password"])
            await smtp.send_message(msg)
            await smtp.quit()
    except Exception as e:
        raise EmailServiceException(f"Failed to send email: {str(e)}")

    await upsert_email_message(
        message_id=str(uuid.uuid4()),
        user_id=user_id,
        account_id=creds["account_id"],
        folder="sent",
        message_key=msg["Message-ID"],
        from_address=creds["email_address"],
        to_address=to,
        subject=subject,
        date=_parse_email_date(msg["Date"]),
        body=body,
    )
