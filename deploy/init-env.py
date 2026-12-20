"""Create a local .env with generated secrets. Never overwrite existing configuration."""
import base64
import secrets
from pathlib import Path

root = Path(__file__).resolve().parent.parent
target = root / ".env"
if target.exists():
    print(".env already exists; existing configuration preserved")
else:
    content = (root / ".env.example").read_text(encoding="utf-8")
    content = content.replace("JWT_SECRET=\n", f"JWT_SECRET={secrets.token_urlsafe(48)}\n")
    content = content.replace("EMAIL_ENCRYPTION_KEY=\n", f"EMAIL_ENCRYPTION_KEY={base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()}\n")
    with target.open("x", encoding="utf-8") as output:
        output.write(content)
    target.chmod(0o600)
    print("Created .env. Configure an AI provider before starting.")
