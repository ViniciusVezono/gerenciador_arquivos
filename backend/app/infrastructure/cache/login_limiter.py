import hashlib
import time

from redis import Redis

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 15 * 60

# Um script roda inteiro no Redis: nenhuma tentativa entra entre o DECR e o DEL.
# Só desconta se a chave do IP existe e não é de uma janela aberta depois do hit
# (PTTL maior que ARGV[1]).
_SETTLE_SUCCESS = """
redis.call('DEL', KEYS[1])
local pttl = redis.call('PTTL', KEYS[2])
if pttl < 0 or pttl > tonumber(ARGV[1]) then
    return 0
end
if redis.call('DECR', KEYS[2]) <= 0 then
    redis.call('DEL', KEYS[2])
end
return 1
"""


class LoginLimiter:
    """Conta tentativas de login por e-mail e por IP, em janelas de 15 minutos.

    A tentativa é contada antes de conferir a senha, numa transação do Redis, para
    que requisições em paralelo não passem do limite. A janela começa na primeira
    tentativa e não é estendida pelas bloqueadas.
    """

    def __init__(self, redis: Redis, prefix: str = "login_attempts"):
        self.redis = redis
        self.prefix = prefix
        self._hit_at: dict[tuple[str, str], float] = {}

    @staticmethod
    def _keys(email: str, ip: str, prefix: str = "login_attempts") -> tuple[str, str]:
        digest = hashlib.sha256(email.encode()).hexdigest()
        return f"{prefix}:email:{digest}", f"{prefix}:ip:{ip}"

    def hit(self, email: str, ip: str) -> int:
        """Registra uma tentativa. Devolve 0 se pode seguir, ou os segundos de espera."""
        pipe = self.redis.pipeline(transaction=True)
        for key in self._keys(email, ip, self.prefix):
            pipe.set(key, 0, ex=WINDOW_SECONDS, nx=True)
            pipe.incr(key)
            pipe.ttl(key)
        _, email_count, email_ttl, _, ip_count, ip_ttl = pipe.execute()
        self._hit_at[email, ip] = time.monotonic()

        waits = [
            max(ttl, 1)
            for count, ttl in ((email_count, email_ttl), (ip_count, ip_ttl))
            if count > MAX_ATTEMPTS
        ]
        return max(waits, default=0)

    def clear_email(self, email: str) -> None:
        """Zera as tentativas do e-mail, sem tocar nos contadores por IP."""
        self.redis.delete(self._keys(email, "", self.prefix)[0])

    def succeeded(self, email: str, ip: str) -> None:
        """Zera o e-mail. No IP só desconta esta tentativa: entrar numa conta
        própria não pode liberar novos chutes em contas alheias."""
        max_pttl = WINDOW_SECONDS * 1000
        hit_at = self._hit_at.pop((email, ip), None)
        if hit_at is not None:
            # A janela desta tentativa já existia no hit: resta a ela no máximo isto
            max_pttl -= int((time.monotonic() - hit_at) * 1000)
        self.redis.eval(_SETTLE_SUCCESS, 2, *self._keys(email, ip, self.prefix), max_pttl)
