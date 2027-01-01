import psycopg

from .config import load_config
from .storage.database import migrate

if __name__ == "__main__":
    try:
        migrate(load_config()["AI_DATABASE"])
    except psycopg.Error as exc:
        raise SystemExit(f"AI migration failed ({type(exc).__name__})") from None
    print("AI migrations applied")
