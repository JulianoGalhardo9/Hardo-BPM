"""Definição de um processo: dados de catálogo, formulário, etapas e ligações entre elas."""

from enum import StrEnum
from typing import Any, Literal

from pydantic import Field

from app.formularios.esquema import Formulario, Modelo


class TipoEtapa(StrEnum):
    INICIO = "inicio"
    APROVACAO = "aprovacao"
    TAREFA = "tarefa"
    REGRA = "regra"
    AUTOMACAO = "automacao"
    AVISO = "aviso"
    # inicia um pedido de outro processo (ex.: RH.01 abre o RH.03) e segue
    SUBPROCESSO = "subprocesso"
    FIM = "fim"


class AcessoCampo(StrEnum):
    """O que a etapa faz com um campo do formulário."""

    OCULTO = "oculto"  # não aparece
    LEITURA = "leitura"  # aparece só para ver
    EDITAVEL = "editavel"  # a pessoa pode preencher
    OBRIGATORIO = "obrigatorio"  # a pessoa precisa preencher


class TipoResponsavel(StrEnum):
    FUNCAO = "funcao"  # membros de uma função cadastrada na tela Usuários
    SOLICITANTE = "solicitante"  # quem abriu o pedido
    GERENTE_LOJA = "gerente_loja"  # gerente(s) da loja informada num campo do pedido
    USUARIOS = "usuarios"  # pessoas escolhidas
    PROCEDURE = "procedure"  # uma procedure devolve os logins
    GRUPO = "grupo"  # grupo do AD


class Responsavel(Modelo):
    descricao: str  # como aparece para o usuário: "Gerência comercial"
    tipo: TipoResponsavel | None = None  # vazio = deduzido (procedure ou grupo)
    procedure: str | None = None
    parametros: dict[str, str] = {}
    grupo: str | None = None
    usuarios: list[str] = []
    # campo do formulário com a loja do pedido: gerente_loja, ou função com subfunção
    # (aí a tarefa vai só para os membros que têm a loja)
    campo_loja: str | None = None
    funcao: str | None = None  # para funcao: id da função

    def tipo_efetivo(self) -> TipoResponsavel | None:
        if self.tipo:
            return self.tipo
        if self.funcao:
            return TipoResponsavel.FUNCAO
        if self.procedure:
            return TipoResponsavel.PROCEDURE
        if self.grupo:
            return TipoResponsavel.GRUPO
        return None


class Raia(Modelo):
    """Raia (lane) do desenho: um papel no processo e quem o exerce."""

    id: str
    nome: str
    responsavel: Responsavel | None = None


class Posicao(Modelo):
    x: float
    y: float


class Etapa(Modelo):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,59}$")
    tipo: TipoEtapa
    titulo: str
    responsavel: Responsavel | None = None
    prazo_dias_uteis: int | None = Field(default=None, ge=0, le=60)
    procedure: str | None = None
    parametros: dict[str, str] = {}
    # etapa de regra: condição e para onde ir (ids de etapa)
    se: dict[str, Any] | None = None
    entao: str | None = None
    senao: str | None = None
    posicao: Posicao | None = None  # só para o desenho no construtor
    # campos que a etapa mostra ou pede (id do campo -> acesso). No início, o que não está
    # aqui segue o formulário; nas atividades humanas, o que não está aqui fica só para ver.
    campos: dict[str, AcessoCampo] = {}
    # atividade humana com prazo: vencido o prazo, a tarefa sai de quem estava e o pedido
    # segue para esta etapa (escalonamento). Vazio = só marca atraso.
    ao_vencer: str | None = None
    # aprovação: reprovar vai para esta etapa (ex.: corrigir pendências, avisar o cancelamento)
    # em vez de encerrar o pedido como reprovado
    ao_reprovar: str | None = None
    # iniciar processo: código do processo aberto; `parametros` = campo de lá -> dado daqui
    processo_destino: str | None = None


class TabelaExportacao(Modelo):
    """Uma tabela de destino: nome e, para cada dado do pedido, a coluna que o recebe.

    Chaves de `colunas`: id do campo (ou da coluna da tabela de itens) ou um dado do
    sistema: $protocolo, $processo, $criado_em, $status e $linha (nº da linha dos itens).
    Coluna vazia = o dado não é exportado.
    """

    tabela: str = ""
    colunas: dict[str, str] = {}


class Exportacao(Modelo):
    """Exportar dados da transação: grava o pedido em tabelas do banco a cada mudança."""

    habilitada: bool = False
    # insert_update: uma linha por pedido, atualizada a cada mudança (chave = protocolo)
    # multiplos_inserts: uma linha nova a cada mudança (histórico)
    estrategia: Literal["insert_update", "multiplos_inserts"] = "insert_update"
    transacao: TabelaExportacao = TabelaExportacao()
    formulario: TabelaExportacao = TabelaExportacao()
    itens: dict[str, TabelaExportacao] = {}  # id do campo tabela -> destino das linhas


class Processo(Modelo):
    codigo: str = Field(pattern=r"^[A-Z]{2,5}\.\d{2}$")  # ex.: TI.01, FIN.01
    nome: str = Field(min_length=3, max_length=120)
    area: str = Field(min_length=1, max_length=60)
    descricao: str = ""
    palavras_busca: list[str] = []
    versao: int = 1
    formulario: Formulario
    etapas: list[Etapa]
    # setas do desenho: [de, para]. Vazio = segue a ordem da lista de etapas.
    transicoes: list[tuple[str, str]] = []
    # desenho BPMN 2.0 (XML) feito no construtor; as etapas acima são derivadas dele
    bpmn: str | None = None
    raias: list[Raia] = []
    exportacao: Exportacao = Exportacao()
    # função que pode cancelar qualquer pedido (o "cancelamento forçado"; ex.: RH Rescisão)
    funcao_cancelar: str | None = None

    def inicios(self) -> list[Etapa]:
        return [e for e in self.etapas if e.tipo == TipoEtapa.INICIO]

    def etapa(self, etapa_id: str) -> Etapa | None:
        return next((e for e in self.etapas if e.id == etapa_id), None)

    def proxima(self, etapa_id: str) -> str | None:
        """Etapa seguinte pela seta (ou pela ordem da lista, se não houver setas)."""
        if self.transicoes:
            return next((para for de, para in self.transicoes if de == etapa_id), None)
        ids = [e.id for e in self.etapas]
        i = ids.index(etapa_id)
        return ids[i + 1] if i + 1 < len(ids) else None

    def saidas(self, etapa_id: str) -> list[str]:
        """Todos os destinos possíveis a partir de uma etapa (seta + desvios da regra)."""
        e = self.etapa(etapa_id)
        destinos = [d for d in [self.proxima(etapa_id)] if d]
        if e and e.tipo == TipoEtapa.REGRA:
            destinos += [d for d in (e.entao, e.senao) if d]
        if e:
            destinos += [d for d in (e.ao_reprovar, e.ao_vencer) if d]
        return list(dict.fromkeys(destinos))

    def etapas_em_ordem(self) -> list[Etapa]:
        """Etapas na ordem do fluxo (seguindo as setas a partir do início), com os fins por
        último. A lista `etapas` fica na ordem em que as formas foram criadas no desenho,
        que não serve para mostrar ao usuário."""
        vistas: list[str] = []
        fila = [e.id for e in self.inicios()]
        while fila:
            atual = fila.pop(0)
            if atual in vistas or self.etapa(atual) is None:
                continue
            vistas.append(atual)
            fila += [d for d in self.saidas(atual) if d not in vistas]
        ordem = vistas + [e.id for e in self.etapas if e.id not in vistas]  # soltas no fim
        etapas = [e for i in ordem if (e := self.etapa(i)) is not None]
        return [e for e in etapas if e.tipo != TipoEtapa.FIM] + [
            e for e in etapas if e.tipo == TipoEtapa.FIM
        ]
