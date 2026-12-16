import hashlib

from redis import Redis

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 15 * 60


class LoginLimiter:
    """Conta tentativas de login por e-mail e por IP, em janelas de 15 minutos.

    A tentativa é contada antes de conferir a senha, numa transação do Redis, para
    que requisições em paralelo não passem do limite. A janela começa na primeira
    tentativa e não é estendida pelas bloqueadas.
    """

    def __init__(self, redis: Redis):
        self.redis = redis

    @staticmethod
    def _keys(email: str, ip: str) -> tuple[str, str]:
        digest = hashlib.sha256(email.encode()).hexdigest()
        return f"login_attempts:email:{digest}", f"login_attempts:ip:{ip}"

    def hit(self, email: str, ip: str) -> int:
        """Registra uma tentativa. Devolve 0 se pode seguir, ou os segundos de espera."""
        pipe = self.redis.pipeline(transaction=True)
        for key in self._keys(email, ip):
            pipe.set(key, 0, ex=WINDOW_SECONDS, nx=True)
            pipe.incr(key)
            pipe.ttl(key)
        _, email_count, email_ttl, _, ip_count, ip_ttl = pipe.execute()

        waits = [
            max(ttl, 1)
            for count, ttl in ((email_count, email_ttl), (ip_count, ip_ttl))
            if count > MAX_ATTEMPTS
        ]
        return max(waits, default=0)

    def succeeded(self, email: str, ip: str) -> None:
        """Zera o e-mail. No IP só desconta esta tentativa: entrar numa conta
        própria não pode liberar novos chutes em contas alheias."""
        email_key, ip_key = self._keys(email, ip)
        pipe = self.redis.pipeline(transaction=True)
        pipe.delete(email_key)
        pipe.decr(ip_key)
        _, ip_count = pipe.execute()
        if ip_count <= 0:
            # Sem falhas pendentes (e o DECR de uma chave vencida a recria sem TTL)
            self.redis.delete(ip_key)
