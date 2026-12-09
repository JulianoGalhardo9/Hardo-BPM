"""Esquema dos formulários: passos, campos, listas por procedure e preenchimento automático."""

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class Modelo(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    def __setstate__(self, state: dict[Any, Any]) -> None:
        """Dados do protótipo gravados antes de um campo novo existir: o campo ganha o padrão."""
        super().__setstate__(state)
        for nome, info in type(self).model_fields.items():
            if nome not in self.__dict__ and not info.is_required():
                self.__dict__[nome] = info.get_default(call_default_factory=True)


class TipoCampo(StrEnum):
    TEXTO = "texto"
    TEXTO_LONGO = "texto_longo"
    NUMERO = "numero"
    DATA = "data"
    ESCOLHA_UNICA = "escolha_unica"
    ESCOLHA_MULTIPLA = "escolha_multipla"
    # "Objeto de banco de dados" na tela: lê uma procedure, view, tabela ou função e mostra
    # o resultado como lista de opções, texto ou número (ver FonteLista.exibicao)
    LISTA = "lista"
    ANEXO = "anexo"
    TABELA = "tabela"
    INFORMATIVO = "informativo"
    # "Objeto de banco de dados" que aparece como botão: chama a procedure (ou função) e
    # preenche outros campos com a resposta (ex.: botão "Validar CPF")
    CONSULTA = "consulta"


class TipoObjeto(StrEnum):
    """De onde o objeto de banco de dados lê. Só leitura: nada aqui grava no banco."""

    PROC = "proc"
    VIEW = "view"
    TABELA = "tabela"
    FUNCAO = "funcao"


class Exibicao(StrEnum):
    """Como o objeto de banco de dados aparece no formulário (o botão é o tipo CONSULTA)."""

    LISTA = "lista"  # escolher uma opção
    TEXTO = "texto"  # valor lido sozinho, só para ver
    NUMERO = "numero"


class Opcao(Modelo):
    valor: str
    rotulo: str


class FiltroObjeto(Modelo):
    """Filtro de retorno de view ou tabela: `coluna op valor`, com o valor vindo de um componente
    (`campo`) ou fixo (`valor`). No MVP vira `WHERE coluna = ?`, com a coluna conferida."""

    coluna: str
    op: Literal["=", "!=", "contem"] = "="
    campo: str | None = None
    valor: str | None = None


class FonteLista(Modelo):
    """O objeto de banco de dados de um campo do tipo lista ou consulta.

    View e tabela: só o nome e a coluna. Procedure e função também ligam a entrada (IN, os
    parâmetros) e a saída (OUT, as colunas devolvidas) a componentes do formulário.
    """

    objeto: TipoObjeto = TipoObjeto.PROC
    procedure: str  # nome do objeto (procedure, view, tabela ou função)
    # coluna que vai para o próprio componente; vazia na lista de procedure = colunas id e rotulo
    coluna: str | None = None
    exibicao: Exibicao = Exibicao.LISTA  # só no tipo lista
    # IN: parâmetro -> id do campo cujo valor é enviado
    parametros: dict[str, str] = {}
    # OUT: coluna devolvida -> id do campo que ela preenche sozinha
    preenche: dict[str, str] = {}
    # view e tabela: só as linhas que passam em todos os filtros (opcional)
    filtros: list[FiltroObjeto] = []

    @property
    def saidas(self) -> dict[str, str]:
        """OUT já ligados a um componente (linha sem componente ainda fica de fora)."""
        return {coluna: campo for coluna, campo in self.preenche.items() if campo}

    @property
    def le_parametros(self) -> bool:
        return self.objeto in (TipoObjeto.PROC, TipoObjeto.FUNCAO)


class ValorCondicional(Modelo):
    """Regra de valor automático: quando `se` for verdadeira, o componente recebe `valor`."""

    se: dict[str, Any]
    valor: Any


class Campo(Modelo):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,59}$")
    tipo: TipoCampo
    rotulo: str
    ajuda: str | None = None
    obrigatorio: bool = False
    somente_leitura: bool = False
    # valor padrão; "$solicitante.nome", "$solicitante.login" e "$hoje" vêm do sistema
    padrao: Any = None
    opcoes: list[Opcao] = []
    lista: FonteLista | None = None
    mostrar_quando: dict[str, Any] | None = None
    # valor que depende de outra resposta (ex.: Cor = verde -> 120 reais); vale a primeira que bater
    valores_por_condicao: list[ValorCondicional] = []
    # largura na tela larga: 1 = 1/3, 4 = 1/2, 2 = 2/3, 3 = inteira
    # (o 4 veio depois, por isso fora de ordem)
    largura: int = Field(default=1, ge=1, le=4)
    texto: str | None = None  # conteúdo do campo informativo
    # texto curto com formato: 0 = número, A = letra, * = os dois (ex.: CPF "000.000.000-00")
    mascara: str | None = None
    # data: limites em dias a partir de hoje (0 = hoje, 1 = amanhã, 30 = daqui a 30 dias)
    data_min: int | None = Field(default=None, ge=-3650, le=3650)
    data_max: int | None = Field(default=None, ge=-3650, le=3650)
    colunas: list["Campo"] = []  # campo do tipo tabela: colunas de cada linha


class Secao(Modelo):
    titulo: str | None = None
    campos: list[Campo]


class Passo(Modelo):
    titulo: str
    secoes: list[Secao]

    def campos(self) -> list[Campo]:
        return [c for s in self.secoes for c in s.campos]


class Formulario(Modelo):
    passos: list[Passo]

    def campos(self) -> list[Campo]:
        return [c for p in self.passos for c in p.campos()]
