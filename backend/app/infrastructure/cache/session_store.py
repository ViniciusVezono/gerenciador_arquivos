import hashlib
import secrets

from redis import Redis

# Contador por usuário. Sessões e links de redefinição guardam o valor de quando
# foram criados e deixam de valer quando ele muda.
EPOCH_PREFIX = "session_epoch:"


def current_epoch(redis: Redis, user_id: str) -> str:
    return redis.get(f"{EPOCH_PREFIX}{user_id}") or "0"


class SessionStore:
    """Sessão opaca: o cookie leva um token aleatório; o Redis guarda o dono.

    A chave usa o hash do token, então ler o Redis não permite sequestrar sessões.
    """

    def __init__(self, redis: Redis, ttl_seconds: int):
        self.redis = redis
        self.ttl_seconds = ttl_seconds

    @staticmethod
    def _key(token: str) -> str:
        return f"session:{hashlib.sha256(token.encode()).hexdigest()}"

    def create(self, user_id: str) -> str:
        token = secrets.token_urlsafe(32)
        value = f"{user_id}:{current_epoch(self.redis, user_id)}"
        self.redis.set(self._key(token), value, ex=self.ttl_seconds)
        return token

    def get_user_id(self, token: str) -> str | None:
        """Devolve o dono da sessão e renova a validade."""
        key = self._key(token)
        value = self.redis.getex(key, ex=self.ttl_seconds)
        if not value:
            return None
        # Sessões gravadas antes das épocas guardam só o id: valem como época 0
        user_id, _, epoch = value.partition(":")
        if (epoch or "0") != current_epoch(self.redis, user_id):
            self.redis.delete(key)
            return None
        return user_id

    def end_all(self, user_id: str) -> None:
        """Encerra todas as sessões do usuário e invalida os links de redefinição dele."""
        self.redis.incr(f"{EPOCH_PREFIX}{user_id}")

    def delete(self, token: str) -> None:
        self.redis.delete(self._key(token))

    def check_writable(self) -> None:
        """Levanta RedisError se o Redis não aceitar a gravação de uma sessão."""
        self.redis.set("session:probe", "1", ex=1)
