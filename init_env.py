"""Generate local Compose credentials once, without overwriting existing secrets."""
from pathlib import Path
from secrets import token_hex

if __name__ == "__main__":
    path = Path(".env")
    if path.exists():
        raise SystemExit("Existing .env preserved. Check .env.example for required fields.")
    path.touch(mode=0o600, exist_ok=False)
    path.write_text(f"RESOLVE_PG_PASSWORD={token_hex(24)}\nRESOLVE_SECRET={token_hex(48)}\n")
    print("Created .env. Keep this file private and back it up securely.")
