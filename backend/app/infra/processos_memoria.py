"""Protótipo: processos publicados, pedidos e tarefas na memória da API."""

import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.construtor import numeracao
from app.construtor.definicao import Processo
from app.motor.motor import Instancia, Tarefa

_PALAVRAS_VAZIAS = {
    "a", "o", "as", "os", "de", "da", "do", "das", "dos", "para", "pra", "um", "uma",
    "e", "em", "no", "na", "com", "que", "quero", "preciso", "meu", "minha",
}  # fmt: skip


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.lower()


def _termos(texto: str) -> list[str]:
    limpo = "".join(ch if ch.isalnum() else " " for ch in _normalizar(texto))
    return [t for t in limpo.split() if t not in _PALAVRAS_VAZIAS]


@dataclass(frozen=True)
class Publicacao:
    versao: int
    por: str
    em: datetime


@dataclass
class EmailSimulado:
    """E-mail que o sistema mandaria (no protótipo não sai nada: fica guardado para mostrar)."""

    para: list[str]  # "Nome <email>"
    assunto: str
    texto: str
    em: datetime


@dataclass
class EnvioProducao:
    """Pedido para levar a versão de homologação para produção: quem pediu já conta como a
    1ª verificação; falta 1 admin diferente aprovar."""

    versao: int  # a versão (interna) que estava em homologação
    rotulo: str  # o número que ela ganha em produção
    pedido_por: str
    pedido_em: datetime
    mudancas: list[str]
    status: str = "aguardando"  # aguardando, aprovado, recusado ou cancelado
    decidido_por: str | None = None
    decidido_em: datetime | None = None
    motivo: str = ""
    emails: list[EmailSimulado] = field(default_factory=list)


class RepositorioProcessosMemoria:
    """Versões publicadas são imutáveis; o rascunho é a única coisa editável."""

    _PERSISTIR = (  # o que vai para o arquivo do protótipo
        "_versoes",
        "_publicacoes",
        "_rascunhos",
        "_excluidos",
        "_instancias",
        "_proximo_protocolo",
        "_proxima_tarefa",
        "_rotulos",
        "_homologacao",
        "_homologadas",
        "_homologado_em",
        "_envios",
    )

    def __init__(self, processos: list[Processo]) -> None:
        self._versoes: dict[str, list[Processo]] = {p.codigo: [p] for p in processos}
        self._publicacoes: dict[str, list[Publicacao]] = {}
        self._rascunhos: dict[str, Processo] = {}
        self._excluidos: dict[str, Publicacao] = {}  # apagados: somem das telas, pedidos ficam
        self._instancias: dict[str, Instancia] = {}
        self._proximo_protocolo = 510001
        self._proxima_tarefa = 1
        # número que a pessoa vê (5, 5.1, 6…), guardado ao publicar; ver `numeracao.py`
        self._rotulos: dict[str, dict[int, str]] = {}
        # homologação: a versão publicada para teste (só os admins a veem no Workspace) e,
        # para os pedidos de teste antigos, todas as que já passaram por lá
        self._homologacao: dict[str, Processo] = {}
        self._homologadas: dict[str, list[Processo]] = {}
        self._homologado_em: dict[str, Publicacao] = {}
        self._envios: dict[str, list[EnvioProducao]] = {}  # pedidos para ir para produção

    # ----- processos -----

    @property
    def _processos(self) -> dict[str, Processo]:
        """Última versão publicada de cada processo."""
        return {
            codigo: versoes[-1]
            for codigo, versoes in self._versoes.items()
            if codigo not in self._excluidos
        }

    def _visiveis(self, homologacao: bool) -> dict[str, Processo]:
        """Os do ar; com `homologacao` (admins testando), a versão de homologação no lugar."""
        if not homologacao:
            return self._processos
        return self._processos | {
            c: p for c, p in self._homologacao.items() if c not in self._excluidos
        }

    def listar(self, busca: str = "", homologacao: bool = False) -> list[Processo]:
        processos = self._visiveis(homologacao)
        termos = _termos(busca)
        if not termos:
            return sorted(processos.values(), key=lambda p: (p.area, p.nome))
        pontuados = []
        for p in processos.values():
            alvo = _normalizar(
                " ".join([p.codigo, p.codigo.replace(".", ""), p.nome, p.area, p.descricao])
                + " "
                + " ".join(p.palavras_busca)
            )
            pontos = sum(1 for t in termos if t in alvo)
            if pontos:
                pontuados.append((pontos, p))
        return [p for _, p in sorted(pontuados, key=lambda x: (-x[0], x[1].nome))]

    def obter(self, codigo: str, homologacao: bool = False) -> Processo | None:
        if codigo in self._excluidos:
            return None
        if homologacao and codigo in self._homologacao:
            return self._homologacao[codigo]
        versoes = self._versoes.get(codigo)
        return versoes[-1] if versoes else None

    def versoes(self, codigo: str) -> list[Processo]:
        """Todas as versões publicadas, da mais antiga para a mais nova."""
        return [] if codigo in self._excluidos else list(self._versoes.get(codigo, []))

    def obter_versao(self, codigo: str, versao: int) -> Processo | None:
        """Versão publicada ou que passou pela homologação (os pedidos de teste a citam)."""
        todas = self._versoes.get(codigo, []) + self._homologadas.get(codigo, [])
        return next((p for p in todas if p.versao == versao), None)

    def proxima_versao(self, codigo: str) -> int:
        """Número interno seguinte: nunca repete um que já esteve no ar ou em homologação."""
        todas = self._versoes.get(codigo, []) + self._homologadas.get(codigo, [])
        return max((p.versao for p in todas), default=0) + 1

    def publicacoes(self, codigo: str) -> list[Publicacao]:
        return list(self._publicacoes.get(codigo, []))

    # ----- rascunhos (construtor) -----

    def rascunho(self, codigo: str) -> Processo | None:
        return self._rascunhos.get(codigo)

    def codigos(self) -> set[str]:
        return (set(self._versoes) | set(self._rascunhos) | set(self._homologacao)) - set(
            self._excluidos
        )

    def codigo_usado(self, codigo: str) -> bool:
        """Em uso por um processo ativo ou por um apagado que tem pedidos no histórico."""
        return any(
            codigo in d
            for d in (self._versoes, self._rascunhos, self._homologacao, self._excluidos)
        )

    def codigo_apagado(self, codigo: str) -> bool:
        """O código é de um processo apagado que deixou pedidos (por isso não volta a ser usado)."""
        return codigo in self._excluidos

    def excluir(self, codigo: str, por: str, em: datetime) -> None:
        self._rascunhos.pop(codigo, None)
        self._homologacao.pop(codigo, None)
        self._cancelar_envio(codigo, por, em)
        if self.instancias_do_processo(codigo):
            # os pedidos antigos continuam citando o código: ele fica reservado
            self._excluidos[codigo] = Publicacao(0, por, em)
            return
        # nunca teve pedido: some de vez e o código fica livre para um processo novo
        self._versoes.pop(codigo, None)
        self._publicacoes.pop(codigo, None)
        self._homologadas.pop(codigo, None)
        self._envios.pop(codigo, None)

    def incluir_exemplo(self, p: Processo) -> bool:
        """Processo de exemplo novo, para quem já tinha o arquivo do protótipo de antes dele.
        Não volta se o código já foi usado (inclusive por um processo apagado com pedidos)."""
        if self.codigo_usado(p.codigo):
            return False
        self._versoes[p.codigo] = [p]
        return True

    def salvar_rascunho(self, p: Processo) -> Processo:
        p = p.model_copy(update={"versao": self.proxima_versao(p.codigo)})
        self._rascunhos[p.codigo] = p
        return p

    def apagar_versao(self, codigo: str, versao: int) -> None:
        """Só para versão sem pedidos (quem chama confere). Se era a do ar, a anterior volta."""
        self._versoes[codigo] = [p for p in self._versoes.get(codigo, []) if p.versao != versao]
        self._publicacoes[codigo] = [
            x for x in self._publicacoes.get(codigo, []) if x.versao != versao
        ]
        rascunho = self._rascunhos.get(codigo)
        if rascunho is not None:  # o rascunho fica com o número seguinte
            self._rascunhos[codigo] = rascunho.model_copy(
                update={"versao": self.proxima_versao(codigo)}
            )

    def descartar_rascunho(self, codigo: str) -> None:
        self._rascunhos.pop(codigo, None)

    def rotulo(self, codigo: str, versao: int) -> str:
        """Número da versão como a pessoa vê (5, 5.1…)."""
        guardado = self._rotulos.get(codigo, {}).get(versao)
        if guardado:
            return guardado
        return numeracao.em_sequencia(self._versoes.get(codigo, [])).get(versao, str(versao))

    def rotulo_do_rascunho(self, codigo: str, rascunho: Processo) -> str:
        """O número que o rascunho vai ganhar ao publicar (depende de o fluxo ter mudado)."""
        versoes = self._versoes.get(codigo, [])
        anterior = versoes[-1] if versoes else None
        rotulo_anterior = self.rotulo(codigo, anterior.versao) if anterior else None
        return numeracao.proximo(anterior, rotulo_anterior, rascunho)

    def publicar(self, codigo: str, por: str, em: datetime) -> Processo:
        """Direto para o ar (usado pela aprovação da produção e pelos dados de exemplo)."""
        p = self._rascunhos.pop(codigo)
        return self._no_ar(p, por, em)

    def _no_ar(self, p: Processo, por: str, em: datetime) -> Processo:
        codigo = p.codigo
        self._rotulos.setdefault(codigo, {})[p.versao] = self.rotulo_do_rascunho(codigo, p)
        self._versoes.setdefault(codigo, []).append(p.model_copy(deep=True))
        self._publicacoes.setdefault(codigo, []).append(Publicacao(p.versao, por, em))
        return p

    # ----- homologação e envio para produção -----

    def homologacao(self, codigo: str) -> Processo | None:
        return None if codigo in self._excluidos else self._homologacao.get(codigo)

    def homologado_em(self, codigo: str) -> Publicacao | None:
        return self._homologado_em.get(codigo)

    def publicar_em_homologacao(self, codigo: str, por: str, em: datetime) -> Processo:
        """O rascunho vira a versão de homologação (troca a que estava lá, que fica guardada
        para os pedidos de teste dela) e um pedido de produção em aberto é cancelado."""
        p = self._rascunhos.pop(codigo).model_copy(deep=True)
        self._cancelar_envio(codigo, por, em, "Uma versão nova foi publicada na homologação.")
        self._homologacao[codigo] = p
        self._homologadas.setdefault(codigo, []).append(p)
        self._homologado_em[codigo] = Publicacao(p.versao, por, em)
        return p

    def testes_na_homologacao(self, codigo: str) -> int:
        """Pedidos criados na versão que está em homologação (a regra pede pelo menos 1)."""
        h = self._homologacao.get(codigo)
        if h is None:
            return 0
        return sum(1 for i in self.instancias_do_processo(codigo) if i.versao_processo == h.versao)

    def envios(self, codigo: str) -> list[EnvioProducao]:
        """Do mais novo para o mais antigo."""
        return list(reversed(self._envios.get(codigo, [])))

    def envio_aberto(self, codigo: str) -> EnvioProducao | None:
        return next((e for e in self.envios(codigo) if e.status == "aguardando"), None)

    def pedir_producao(
        self, codigo: str, por: str, em: datetime, mudancas: list[str]
    ) -> EnvioProducao:
        h = self._homologacao[codigo]
        envio = EnvioProducao(
            versao=h.versao,
            rotulo=self.rotulo_do_rascunho(codigo, h),
            pedido_por=por,
            pedido_em=em,
            mudancas=mudancas,
        )
        self._envios.setdefault(codigo, []).append(envio)
        return envio

    def decidir_envio(
        self, codigo: str, aprovado: bool, por: str, em: datetime, motivo: str = ""
    ) -> tuple[EnvioProducao, Processo | None]:
        """Aprovado: a versão de homologação vai para o ar. Recusado: fica na homologação."""
        envio = self.envio_aberto(codigo)
        assert envio is not None
        envio.status = "aprovado" if aprovado else "recusado"
        envio.decidido_por, envio.decidido_em, envio.motivo = por, em, motivo
        if not aprovado:
            return envio, None
        p = self._homologacao.pop(codigo)
        self._homologado_em.pop(codigo, None)
        return envio, self._no_ar(p, envio.pedido_por, em)

    def _cancelar_envio(self, codigo: str, por: str, em: datetime, motivo: str = "") -> None:
        envio = self.envio_aberto(codigo)
        if envio is not None:
            envio.status = "cancelado"
            envio.decidido_por, envio.decidido_em, envio.motivo = por, em, motivo

    def cancelar_envio(self, codigo: str, por: str, em: datetime) -> None:
        self._cancelar_envio(codigo, por, em, "Cancelado por quem pediu.")

    # ----- pedidos -----

    def nova_instancia(
        self, processo: Processo, solicitante: str, dados: dict[str, Any], agora: datetime
    ) -> Instancia:
        h = self._homologacao.get(processo.codigo)
        inst = Instancia(
            protocolo=str(self._proximo_protocolo),
            processo=processo.codigo,
            versao_processo=processo.versao,
            solicitante=solicitante,
            dados=dados,
            criada_em=agora,
            teste=h is not None and h.versao == processo.versao,  # pedido da homologação
        )
        self._proximo_protocolo += 1
        self._instancias[inst.protocolo] = inst
        return inst

    def novo_id_tarefa(self) -> int:
        tid = self._proxima_tarefa
        self._proxima_tarefa += 1
        return tid

    def instancia(self, protocolo: str) -> Instancia | None:
        return self._instancias.get(protocolo)

    def instancias_de(self, login: str) -> list[Instancia]:
        return sorted(
            (i for i in self._instancias.values() if i.solicitante == login),
            key=lambda i: i.criada_em,
            reverse=True,
        )

    def todas_instancias(self) -> list[Instancia]:
        return list(self._instancias.values())

    def instancias_do_processo(self, codigo: str) -> list[Instancia]:
        return [i for i in self._instancias.values() if i.processo == codigo]

    def tarefas_abertas_de(self, login: str) -> list[tuple[Tarefa, Instancia]]:
        return [
            (t, i)
            for i in self._instancias.values()
            for t in i.tarefas
            if t.status == "aberta" and login in t.responsaveis
        ]

    def tarefa(self, tarefa_id: int) -> tuple[Tarefa, Instancia] | None:
        for i in self._instancias.values():
            for t in i.tarefas:
                if t.id == tarefa_id:
                    return t, i
        return None
