"""Protocolos (suporte): os admins procuram qualquer pedido e veem tudo dele num lugar só.

Serve para quando uma automação falha ou alguém pergunta "em que pé está meu pedido":
o que foi preenchido (e se está certo), em que etapa o pedido está, com quem e desde
quando, as tarefas, as chamadas de procedure com os parâmetros enviados e o histórico.
Só leitura: nada aqui muda o pedido.
"""

import json
import unicodedata
from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.api.deps import RepoFuncoesDep, RepoUsuariosDep, SettingsDep, UsuarioDep, usuario_dev
from app.api.pedidos import Pedido, _nomes, _pedido, _situacao, _texto, _versao_do_pedido
from app.api.processos import CatalogoDep, RepoDep, agora_local, vencer_prazos
from app.config import Ambiente
from app.construtor.acesso import ocultos_no_pedido
from app.construtor.bpmn import gerar as gerar_bpmn
from app.construtor.definicao import Processo, TipoEtapa
from app.formularios.esquema import TipoCampo
from app.formularios.validacao import campos_visiveis, validar_respostas
from app.motor.motor import Instancia, Status

router = APIRouter(prefix="/api/admin", tags=["suporte"], dependencies=[Depends(usuario_dev)])

Filtro = Literal["todos", "abertos", "atencao", "encerrados"]
ABERTOS = (Status.EM_ANDAMENTO,)


# ---------- modelos ----------


class Alerta(BaseModel):
    nivel: Literal["erro", "atencao", "info"]
    titulo: str
    detalhe: str | None = None


class ProtocoloResumo(BaseModel):
    protocolo: str
    processo: str
    nome_processo: str
    versao: int
    solicitante: str
    status: str
    situacao: str
    etapa_atual: str | None
    com_quem: str | None
    prazo: date | None
    atrasado: bool
    criada_em: datetime
    atualizado_em: datetime
    alertas: int
    teste: bool = False  # aberto na versão em homologação


class Pessoa(BaseModel):
    login: str
    nome: str
    ativo: bool


class EtapaAtual(BaseModel):
    titulo: str
    tipo: str
    responsaveis: list[Pessoa]
    responsavel_descricao: str | None
    desde: datetime
    prazo: date | None
    atrasado: bool
    dias_parado: int


class CampoSuporte(BaseModel):
    passo: str
    id: str
    rotulo: str
    tipo: str
    obrigatorio: bool
    visivel: bool
    valor: str
    bruto: str | None  # o valor como foi gravado (é o que vai para as procedures)
    erro: str | None


class TarefaSuporte(BaseModel):
    id: int
    titulo: str
    status: str
    responsaveis: list[str]
    responsavel_descricao: str
    criada_em: datetime
    prazo: date | None
    decisao: str | None
    observacao: str | None
    concluida_por: str | None
    concluida_em: datetime | None


class ExecucaoSuporte(BaseModel):
    em: datetime
    etapa: str
    procedure: str
    parametros: dict[str, str]
    sucesso: bool
    resultado: str | None
    erro: str | None
    duracao_ms: int


class Suporte(BaseModel):
    pedido: Pedido
    versao: int
    rotulo_versao: str = ""  # número que a pessoa vê (5, 5.1…)
    versao_atual: int | None
    solicitante_login: str
    atualizado_em: datetime
    atual: EtapaAtual | None
    alertas: list[Alerta]
    campos: list[CampoSuporte]
    tarefas: list[TarefaSuporte]
    execucoes: list[ExecucaoSuporte]
    bpmn: str  # desenho da versão em que o pedido foi aberto
    estados: dict[str, str]  # etapa -> feito, atual, erro, pendente ou cancelado
    # setas percorridas (etapa de, etapa para); None em pedido antigo, que não guardou o caminho
    caminho: list[tuple[str, str]] | None = None


# ---------- apoio ----------


def _sem_acento(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def _bruto(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, str):
        return v
    return json.dumps(v, ensure_ascii=False, default=str)


def _atualizado(inst: Instancia) -> datetime:
    return inst.eventos[-1].em if inst.eventos else inst.criada_em


def _estados(p: Processo, pedido: Pedido, inst: Instancia) -> dict[str, str]:
    """Estado de cada etapa, para pintar o desenho do fluxo."""
    estados = {e.id: e.estado for e in pedido.etapas}
    passou = {e.etapa_id for e in inst.eventos if e.etapa_id} | set(inst.caminho)
    for etapa in p.etapas:
        if etapa.tipo == TipoEtapa.INICIO:
            # com mais de um início, só o usado fica pintado
            usado = inst.inicio is None or inst.inicio == etapa.id
            estados[etapa.id] = "feito" if usado else "pendente"
        elif etapa.id not in estados:  # regras e avisos: feitos se o pedido passou por eles
            estados[etapa.id] = "feito" if etapa.id in passou else "pendente"
    return estados


def _alertas(inst: Instancia, p: Processo, ativos: dict[str, bool], hoje: date) -> list[Alerta]:
    saida: list[Alerta] = []
    # o erro de automação já aparece na situação e na aba Automações: não vira alerta
    ocultos = ocultos_no_pedido(p, p.etapa(inst.inicio) if inst.inicio else None)
    erros_form = {
        k: v for k, v in validar_respostas(p.formulario, inst.dados).items() if k not in ocultos
    }
    if erros_form:
        n = len(erros_form)
        saida.append(
            Alerta(
                nivel="atencao",
                titulo=f"{n} campo{'s' if n != 1 else ''} do formulário com problema",
                detalhe="Veja os campos marcados em Formulário.",
            )
        )
    t = inst.tarefa_aberta()
    if t is not None:
        if not t.responsaveis:
            saida.append(
                Alerta(
                    nivel="erro",
                    titulo=f"“{t.titulo}” está sem ninguém para fazer",
                    detalhe=f"{t.responsavel_descricao}: ninguém encontrado quando a etapa "
                    "começou. Confira os membros da função em Usuários.",
                )
            )
        elif not any(ativos.get(r, False) for r in t.responsaveis):
            saida.append(
                Alerta(
                    nivel="erro",
                    titulo=f"Ninguém ativo em “{t.titulo}”",
                    detalhe="Todos os responsáveis perderam o acesso ao sistema.",
                )
            )
        if t.prazo and t.prazo < hoje:
            dias = (hoje - t.prazo).days
            saida.append(
                Alerta(
                    nivel="atencao",
                    titulo=f"Etapa atrasada há {dias} dia{'s' if dias != 1 else ''}",
                    detalhe=f"O prazo de “{t.titulo}” era {t.prazo.strftime('%d/%m/%Y')}.",
                )
            )
    elif inst.status == Status.EM_ANDAMENTO:
        saida.append(Alerta(nivel="atencao", titulo="Pedido em andamento sem etapa aberta"))
    return saida


def _etapa_atual(
    inst: Instancia, p: Processo, nomes: dict[str, str], ativos: dict[str, bool], hoje: date
) -> EtapaAtual | None:
    t = inst.tarefa_aberta()
    if t is None:
        return None
    tipo = next((e.tipo.value for e in p.etapas if e.id == t.etapa_id), "tarefa")
    return EtapaAtual(
        titulo=t.titulo,
        tipo=tipo,
        responsaveis=[
            Pessoa(login=r, nome=nomes.get(r, r), ativo=ativos.get(r, False))
            for r in t.responsaveis
        ],
        responsavel_descricao=t.responsavel_descricao or None,
        desde=t.criada_em,
        prazo=t.prazo,
        atrasado=bool(t.prazo and t.prazo < hoje),
        dias_parado=(hoje - t.criada_em.astimezone(agora_local().tzinfo).date()).days,
    )


def _campos(inst: Instancia, p: Processo, catalogo: CatalogoDep) -> list[CampoSuporte]:
    visiveis = {c.id for c in campos_visiveis(p.formulario, inst.dados)}
    erros = validar_respostas(p.formulario, inst.dados)
    saida = []
    for passo in p.formulario.passos:
        for c in passo.campos():
            if c.tipo in (TipoCampo.INFORMATIVO, TipoCampo.CONSULTA):
                continue
            valor = inst.dados.get(c.id)
            saida.append(
                CampoSuporte(
                    passo=passo.titulo,
                    id=c.id,
                    rotulo=c.rotulo,
                    tipo=c.tipo.value,
                    obrigatorio=c.obrigatorio,
                    visivel=c.id in visiveis,
                    valor=_texto(c, valor, inst.dados, catalogo),
                    bruto=_bruto(valor),
                    erro=erros.get(c.id),
                )
            )
    return saida


def _resumo(
    inst: Instancia, p: Processo, nomes: dict[str, str], ativos: dict[str, bool], hoje: date
) -> ProtocoloResumo:
    t = inst.tarefa_aberta()
    return ProtocoloResumo(
        protocolo=inst.protocolo,
        processo=p.codigo,
        nome_processo=p.nome,
        versao=inst.versao_processo,
        solicitante=nomes.get(inst.solicitante, inst.solicitante),
        status=inst.status,
        situacao=_situacao(inst, nomes, admin=True),
        etapa_atual=t.titulo if t else None,
        com_quem=", ".join(nomes.get(r, r) for r in t.com_quem()) or "Ninguém" if t else None,
        prazo=t.prazo if t else None,
        atrasado=bool(t and t.prazo and t.prazo < hoje),
        criada_em=inst.criada_em,
        atualizado_em=_atualizado(inst),
        alertas=sum(1 for a in _alertas(inst, p, ativos, hoje) if a.nivel != "info")
        + (inst.status == Status.ERRO_AUTOMACAO),
        teste=inst.teste,
    )


def _passa(r: ProtocoloResumo, filtro: Filtro) -> bool:
    match filtro:
        case "abertos":
            return r.status in ABERTOS
        case "atencao":
            return r.alertas > 0
        case "encerrados":
            return r.status not in ABERTOS
    return True


# ---------- rotas ----------


@router.get("/protocolos")
def procurar(
    repo: RepoDep,
    usuarios: RepoUsuariosDep,
    busca: str = "",
    filtro: Filtro = "todos",
) -> list[ProtocoloResumo]:
    """Busca pelo protocolo, pela sigla ou nome do processo, ou por quem pediu."""
    nomes = _nomes(usuarios)
    ativos = {u.login: u.ativo for u in usuarios.listar()}
    hoje = agora_local().date()
    termo = _sem_acento(busca.strip().lstrip("#"))
    saida = []
    for inst in repo.todas_instancias():
        p = repo.obter_versao(inst.processo, inst.versao_processo)
        if p is None:
            continue
        if termo:
            alvo = _sem_acento(
                " ".join(
                    (
                        inst.protocolo,
                        p.codigo,
                        p.codigo.replace(".", ""),
                        p.nome,
                        inst.solicitante,
                        nomes.get(inst.solicitante, ""),
                    )
                )
            )
            if not all(pedaco in alvo for pedaco in termo.split()):
                continue
        r = _resumo(inst, p, nomes, ativos, hoje)
        if _passa(r, filtro):
            saida.append(r)
    return sorted(saida, key=lambda r: r.criada_em, reverse=True)


@router.get("/protocolos/{protocolo}")
def detalhar(
    protocolo: str,
    usuario: UsuarioDep,
    repo: RepoDep,
    catalogo: CatalogoDep,
    usuarios: RepoUsuariosDep,
) -> Suporte:
    inst = repo.instancia(protocolo.strip().lstrip("#"))
    if inst is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Protocolo {protocolo} não encontrado.")
    p = _versao_do_pedido(repo, inst)
    nomes = _nomes(usuarios)
    ativos = {u.login: u.ativo for u in usuarios.listar()}
    hoje = agora_local().date()
    atual = repo.obter(inst.processo)
    pedido = _pedido(inst, p, usuario, nomes, catalogo)
    return Suporte(
        pedido=pedido,
        bpmn=p.bpmn or gerar_bpmn(p)[0],
        estados=_estados(p, pedido, inst),
        caminho=list(zip(inst.caminho, inst.caminho[1:], strict=False)) if inst.caminho else None,
        versao=inst.versao_processo,
        rotulo_versao=repo.rotulo(inst.processo, inst.versao_processo),
        versao_atual=atual.versao if atual else None,
        solicitante_login=inst.solicitante,
        atualizado_em=_atualizado(inst),
        atual=_etapa_atual(inst, p, nomes, ativos, hoje),
        alertas=_alertas(inst, p, ativos, hoje),
        campos=_campos(inst, p, catalogo),
        tarefas=[
            TarefaSuporte(
                id=t.id,
                titulo=t.titulo,
                status=t.status,
                responsaveis=[nomes.get(r, r) for r in t.responsaveis],
                responsavel_descricao=t.responsavel_descricao,
                criada_em=t.criada_em,
                prazo=t.prazo,
                decisao=t.decisao,
                observacao=t.observacao,
                concluida_por=nomes.get(t.concluida_por, t.concluida_por)
                if t.concluida_por
                else None,
                concluida_em=t.concluida_em,
            )
            for t in inst.tarefas
        ],
        execucoes=[
            ExecucaoSuporte(
                em=x.em,
                etapa=x.etapa_titulo,
                procedure=x.procedure,
                parametros={k: _bruto(v) or "NULL" for k, v in x.parametros.items()},
                sucesso=x.sucesso,
                resultado=_bruto(x.linhas) if x.linhas else None,
                erro=x.erro,
                duracao_ms=x.duracao_ms,
            )
            for x in reversed(inst.execucoes)
        ],
    )


@router.post("/protocolos/{protocolo}/vencer-prazo")
def simular_prazo_vencido(
    protocolo: str,
    usuario: UsuarioDep,
    repo: RepoDep,
    catalogo: CatalogoDep,
    usuarios: RepoUsuariosDep,
    funcoes: RepoFuncoesDep,
    settings: SettingsDep,
) -> Suporte:
    """Só em desenvolvimento: faz o prazo da etapa atual vencer agora, para demonstrar o
    "se o prazo vencer, ir para" sem esperar os dias úteis."""
    if settings.ambiente != Ambiente.DESENVOLVIMENTO:
        raise HTTPException(status.HTTP_409_CONFLICT, "Só no ambiente de desenvolvimento.")
    if not vencer_prazos(repo, catalogo, usuarios, funcoes, protocolo.strip().lstrip("#")):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A etapa atual não tem “se o prazo vencer, ir para”.",
        )
    return detalhar(protocolo, usuario, repo, catalogo, usuarios)
