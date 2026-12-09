"""Log de acessos: cada entrada, saída e tentativa barrada no sistema.

No protótipo fica na memória da API; no MVP vira linhas de `bpm.Evento`.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


def agora() -> datetime:
    return datetime.now(UTC)


class Resultado(StrEnum):
    ENTROU = "entrou"
    SAIU = "saiu"
    BARRADO = "barrado"  # acesso removido na tela Usuários


@dataclass(frozen=True)
class Acesso:
    login: str
    nome: str
    resultado: str
    origem: str  # "Okta" ou "Login de desenvolvimento"
    ip: str | None
    em: datetime = field(default_factory=agora)


class LogAcessosMemoria:
    """Guarda os acessos mais recentes (os mais antigos saem quando passa do limite)."""

    _PERSISTIR = ("_acessos",)  # o que vai para o arquivo do protótipo

    def __init__(self, limite: int = 5000) -> None:
        self._acessos: list[Acesso] = []
        self._limite = limite

    def registrar(self, acesso: Acesso) -> None:
        self._acessos.append(acesso)
        if len(self._acessos) > self._limite:
            del self._acessos[: len(self._acessos) - self._limite]

    def listar(self) -> list[Acesso]:
        """Do mais recente para o mais antigo."""
        return list(reversed(self._acessos))
