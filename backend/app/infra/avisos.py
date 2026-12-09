"""Avisos dentro do sistema (o sino no topo): tarefa nova, pedido cancelado.

É a implementação "dentro do sistema" do Notificador; o e-mail entra no MVP.
No protótipo fica na memória da API; no MVP vira uma tabela do schema `bpm`.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime


def agora() -> datetime:
    return datetime.now(UTC)


@dataclass
class Aviso:
    id: int
    login: str
    # "tarefa" (chegou uma tarefa nova), "cancelado" (um pedido seu foi cancelado) ou
    # "historico" (algo novo no histórico de um pedido em que a pessoa está)
    tipo: str
    titulo: str
    texto: str
    protocolo: str
    em: datetime = field(default_factory=agora)
    lido: bool = False


class AvisosMemoria:
    _PERSISTIR = ("_avisos",)  # o que vai para o arquivo do protótipo

    def __init__(self) -> None:
        self._avisos: list[Aviso] = []

    def registrar(self, login: str, tipo: str, titulo: str, texto: str, protocolo: str) -> None:
        proximo = max((a.id for a in self._avisos), default=0) + 1
        self._avisos.append(Aviso(proximo, login, tipo, titulo, texto, protocolo))

    def de(self, login: str, limite: int = 30) -> list[Aviso]:
        """Os mais recentes primeiro."""
        return [a for a in reversed(self._avisos) if a.login == login][:limite]

    def nao_lidos(self, login: str) -> int:
        return sum(1 for a in self._avisos if a.login == login and not a.lido)

    def limpar(self, login: str) -> None:
        """Apaga todos os avisos da pessoa (o histórico dos pedidos continua)."""
        self._avisos = [a for a in self._avisos if a.login != login]

    def marcar_lidos(self, login: str) -> None:
        for a in self._avisos:
            if a.login == login:
                a.lido = True
