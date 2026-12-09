"""Funções: papéis que as pessoas exercem nos processos ("Gerência Regional", "RH").

Uma função é criada na tela Usuários (ou direto no construtor) e tem membros. No desenho do
processo, cada raia é uma função; as atividades da raia vão para os membros dela.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime


def agora() -> datetime:
    return datetime.now(UTC)


@dataclass
class Funcao:
    id: str
    nome: str
    membros: tuple[str, ...] = ()  # logins
    # quem tem a função também tem subfunção (as lojas em que atua), ex.: gerência de loja
    tem_subfuncao: bool = False
    criada_por: str | None = None
    criada_em: datetime = field(default_factory=agora)


class RegraFuncaoViolada(Exception):
    """Operação recusada (mensagem pronta para a tela)."""


class FuncaoNaoEncontrada(Exception):
    pass


def _slug(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "_", sem_acento).strip("_")[:50]
    return s if s and s[0].isalpha() else f"f_{s}"


def _nome_limpo(nome: str) -> str:
    nome = " ".join(nome.split())
    if not 2 <= len(nome) <= 60:
        raise RegraFuncaoViolada("O nome da função precisa ter de 2 a 60 letras.")
    return nome


class RepositorioFuncoesMemoria:
    """Protótipo: funções na memória da API."""

    _PERSISTIR = ("_funcoes",)  # o que vai para o arquivo do protótipo

    def __init__(self, iniciais: list[Funcao] | None = None) -> None:
        self._funcoes: dict[str, Funcao] = {f.id: f for f in iniciais or []}

    def incluir_exemplo(self, f: Funcao) -> None:
        self._funcoes.setdefault(f.id, f)

    def listar(self) -> list[Funcao]:
        return sorted(self._funcoes.values(), key=lambda f: f.nome.lower())

    def obter(self, funcao_id: str) -> Funcao | None:
        return self._funcoes.get(funcao_id)

    def membros(self, funcao_id: str) -> tuple[str, ...]:
        f = self._funcoes.get(funcao_id)
        return f.membros if f else ()

    def _nome_livre(self, nome: str, exceto: str | None = None) -> None:
        if any(f.nome.lower() == nome.lower() and f.id != exceto for f in self._funcoes.values()):
            raise RegraFuncaoViolada(f"Já existe a função “{nome}”.")

    def criar(
        self, nome: str, membros: tuple[str, ...], por: str, tem_subfuncao: bool = False
    ) -> Funcao:
        nome = _nome_limpo(nome)
        self._nome_livre(nome)
        base = _slug(nome)
        fid = base
        for n in range(2, 1000):
            if fid not in self._funcoes:
                break
            fid = f"{base}_{n}"
        f = Funcao(
            id=fid,
            nome=nome,
            membros=tuple(sorted(set(membros))),
            tem_subfuncao=tem_subfuncao,
            criada_por=por,
        )
        self._funcoes[fid] = f
        return f

    def atualizar(
        self,
        funcao_id: str,
        nome: str,
        membros: tuple[str, ...],
        tem_subfuncao: bool | None = None,
    ) -> Funcao:
        f = self._funcoes.get(funcao_id)
        if f is None:
            raise FuncaoNaoEncontrada
        nome = _nome_limpo(nome)
        self._nome_livre(nome, exceto=funcao_id)
        f.nome = nome
        f.membros = tuple(sorted(set(membros)))
        if tem_subfuncao is not None:
            f.tem_subfuncao = tem_subfuncao
        return f

    def remover(self, funcao_id: str) -> None:
        if self._funcoes.pop(funcao_id, None) is None:
            raise FuncaoNaoEncontrada

    def definir_da_pessoa(self, login: str, funcao_ids: tuple[str, ...]) -> None:
        """Coloca a pessoa exatamente nestas funções (e tira das outras)."""
        if set(funcao_ids) - set(self._funcoes):
            raise FuncaoNaoEncontrada
        for f in self._funcoes.values():
            fica = f.id in funcao_ids
            if fica and login not in f.membros:
                f.membros = tuple(sorted({*f.membros, login}))
            elif not fica and login in f.membros:
                f.membros = tuple(m for m in f.membros if m != login)

    def tirar_pessoa(self, login: str) -> None:
        """Quem perde o acesso sai de todas as funções."""
        for f in self._funcoes.values():
            f.membros = tuple(m for m in f.membros if m != login)
