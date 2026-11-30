"""Проверка подписи Telegram Mini App (initData)."""
import hashlib
import hmac
import json
import time
from typing import Optional
from urllib.parse import parse_qsl

MAX_AGE_SECONDS = 7 * 24 * 3600


def validate_init_data(init_data: str, bot_token: str, max_age: int = MAX_AGE_SECONDS) -> Optional[int]:
    """Возвращает Telegram user id, если подпись верна, иначе None."""
    if not init_data:
        return None
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = pairs.pop("hash", None)
        if not received_hash:
            return None

        data_check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received_hash):
            return None

        auth_date = int(pairs.get("auth_date", "0"))
        if max_age and time.time() - auth_date > max_age:
            return None

        user = json.loads(pairs.get("user", "{}"))
        user_id = user.get("id")
        return int(user_id) if user_id is not None else None
    except (ValueError, TypeError):
        return None
