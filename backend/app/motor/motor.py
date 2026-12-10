"""Motor de execução: avança um pedido etapa por etapa a partir da definição da versão.

Python puro: não conhece FastAPI nem banco. Recebe por injeção o executor de procedures
e o relógio. Etapas humanas viram Tarefa com prazo; regras são avaliadas na hora;
automações chamam o executor e o resultado fica no histórico.

No protótipo as automações rodam na hora (sem fila/worker). No MVP vão para a fila
com retentativa, como descrito no CLAUDE.md.
"""

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Protocol

from app.construtor.definicao import Etapa, Processo, TipoEtapa, TipoResponsavel
from app.formularios.condicoes import avaliar

# ---------- interfaces injetadas ----------


class ExecutorProcedure(Protocol):
    def executar(self, nome: str, parametros: Mapping[str, Any]) -> list[dict[str, Any]]: ...


Relogio = Callable[[], datetime]


# ---------- estado de um pedido ----------


class Status:
    EM_ANDAMENTO = "em_andamento"
    CONCLUIDA = "concluida"
    REPROVADA = "reprovada"
    ERRO_AUTOMACAO = "erro_automacao"
    CANCELADA = "cancelada"


@dataclass
class Evento:
    em: datetime
    tipo: str  # enviado, tarefa, aprovado, reprovado, automacao, erro, concluido, comentario
    titulo: str
    detalhe: str | None = None
    usuario: str | None = None
    etapa_id: str | None = None


@dataclass
class Tarefa:
    id: int
    protocolo: str
    etapa_id: str
    titulo: str
    responsaveis: tuple[str, ...]
    responsavel_descricao: str
    criada_em: datetime
    prazo: date | None
    # aberta, concluida, cancelada (o pedido foi cancelado), vencida (o prazo venceu e o
    # pedido seguiu para outra etapa)
    status: str = "aberta"
    decisao: str | None = None  # aprovado, reprovado, concluido
    observacao: str | None = None
    concluida_por: str | None = None
    concluida_em: datetime | None = None
    versao: int = 1  # sobe a cada mudança (equivale ao rowversion do MVP)
    # tarefa de função com várias pessoas: quem a pegou para si (as outras só veem quem pegou)
    pegada_por: str | None = None
    pegada_em: datetime | None = None

    @property
    def compartilhada(self) -> bool:
        """Cai para mais de uma pessoa: precisa ser pegada antes de decidir."""
        return len(self.responsaveis) > 1

    def com_quem(self) -> tuple[str, ...]:
        """Quem pode agir agora: quem pegou, ou todos os responsáveis."""
        return (self.pegada_por,) if self.pegada_por else self.responsaveis


@dataclass
class Execucao:
    """Uma chamada de procedure de automação (no MVP, a tabela ExecucaoAutomacao)."""

    em: datetime
    etapa_id: str
    etapa_titulo: str
    procedure: str
    parametros: dict[str, Any]
    sucesso: bool
    linhas: list[dict[str, Any]] = field(default_factory=list)
    erro: str | None = None
    duracao_ms: int = 0


@dataclass
class Instancia:
    protocolo: str
    processo: str
    versao_processo: int
    solicitante: str
    dados: dict[str, Any]
    criada_em: datetime
    status: str = Status.EM_ANDAMENTO
    etapa_atual: str | None = None
    concluida_em: datetime | None = None
    eventos: list[Evento] = field(default_factory=list)
    tarefas: list[Tarefa] = field(default_factory=list)
    execucoes: list[Execucao] = field(default_factory=list)
    teste: bool = False  # criado na versão de homologação, para testar o processo
    inicio: str | None = None  # por qual início o pedido foi aberto (processo com mais de um)
    # etapas por onde o pedido passou, em ordem (pares seguidos = setas percorridas)
    caminho: tuple[str, ...] = ()

    def tarefa_aberta(self) -> Tarefa | None:
        return next((t for t in self.tarefas if t.status == "aberta"), None)

    def _impressao(self) -> tuple[Any, ...]:
        """Muda sempre que o pedido muda (o motor registra um evento ou sobe a versão da
        tarefa a cada ação): quem guarda os pedidos só regrava o que mudou."""
        tarefas = tuple((t.id, t.versao, t.status, t.pegada_por) for t in self.tarefas)
        return (
            self.status,
            self.etapa_atual,
            len(self.eventos),
            len(self.execucoes),
            len(self.caminho),
            self.teste,
            tarefas,
        )


class DecisaoInvalida(Exception):
    """Mensagem pronta para a tela."""


class TarefaJaConcluida(Exception):
    pass


class TarefaPegada(Exception):
    """Outra pessoa da função pegou a tarefa."""

    def __init__(self, login: str) -> None:
        super().__init__(login)
        self.login = login


# ---------- prazos ----------


def somar_dias_uteis(inicio: date, dias: int, feriados: frozenset[date] = frozenset()) -> date:
    atual = inicio
    restantes = dias
    while restantes > 0:
        atual += timedelta(days=1)
        if atual.weekday() < 5 and atual not in feriados:
            restantes -= 1
    return atual


# ---------- motor ----------

ETAPAS_HUMANAS = (TipoEtapa.APROVACAO, TipoEtapa.TAREFA)
LIMITE_PASSOS = 200  # proteção contra laço infinito em regras mal desenhadas


class Motor:
    def __init__(
        self,
        executor: ExecutorProcedure,
        relogio: Relogio,
        novo_id_tarefa: Callable[[], int],
        feriados: frozenset[date] = frozenset(),
        membros_do_grupo: Callable[[str], tuple[str, ...]] = lambda _g: (),
        membros_da_funcao: Callable[[str], tuple[str, ...]] = lambda _f: (),
        gerentes_da_loja: Callable[[str], tuple[str, ...]] = lambda _l: (),
        ao_mudar: Callable[[Processo, "Instancia"], None] = lambda _p, _i: None,
        ao_criar_tarefa: Callable[["Tarefa", "Instancia"], None] = lambda _t, _i: None,
        ao_encerrar_por_erro: Callable[["Instancia"], None] = lambda _i: None,
        iniciar_processo: Callable[[str, dict[str, Any], "Instancia"], str | None] = (
            lambda _c, _d, _i: None
        ),
    ) -> None:
        # etapa "iniciar processo": abre o pedido do outro processo e devolve o protocolo
        # (None = o processo não existe, não está publicado ou fecharia um laço; a etapa só
        # fica no histórico)
        self._iniciar_processo = iniciar_processo
        # avisa quem pediu que o pedido foi encerrado por erro
        self._ao_encerrar_por_erro = ao_encerrar_por_erro
        # avisa os responsáveis (no protótipo, o aviso dentro do sistema; no MVP, também e-mail)
        self._ao_criar_tarefa = ao_criar_tarefa
        # chamado depois de cada mudança do pedido (ex.: exportar os dados da transação)
        self._ao_mudar = ao_mudar
        self._membros = membros_do_grupo
        self._membros_funcao = membros_da_funcao
        self._gerentes = gerentes_da_loja
        self._executor = executor
        self._agora = relogio
        self._novo_id = novo_id_tarefa
        self._feriados = feriados

    # ----- entrada -----

    def iniciar(self, processo: Processo, inst: Instancia, inicio: str | None = None) -> None:
        """`inicio`: qual início usar, quando o processo tem mais de um (padrão: o primeiro)."""
        inst.eventos.append(
            Evento(self._agora(), "enviado", "Solicitação enviada", usuario=inst.solicitante)
        )
        inicios = [e.id for e in processo.inicios()]
        if inicio is not None and inicio not in inicios:
            raise DecisaoInvalida("Este início não existe no processo.")
        inicio = inicio or (inicios[0] if inicios else None)
        inst.inicio = inicio
        if inicio:
            inst.caminho = (inicio,)
        primeira = processo.proxima(inicio) if inicio else processo.etapas[0].id
        self._avancar(processo, inst, primeira)
        self._ao_mudar(processo, inst)

    def decidir(
        self,
        processo: Processo,
        inst: Instancia,
        tarefa_id: int,
        decisao: str,
        observacao: str | None,
        usuario: str,
        versao_lida: int,
        dados: Mapping[str, Any] | None = None,
    ) -> None:
        """`dados`: os campos que a pessoa preencheu nesta etapa (já conferidos pela API)."""
        tarefa = next((t for t in inst.tarefas if t.id == tarefa_id), None)
        if tarefa is None:
            raise DecisaoInvalida("Tarefa não encontrada.")
        if tarefa.status != "aberta":
            raise TarefaJaConcluida
        if usuario not in tarefa.responsaveis:
            raise DecisaoInvalida("Esta tarefa não está com você.")
        if tarefa.pegada_por and tarefa.pegada_por != usuario:
            raise TarefaPegada(tarefa.pegada_por)
        if tarefa.versao != versao_lida:
            raise TarefaJaConcluida
        if tarefa.compartilhada and not tarefa.pegada_por:
            raise DecisaoInvalida("Pegue a tarefa para você antes de decidir.")
        etapa = processo.etapa(tarefa.etapa_id)
        if etapa is None:
            raise DecisaoInvalida("Etapa não existe nesta versão do processo.")
        validas = {"aprovado", "reprovado"} if etapa.tipo == TipoEtapa.APROVACAO else {"concluido"}
        if decisao not in validas:
            raise DecisaoInvalida("Decisão inválida.")
        obs = (observacao or "").strip() or None
        if decisao == "reprovado" and not obs:
            raise DecisaoInvalida("Para reprovar, informe o motivo.")

        agora = self._agora()
        tarefa.status = "concluida"
        tarefa.decisao = decisao
        tarefa.observacao = obs
        tarefa.concluida_por = usuario
        tarefa.concluida_em = agora
        tarefa.versao += 1
        if dados:
            inst.dados.update(dados)

        if decisao == "reprovado":
            fim = "devolvido" if etapa.ao_reprovar else "reprovado"
            inst.eventos.append(
                Evento(agora, "reprovado", f"{etapa.titulo}: {fim}", obs, usuario, etapa.id)
            )
            if etapa.ao_reprovar:
                self._avancar(processo, inst, etapa.ao_reprovar)
            else:
                self._encerrar(inst, Status.REPROVADA, "Solicitação reprovada")
            self._ao_mudar(processo, inst)
            return
        titulo = f"{etapa.titulo}: aprovado" if decisao == "aprovado" else f"{etapa.titulo}: feito"
        inst.eventos.append(Evento(agora, "aprovado", titulo, obs, usuario, etapa.id))
        self._avancar(processo, inst, processo.proxima(etapa.id))
        self._ao_mudar(processo, inst)

    def vencer_prazo(
        self, processo: Processo, inst: Instancia, hoje: date, forcar: bool = False
    ) -> bool:
        """Prazo vencido numa etapa com "se o prazo vencer": a tarefa sai de quem estava e o
        pedido segue para a etapa indicada. `forcar` (só para demonstrar) não olha a data.

        Devolve se o pedido mudou.
        """
        if inst.status != Status.EM_ANDAMENTO:
            return False
        tarefa = inst.tarefa_aberta()
        etapa = processo.etapa(tarefa.etapa_id) if tarefa else None
        if tarefa is None or etapa is None or not etapa.ao_vencer:
            return False
        if not forcar and (tarefa.prazo is None or tarefa.prazo >= hoje):
            return False
        destino = processo.etapa(etapa.ao_vencer)
        agora = self._agora()
        tarefa.status = "vencida"
        tarefa.concluida_em = agora
        tarefa.versao += 1
        inst.eventos.append(
            Evento(
                agora,
                "vencido",
                f"{etapa.titulo}: prazo vencido",
                f"Seguiu para “{destino.titulo}”." if destino else None,
                etapa_id=etapa.id,
            )
        )
        self._avancar(processo, inst, etapa.ao_vencer)
        self._ao_mudar(processo, inst)
        return True

    def _tarefa_aberta(self, inst: Instancia, tarefa_id: int, versao_lida: int) -> Tarefa:
        tarefa = next((t for t in inst.tarefas if t.id == tarefa_id), None)
        if tarefa is None:
            raise DecisaoInvalida("Tarefa não encontrada.")
        if tarefa.status != "aberta":
            raise TarefaJaConcluida
        if tarefa.versao != versao_lida:
            if tarefa.pegada_por:
                raise TarefaPegada(tarefa.pegada_por)
            raise TarefaJaConcluida
        return tarefa

    def pegar(self, inst: Instancia, tarefa_id: int, usuario: str, versao_lida: int) -> None:
        """Pegar para mim: as outras pessoas da função param de poder agir (veem quem pegou)."""
        tarefa = self._tarefa_aberta(inst, tarefa_id, versao_lida)
        if usuario not in tarefa.responsaveis:
            raise DecisaoInvalida("Esta tarefa não está com você.")
        if tarefa.pegada_por:
            raise TarefaPegada(tarefa.pegada_por)
        agora = self._agora()
        tarefa.pegada_por = usuario
        tarefa.pegada_em = agora
        tarefa.versao += 1
        inst.eventos.append(
            Evento(
                agora, "pegou", f"{tarefa.titulo}: pegou para si", None, usuario, tarefa.etapa_id
            )
        )

    def devolver(
        self,
        inst: Instancia,
        tarefa_id: int,
        usuario: str,
        versao_lida: int,
        forcar: bool = False,
    ) -> str:
        """Abandonar: a tarefa volta para todos da função. `forcar`: um admin libera a de outro.

        Devolve o login de quem estava com ela.
        """
        tarefa = self._tarefa_aberta(inst, tarefa_id, versao_lida)
        if not tarefa.pegada_por:
            raise DecisaoInvalida("Ninguém pegou esta tarefa.")
        if tarefa.pegada_por != usuario and not forcar:
            raise TarefaPegada(tarefa.pegada_por)
        quem = tarefa.pegada_por
        agora = self._agora()
        tarefa.pegada_por = None
        tarefa.pegada_em = None
        tarefa.versao += 1
        titulo = (
            f"{tarefa.titulo}: devolvida para a função"
            if quem == usuario
            else f"{tarefa.titulo}: liberada (estava com outra pessoa)"
        )
        inst.eventos.append(Evento(agora, "devolveu", titulo, None, usuario, tarefa.etapa_id))
        return quem

    def cancelar(self, processo: Processo, inst: Instancia, usuario: str, motivo: str) -> None:
        """Encerra o pedido sem concluir; as tarefas abertas saem da lista de quem as tinha."""
        if inst.status != Status.EM_ANDAMENTO:
            raise DecisaoInvalida("Este pedido já foi encerrado e não pode ser cancelado.")
        motivo = motivo.strip()
        if not motivo:
            raise DecisaoInvalida("Para cancelar, escreva o motivo.")
        agora = self._agora()
        for t in inst.tarefas:
            if t.status == "aberta":
                t.status = "cancelada"
                t.versao += 1
        inst.status = Status.CANCELADA
        inst.etapa_atual = None
        inst.concluida_em = agora
        inst.eventos.append(Evento(agora, "cancelado", "Solicitação cancelada", motivo, usuario))
        self._ao_mudar(processo, inst)

    # ----- avanço -----

    def _avancar(self, processo: Processo, inst: Instancia, etapa_id: str | None) -> None:
        for _ in range(LIMITE_PASSOS):
            etapa = processo.etapa(etapa_id) if etapa_id else None
            if etapa is None:
                self._encerrar(inst, Status.CONCLUIDA, "Solicitação concluída")
                return
            inst.etapa_atual = etapa.id
            inst.caminho = (*inst.caminho, etapa.id)
            match etapa.tipo:
                case TipoEtapa.INICIO | TipoEtapa.AVISO:
                    etapa_id = processo.proxima(etapa.id)
                case TipoEtapa.FIM:
                    self._encerrar(inst, Status.CONCLUIDA, etapa.titulo)
                    return
                case TipoEtapa.REGRA:
                    destino = etapa.entao if avaliar(etapa.se, inst.dados) else etapa.senao
                    etapa_id = destino or processo.proxima(etapa.id)
                case TipoEtapa.AUTOMACAO:
                    if not self._automacao(etapa, inst):
                        return
                    etapa_id = processo.proxima(etapa.id)
                case TipoEtapa.SUBPROCESSO:
                    self._subprocesso(etapa, inst)
                    etapa_id = processo.proxima(etapa.id)
                case TipoEtapa.APROVACAO | TipoEtapa.TAREFA:
                    self._criar_tarefa(etapa, inst)
                    return
        raise RuntimeError(f"{inst.protocolo}: fluxo sem fim (regras em laço?)")

    def _criar_tarefa(self, etapa: Etapa, inst: Instancia) -> None:
        resp = etapa.responsavel
        logins: tuple[str, ...] = ()
        tipo = resp.tipo_efetivo() if resp else None
        if resp and tipo == TipoResponsavel.PROCEDURE and resp.procedure:
            params = {p: self._valor(c, inst) for p, c in resp.parametros.items()}
            linhas = self._executor.executar(resp.procedure, params)
            logins = tuple(str(linha["login"]) for linha in linhas)
        elif resp and tipo == TipoResponsavel.FUNCAO and resp.funcao:
            logins = self._membros_funcao(resp.funcao)
            loja = inst.dados.get(resp.campo_loja) if resp.campo_loja else None
            if loja not in (None, ""):
                # função com subfunção: só quem tem a loja do pedido; se ninguém tiver,
                # a função inteira (a tarefa nunca fica sem dono)
                da_loja = set(self._gerentes(str(loja)))
                logins = tuple(m for m in logins if m in da_loja) or logins
        elif resp and tipo == TipoResponsavel.GRUPO and resp.grupo:
            logins = self._membros(resp.grupo)
        elif resp and tipo == TipoResponsavel.SOLICITANTE:
            logins = (inst.solicitante,)
        elif resp and tipo == TipoResponsavel.USUARIOS:
            logins = tuple(resp.usuarios)
        elif resp and tipo == TipoResponsavel.GERENTE_LOJA and resp.campo_loja:
            loja = inst.dados.get(resp.campo_loja)
            logins = self._gerentes(str(loja)) if loja not in (None, "") else ()
        agora = self._agora()
        prazo = (
            somar_dias_uteis(agora.date(), etapa.prazo_dias_uteis, self._feriados)
            if etapa.prazo_dias_uteis is not None
            else None
        )
        tarefa = Tarefa(
            id=self._novo_id(),
            protocolo=inst.protocolo,
            etapa_id=etapa.id,
            titulo=etapa.titulo,
            responsaveis=logins,
            responsavel_descricao=resp.descricao if resp else "Responsável",
            criada_em=agora,
            prazo=prazo,
        )
        inst.tarefas.append(tarefa)
        inst.eventos.append(
            Evento(agora, "tarefa", f"Aguardando {etapa.titulo.lower()}", etapa_id=etapa.id)
        )
        self._ao_criar_tarefa(tarefa, inst)

    def _automacao(self, etapa: Etapa, inst: Instancia) -> bool:
        assert etapa.procedure
        params = {p: self._valor(c, inst) for p, c in etapa.parametros.items()}
        # um laço (ex.: reprovado que devolve) pode passar de novo pela mesma automação: cada
        # passagem tem a sua chave, para o índice único não barrar a segunda, que é legítima
        passagem = inst.caminho.count(etapa.id)
        chave = f"{inst.protocolo}:{etapa.id}:{inst.versao_processo}"
        params["@chave_execucao"] = chave if passagem <= 1 else f"{chave}#{passagem}"
        inicio = time.perf_counter()

        def registrar(sucesso: bool, linhas: list[dict[str, Any]], erro: str | None) -> None:
            assert etapa.procedure
            inst.execucoes.append(
                Execucao(
                    em=self._agora(),
                    etapa_id=etapa.id,
                    etapa_titulo=etapa.titulo,
                    procedure=etapa.procedure,
                    parametros=dict(params),
                    sucesso=sucesso,
                    linhas=linhas,
                    erro=erro,
                    duracao_ms=round((time.perf_counter() - inicio) * 1000),
                )
            )

        try:
            linhas = self._executor.executar(etapa.procedure, params)
        except Exception as erro:  # falha da procedure: o pedido se encerra sozinho
            registrar(False, [], str(erro))
            agora = self._agora()
            inst.status = Status.ERRO_AUTOMACAO
            inst.etapa_atual = None
            inst.concluida_em = agora
            inst.eventos.append(
                Evento(
                    agora,
                    "erro",
                    f"{etapa.titulo}: erro na automação",
                    str(erro),
                    etapa_id=etapa.id,
                )
            )
            inst.eventos.append(
                Evento(
                    agora,
                    "encerrado",
                    "Pedido encerrado automaticamente",
                    "O pedido foi encerrado porque deu um erro no sistema. "
                    "Abra um chamado com a TI informando o protocolo para resolver a situação.",
                )
            )
            self._ao_encerrar_por_erro(inst)
            return False
        registrar(True, [dict(linha) for linha in linhas], None)
        resultado = str(linhas[0].get("resultado")) if linhas and "resultado" in linhas[0] else None
        inst.eventos.append(
            Evento(self._agora(), "automacao", etapa.titulo, resultado, etapa_id=etapa.id)
        )
        return True

    def _subprocesso(self, etapa: Etapa, inst: Instancia) -> None:
        codigo = etapa.processo_destino or ""
        dados = {campo: self._valor(origem, inst) for campo, origem in etapa.parametros.items()}
        dados = {k: v for k, v in dados.items() if v not in (None, "", [])}
        protocolo = self._iniciar_processo(codigo, dados, inst) if codigo else None
        if protocolo:
            titulo, detalhe = f"{etapa.titulo}: aberto o pedido #{protocolo}", codigo
        else:
            titulo = f"{etapa.titulo}: não aberto"
            detalhe = (
                f"O processo {codigo or '(sem código)'} não está publicado "
                "ou já foi aberto por este mesmo encadeamento de pedidos."
            )
        inst.eventos.append(Evento(self._agora(), "subprocesso", titulo, detalhe, None, etapa.id))

    # ----- apoio -----

    def _valor(self, origem: str, inst: Instancia) -> Any:
        sistema = {
            "$protocolo": inst.protocolo,
            "$solicitante": inst.solicitante,
            "$processo": inst.processo,
            "$hoje": self._agora().date().isoformat(),
        }
        return sistema[origem] if origem in sistema else inst.dados.get(origem)

    def _encerrar(self, inst: Instancia, status: str, titulo: str) -> None:
        agora = self._agora()
        inst.status = status
        inst.etapa_atual = None
        inst.concluida_em = agora
        inst.eventos.append(Evento(agora, "concluido", titulo))
