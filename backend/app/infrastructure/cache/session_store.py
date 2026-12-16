import hashlib
import secrets

from redis import Redis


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
        self.redis.set(self._key(token), user_id, ex=self.ttl_seconds)
        return token

    def get_user_id(self, token: str) -> str | None:
        """Devolve o dono da sessão e renova a validade."""
        return self.redis.getex(self._key(token), ex=self.ttl_seconds)

    def delete(self, token: str) -> None:
        self.redis.delete(self._key(token))

    def check_writable(self) -> None:
        """Levanta RedisError se o Redis não aceitar a gravação de uma sessão."""
        self.redis.set("session:probe", "1", ex=1)
