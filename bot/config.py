import os
from urllib.parse import urlencode

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
WEBAPP_URL = os.getenv("WEBAPP_URL", "")
def _find_database_url() -> str:
    # основное имя + запасные, которые Railway/шаблоны иногда используют
    for name in ("DATABASE_URL", "DATABASE_PRIVATE_URL", "POSTGRES_URL", "DATABASE_PUBLIC_URL"):
        value = (os.getenv(name) or "").strip()
        if value:
            return value
    return ""


DATABASE_URL = _find_database_url()
# Только имена переменных (без значений) — для диагностики в логах.
DB_ENV_NAMES = sorted(
    k for k in os.environ
    if any(x in k.upper() for x in ("DATABASE", "POSTGRES", "PGHOST", "PGUSER", "RAILWAY_SERVICE", "RAILWAY_ENVIRONMENT_NAME"))
)
SQLITE_PATH = os.getenv("SQLITE_PATH", "data.db")
PORT = int(os.getenv("PORT", "8080"))

# Публичный адрес API (этого же сервиса). На Railway берётся автоматически
# из RAILWAY_PUBLIC_DOMAIN, если у сервиса создан домен; можно задать вручную через API_URL.
_railway_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "")
API_URL = os.getenv("API_URL") or (f"https://{_railway_domain}" if _railway_domain else "")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не найден. Укажи его в .env или в переменных окружения.")


def webapp_url() -> str:
    """WEBAPP_URL с адресом API в параметре ?api=, чтобы Mini App знала, куда сохранять данные."""
    if not WEBAPP_URL:
        return ""
    if not API_URL:
        return WEBAPP_URL
    sep = "&" if "?" in WEBAPP_URL else "?"
    return f"{WEBAPP_URL}{sep}{urlencode({'api': API_URL})}"
