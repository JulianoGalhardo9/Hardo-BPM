"""Arquivos anexados aos pedidos.

No protótipo ficam na memória da API (e no arquivo local do protótipo, ver `persistencia.py`).
No MVP viram a tabela `bpm.Anexo`, com o arquivo numa pasta do servidor.
"""

import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime

LIMITE_BYTES = 10 * 1024 * 1024  # 10 MB por arquivo


@dataclass
class Arquivo:
    id: str
    nome: str
    tipo: str  # content-type, ex.: image/png
    conteudo: bytes
    enviado_por: str
    em: datetime = field(default_factory=lambda: datetime.now(UTC))

    def _impressao(self) -> str:
        return self.id  # o arquivo não muda depois de enviado


class AnexosMemoria:
    _PERSISTIR = ("_arquivos",)  # o que vai para o banco

    def __init__(self) -> None:
        self._arquivos: dict[str, Arquivo] = {}

    def guardar(self, nome: str, tipo: str, conteudo: bytes, por: str) -> Arquivo:
        a = Arquivo(secrets.token_urlsafe(12), nome, tipo, conteudo, por)
        self._arquivos[a.id] = a
        return a

    def obter(self, anexo_id: str) -> Arquivo | None:
        return self._arquivos.get(anexo_id)
