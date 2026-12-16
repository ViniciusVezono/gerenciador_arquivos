import hashlib
import secrets

from redis import Redis

from app.infrastructure.cache.session_store import EPOCH_PREFIX, current_epoch

TOKEN_TTL_SECONDS = 30 * 60

# Um script roda inteiro no Redis: de duas redefinições simultâneas (com o mesmo link
# ou com dois links do mesmo usuário), só uma recebe o id. O INCR da época já invalida
# os outros links e as sessões abertas.
_CONSUME = """
local value = redis.call('GET', KEYS[1])
if not value then
    return false
end
redis.call('DEL', KEYS[1])
local user_id, epoch = string.match(value, '^(.+):(%d+)$')
if not user_id then
    return false
end
local epoch_key = ARGV[1] .. user_id
if (redis.call('GET', epoch_key) or '0') ~= epoch then
    return false
end
redis.call('INCR', epoch_key)
return user_id
"""


class PasswordResetStore:
    """Tokens de redefinição de senha, de uso único. O Redis guarda só o hash."""

    def __init__(self, redis: Redis):
        self.redis = redis

    @staticmethod
    def _key(token: str) -> str:
        return f"password_reset:{hashlib.sha256(token.encode()).hexdigest()}"

    def create(self, user_id: str) -> str:
        token = secrets.token_urlsafe(32)
        value = f"{user_id}:{current_epoch(self.redis, user_id)}"
        self.redis.set(self._key(token), value, ex=TOKEN_TTL_SECONDS)
        return token

    def exists(self, token: str) -> bool:
        """Triagem barata antes do hash da senha. Quem decide é o consume()."""
        return self.redis.get(self._key(token)) is not None

    def consume(self, token: str) -> str | None:
        """Gasta o token e devolve o id do usuário, ou None se ele não vale mais."""
        return self.redis.eval(_CONSUME, 1, self._key(token), EPOCH_PREFIX) or None
