"""Fontes de dados liberadas pelos admins (Administração › Fontes de dados).

Cada objeto é algo que os processos podem ler ou executar:
- do SQL Server da empresa: procedure, view, tabela ou função (os parâmetros e as colunas são
  lidos do próprio banco, nunca digitados);
- uma chamada HTTP (API de outro sistema), com os parâmetros e as colunas informados pelo admin.

Só os objetos habilitados são usados. Guardado no banco pelo armazém (`_PERSISTIR`).
"""

import re
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Literal

TipoUso = Literal["lista", "consulta", "acao", "responsavel"]
TIPOS_USO: tuple[str, ...] = ("lista", "consulta", "acao", "responsavel")
NOME_HTTP = re.compile(r"^[A-Za-z][A-Za-z0-9_.\-]{1,79}$")
MASCARA = "••••••"  # valor de cabeçalho escondido na tela


def agora() -> datetime:
    return datetime.now(UTC)


class RegraFonteViolada(Exception):
    """Mensagem pronta para a tela."""


@dataclass
class ObjetoCatalogo:
    nome: str  # como os processos o chamam (SQL: schema.nome; HTTP: o nome dado pelo admin)
    origem: str  # "sql" ou "http"
    tipo: str  # lista, consulta, acao ou responsavel
    objeto: str = "proc"  # proc, view, tabela ou funcao (HTTP se comporta como proc)
    descricao: str = ""
    parametros: tuple[str, ...] = ()  # sempre com @ (ex.: @filial)
    colunas: tuple[str, ...] = ()  # o que devolve
    habilitado: bool = True
    escalar: bool = False  # função SQL que devolve um valor só (coluna "valor")
    # HTTP
    metodo: str = "POST"
    url: str = ""
    cabecalhos: dict[str, str] = field(default_factory=dict)  # ex.: Authorization (segredo)
    caminho_resposta: str = ""  # onde está a lista na resposta JSON, ex.: "dados.itens"
    atualizado_por: str | None = None
    atualizado_em: datetime = field(default_factory=agora)


class FontesDados:
    _PERSISTIR = ("_objetos",)  # o que vai para o banco

    def __init__(self) -> None:
        self._objetos: dict[str, ObjetoCatalogo] = {}

    def listar(self) -> list[ObjetoCatalogo]:
        return sorted(self._objetos.values(), key=lambda o: (o.origem, o.nome.lower()))

    def obter(self, nome: str) -> ObjetoCatalogo | None:
        return self._objetos.get(nome)

    def habilitados(self) -> dict[str, ObjetoCatalogo]:
        return {n: o for n, o in self._objetos.items() if o.habilitado}

    def gravar(self, obj: ObjetoCatalogo, por: str) -> ObjetoCatalogo:
        if obj.tipo not in TIPOS_USO:
            raise RegraFonteViolada("Uso inválido: lista, consulta, ação ou responsável.")
        anterior = self._objetos.get(obj.nome)
        if anterior and anterior.origem != obj.origem:
            raise RegraFonteViolada(f"Já existe uma fonte chamada {obj.nome}.")
        if obj.origem == "http":
            obj = replace(obj, cabecalhos=_juntar_cabecalhos(anterior, obj.cabecalhos))
        novo = replace(obj, atualizado_por=por, atualizado_em=agora())
        self._objetos[novo.nome] = novo
        return novo

    def remover(self, nome: str) -> None:
        self._objetos.pop(nome, None)


def _juntar_cabecalhos(anterior: ObjetoCatalogo | None, novos: dict[str, str]) -> dict[str, str]:
    """A tela devolve os segredos mascarados: o que veio com a máscara mantém o valor antigo."""
    antigos = anterior.cabecalhos if anterior else {}
    juntos = {}
    for nome, valor in novos.items():
        nome = nome.strip()
        if not nome:
            continue
        juntos[nome] = antigos.get(nome, "") if valor == MASCARA else valor
    return juntos
