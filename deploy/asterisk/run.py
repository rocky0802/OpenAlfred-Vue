"""Run Asterisk and synchronize registered application users into SIP endpoints."""

from contextlib import closing
import logging
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import time


logger = logging.getLogger("openalfred-sip")
CONFIG_DIR = Path("/etc/asterisk")


def render_users(db_path: str) -> str:
    """Read a consistent snapshot without modifying the application database."""
    with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)) as db:
        users = db.execute(
            "SELECT sip_extension, sip_password FROM users "
            "WHERE sip_extension IS NOT NULL AND sip_extension != '' "
            "ORDER BY sip_extension"
        ).fetchall()
    sections = ["; Generated from the application database.\n"]
    for extension, password in users:
        extension = str(extension)
        password = str(password or "")
        if not extension.isascii() or not extension.isdigit() or int(extension) <= 100:
            continue
        if not password or any(char in password for char in "\r\n;\\"):
            logger.warning("Skipping unsupported credentials for extension %s", extension)
            continue
        sections.append(
            f"[{extension}]\ntype=endpoint\ntransport=transport-udp\n"
            "context=from-internal\ndisallow=all\nallow=ulaw,alaw\n"
            f"auth=auth{extension}\naors={extension}\n"
            "rtp_symmetric=yes\nforce_rport=yes\nrewrite_contact=yes\ndirect_media=no\n"
            f"\n[auth{extension}]\ntype=auth\nauth_type=userpass\n"
            f"username={extension}\npassword={password}\n"
            f"\n[{extension}]\ntype=aor\nmax_contacts=1\nremove_existing=yes\n\n"
        )
    return "".join(sections)


def sync_users(db_path: str) -> bool:
    content = render_users(db_path)
    target = CONFIG_DIR / "openalfred-users.conf"
    if target.exists() and target.read_text() == content:
        return False
    temporary = target.with_suffix(".tmp")
    temporary.write_text(content)
    temporary.chmod(0o600)
    temporary.replace(target)
    return True


def main() -> int:
    logging.basicConfig(level=logging.INFO)
    # SIP_SERVER is the address shown to phones. SIP_BIND controls the local
    # interface and defaults to all interfaces for LAN, public, or VPN clients.
    advertised_server = os.environ.get("SIP_SERVER", "").strip()
    if not advertised_server:
        raise ValueError("SIP_SERVER must be the hostname or address reachable by phones")
    bind_address = os.environ.get("SIP_BIND", "0.0.0.0").strip() or "0.0.0.0"
    port = int(os.environ.get("SIP_PORT", "5060"))
    if not 1 <= port <= 65535:
        raise ValueError("SIP_PORT must be between 1 and 65535")
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    (CONFIG_DIR / "pjsip.conf").write_text(
        "[global]\ntype=global\nendpoint_identifier_order=username,ip\n\n"
        f"[transport-udp]\ntype=transport\nprotocol=udp\nbind={bind_address}:{port}\n\n"
        '#include "openalfred-users.conf"\n'
    )
    (CONFIG_DIR / "rtp.conf").write_text("[general]\nrtpstart=10000\nrtpend=10100\n")
    (CONFIG_DIR / "extensions.conf").write_text(
        "[from-internal]\n"
        "; The LiveKit bridge must be configured before Alfred calls can connect.\n"
        "exten => *62,1,NoOp(OpenAlfred LiveKit bridge is not configured)\n"
        " same => n,Hangup(38)\n"
    )
    (CONFIG_DIR / "manager.conf").write_text("[general]\nenabled=no\n")
    (CONFIG_DIR / "http.conf").write_text("[general]\nenabled=no\n")
    db_path = os.environ.get("DB_PATH", "/data/todos.db")
    sync_users(db_path)
    process = subprocess.Popen(["asterisk", "-f", "-g"])

    def stop(signum, frame):
        process.terminate()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        while process.poll() is None:
            time.sleep(5)
            try:
                if sync_users(db_path):
                    result = subprocess.run(
                        ["asterisk", "-rx", "pjsip reload"],
                        timeout=10, check=False, capture_output=True,
                    )
                    if result.returncode:
                        logger.error("PJSIP reload failed, restarting SIP service")
                        return 1
                    logger.info("Updated SIP endpoints from application users")
            except (OSError, sqlite3.Error, subprocess.TimeoutExpired):
                logger.exception("SIP account synchronization failed, retrying")
        return process.returncode
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=15)


if __name__ == "__main__":
    raise SystemExit(main())
