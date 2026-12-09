"""Subfunções: as lojas a que cada pessoa tem acesso, agrupadas por marca.

A lista vem da procedure `CAD_LISTA_LOJAS` (só leitura). A tela Usuários › Subfunções pode
cadastrar lojas a mais e apagar lojas da lista. Tudo isso fica só no BPM (no protótipo, na
memória; no MVP, numa tabela do schema `bpm`): apagar uma loja da procedure só a esconde no BPM,
nada muda no banco da empresa.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any


def agora() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Loja:
    id: str  # código da filial (as criadas no BPM ganham um código "BPM<n>")
    nome: str
    marca: str
    origem: str = "sistema"  # "sistema" (procedure) ou "bpm" (cadastrada na tela)
    criada_por: str | None = None
    criada_em: datetime | None = field(default=None, compare=False)


class RegraLojaViolada(Exception):
    """Operação recusada (mensagem pronta para a tela)."""


class LojaNaoEncontrada(Exception):
    pass


class RepositorioLojasMemoria:
    """Lojas da procedure (menos as apagadas no BPM) + as cadastradas no BPM."""

    _PERSISTIR = ("_criadas", "_apagadas", "_editadas", "_seq")  # o que vai para o arquivo

    def __init__(self, ler_procedure: Callable[[], list[dict[str, Any]]]) -> None:
        self._ler = ler_procedure
        self._criadas: dict[str, Loja] = {}
        self._apagadas: set[str] = set()  # lojas da procedure escondidas no BPM
        # lojas da procedure com nome ou marca trocados no BPM (o banco da empresa não muda)
        self._editadas: dict[str, tuple[str, str]] = {}
        self._seq = 0

    def _do_sistema(self) -> list[Loja]:
        lojas = []
        for f in self._ler():
            nome, marca = self._editadas.get(str(f["id"]), (str(f["rotulo"]), str(f["marca"])))
            lojas.append(Loja(id=str(f["id"]), nome=nome, marca=marca))
        return lojas

    def _conferir(self, nome: str, marca: str, exceto: str | None = None) -> tuple[str, str]:
        nome = " ".join(nome.split()).upper()
        if not 2 <= len(nome) <= 80:
            raise RegraLojaViolada("O nome da loja precisa ter de 2 a 80 caracteres.")
        marca = next((m for m in self.marcas() if m.lower() == marca.strip().lower()), "")
        if not marca:
            raise RegraLojaViolada("Escolha uma das marcas.")
        if any(x.nome == nome and x.id != exceto for x in self.listar()):
            raise RegraLojaViolada(f"Já existe a loja {nome}.")
        return nome, marca

    def listar(self) -> list[Loja]:
        sistema = [x for x in self._do_sistema() if x.id not in self._apagadas]
        return sorted(
            [*sistema, *self._criadas.values()], key=lambda x: (x.marca.lower(), x.nome.lower())
        )

    def marcas(self) -> list[str]:
        return sorted({x.marca for x in self.listar()} | {x.marca for x in self._do_sistema()})

    def criar(self, nome: str, marca: str, por: str) -> Loja:
        nome, marca = self._conferir(nome, marca)
        ocupados = {x.id for x in self._do_sistema()} | set(self._criadas)
        while True:
            self._seq += 1
            codigo = f"BPM{self._seq}"
            if codigo not in ocupados:
                break
        loja = Loja(codigo, nome, marca, origem="bpm", criada_por=por, criada_em=agora())
        self._criadas[codigo] = loja
        return loja

    def editar(self, codigo: str, nome: str, marca: str) -> Loja:
        """Troca nome e marca (só no BPM; o código não muda)."""
        atual = next((x for x in self.listar() if x.id == codigo), None)
        if atual is None:
            raise LojaNaoEncontrada
        nome, marca = self._conferir(nome, marca, exceto=codigo)
        if codigo in self._criadas:
            self._criadas[codigo] = replace(atual, nome=nome, marca=marca)
        else:
            self._editadas[codigo] = (nome, marca)
        return replace(atual, nome=nome, marca=marca)

    def remover(self, codigo: str) -> Loja:
        if codigo in self._criadas:
            return self._criadas.pop(codigo)
        loja = next((x for x in self._do_sistema() if x.id == codigo), None)
        if loja is None or codigo in self._apagadas:
            raise LojaNaoEncontrada
        self._apagadas.add(codigo)
        return loja
