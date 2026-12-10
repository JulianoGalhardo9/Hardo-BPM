"""Workspace: processos que o usuário pode abrir, formulário, listas e envio.

As listas são pedidas pelo CAMPO do formulário (nunca pelo nome da procedure), e no envio
a API recalcula os valores automáticos e confere as escolhas: o navegador não decide nada
que precise de confiança.
"""

from contextvars import ContextVar
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from app.api import deps, emails_pedido
from app.api.deps import (
    RepoFuncoesDep,
    RepoUsuariosDep,
    UsuarioDep,
    UsuarioLogado,
    VerHomologacaoDep,
)
from app.catalogo.catalogo import Catalogo, LeitorCatalogo, Linha
from app.config import get_settings
from app.construtor.acesso import formulario_do_inicio
from app.construtor.definicao import Etapa, Processo
from app.exportacao.comandos import DadosPedido, Exportador, ExportadorSimulado, montar
from app.formularios.condicoes import avaliar, valor_por_condicao
from app.formularios.esquema import Campo, Exibicao, FonteLista, Formulario, TipoCampo
from app.formularios.validacao import limpar_respostas, validar_respostas
from app.infra.exemplos import processos_exemplo
from app.infra.funcoes import RepositorioFuncoesMemoria
from app.infra.lojas import RepositorioLojasMemoria
from app.infra.processos_memoria import RepositorioProcessosMemoria
from app.infra.usuarios import RepositorioUsuarios
from app.motor.motor import DecisaoInvalida, Evento, Instancia, Motor, Tarefa

router = APIRouter(prefix="/api", tags=["workspace"])

_repo = RepositorioProcessosMemoria(processos_exemplo())
_catalogo = Catalogo(get_settings(), com_exemplos=get_settings().carregar_exemplos)
_lojas = RepositorioLojasMemoria(lambda: _catalogo.listar_lojas())


def get_repo_processos() -> RepositorioProcessosMemoria:
    return _repo


def get_lojas() -> RepositorioLojasMemoria:
    return _lojas


def get_catalogo() -> Catalogo:
    return _catalogo


def agora_local() -> datetime:
    return datetime.now().astimezone()


RepoDep = Annotated[RepositorioProcessosMemoria, Depends(get_repo_processos)]
CatalogoDep = Annotated[Catalogo, Depends(get_catalogo)]
LojasDep = Annotated[RepositorioLojasMemoria, Depends(get_lojas)]


# protótipo: nada é gravado no banco; no MVP vira o executor configurado (ver CLAUDE.md)
EXPORTADOR: Exportador = ExportadorSimulado()


def exportar_pedido(p: Processo, inst: Instancia) -> None:
    pedido = DadosPedido(inst.protocolo, p.codigo, inst.criada_em, inst.status, inst.dados)
    EXPORTADOR.exportar(inst.protocolo, montar(p, pedido))


# processos abertos uns pelos outros na chamada atual ("iniciar processo"), para não entrar
# em laço quando A abre B e B abre A
_CADEIA_SUBPROCESSOS: ContextVar[tuple[str, ...]] = ContextVar("cadeia_subprocessos", default=())


def criar_motor(
    repo: RepositorioProcessosMemoria,
    catalogo: LeitorCatalogo,
    usuarios: RepositorioUsuarios | None = None,
    funcoes: RepositorioFuncoesMemoria | None = None,
) -> Motor:
    def gerentes_da_loja(loja: str) -> tuple[str, ...]:
        # quem tem a loja na subfunção (a marca inteira ou a loja avulsa)
        if usuarios is None:
            return ()
        marca = {x.id: x.marca for x in get_lojas().listar()}.get(loja)
        return tuple(
            u.login
            for u in usuarios.listar()
            if u.ativo and (loja in u.lojas or (marca and marca in u.marcas))
        )

    def avisar_tarefa(t: Tarefa, inst: Instancia) -> None:
        p = repo.obter_versao(inst.processo, inst.versao_processo)
        nome = p.nome if p else inst.processo
        for login in t.responsaveis:
            deps.get_avisos().registrar(
                login,
                "tarefa",
                f"Nova tarefa: {t.titulo}",
                f"{nome} · #{inst.protocolo}",
                inst.protocolo,
            )
        emails_pedido.tarefa_nova(t, inst, nome, usuarios)

    def avisar_encerrado(inst: Instancia) -> None:
        deps.get_avisos().registrar(
            inst.solicitante,
            "cancelado",
            f"Pedido #{inst.protocolo} encerrado",
            "Deu um erro no sistema. Abra um chamado com a TI para resolver.",
            inst.protocolo,
        )
        p = repo.obter_versao(inst.processo, inst.versao_processo)
        emails_pedido.erro_automacao(inst, p.nome if p else inst.processo, usuarios)

    def iniciar_processo(codigo: str, dados: dict[str, Any], origem: Instancia) -> str | None:
        """Etapa "iniciar processo": abre um pedido do outro processo em nome de quem pediu
        o original. O processo ainda não publicado (ex.: RH.03) só fica no histórico, e o
        que já foi aberto nesta mesma cadeia (A abre B, que abriria A de novo) também."""
        cadeia = _CADEIA_SUBPROCESSOS.get() or (origem.processo,)
        if codigo in cadeia:
            return None
        destino = repo.obter(codigo, homologacao=origem.teste) or repo.obter(codigo)
        if destino is None:
            return None
        marca = _CADEIA_SUBPROCESSOS.set((*cadeia, codigo))
        try:
            return _abrir_subprocesso(destino, dados, origem)
        finally:
            _CADEIA_SUBPROCESSOS.reset(marca)

    def _abrir_subprocesso(destino: Processo, dados: dict[str, Any], origem: Instancia) -> str:
        ids = {c.id for c in destino.formulario.campos()}
        nova = repo.nova_instancia(
            destino,
            origem.solicitante,
            {k: v for k, v in dados.items() if k in ids},
            agora_local(),
        )
        nova.teste = nova.teste or origem.teste
        criar_motor(repo, catalogo, usuarios, funcoes).iniciar(destino, nova)
        nova.eventos.insert(
            0,
            Evento(
                agora_local(),
                "subprocesso",
                f"Aberto pelo pedido #{origem.protocolo}",
                origem.processo,
            ),
        )
        if usuarios is not None:
            emails_pedido.apos_acao(nova, destino.nome, 0, usuarios)
        return nova.protocolo

    return Motor(
        executor=catalogo,
        relogio=agora_local,
        novo_id_tarefa=repo.novo_id_tarefa,
        gerentes_da_loja=gerentes_da_loja,
        membros_da_funcao=funcoes.membros if funcoes else lambda _f: (),
        ao_mudar=exportar_pedido,
        ao_criar_tarefa=avisar_tarefa,
        ao_encerrar_por_erro=avisar_encerrado,
        iniciar_processo=iniciar_processo,
    )


def vencer_prazos(
    repo: RepositorioProcessosMemoria,
    catalogo: LeitorCatalogo,
    usuarios: RepositorioUsuarios,
    funcoes: RepositorioFuncoesMemoria,
    protocolo: str | None = None,
) -> list[str]:
    """Etapas com prazo vencido e "se o prazo vencer, ir para": o pedido segue sozinho.

    Roda de tempos em tempos (job da API). Com `protocolo`, força só aquele pedido, sem olhar
    a data (o botão "Simular prazo vencido" do suporte, só em desenvolvimento).
    Devolve os protocolos que mudaram.
    """
    hoje = agora_local().date()
    motor = criar_motor(repo, catalogo, usuarios, funcoes)
    mudaram = []
    alvo = [repo.instancia(protocolo)] if protocolo else repo.todas_instancias()
    for inst in alvo:
        if inst is None:
            continue
        p = repo.obter_versao(inst.processo, inst.versao_processo)
        if p is None:
            continue
        antes = len(inst.eventos)
        if motor.vencer_prazo(p, inst, hoje, forcar=protocolo is not None):
            nomes = {u.login: u.nome for u in usuarios.listar()}
            avisar_historico(inst, p.nome, antes, "", nomes)
            emails_pedido.apos_acao(inst, p.nome, antes, usuarios)
            mudaram.append(inst.protocolo)
    return mudaram


# o que já tem aviso próprio (tarefa nova, cancelado, erro) ou foi feito por quem pediu
_SEM_AVISO_DO_HISTORICO = {"tarefa", "cancelado", "erro", "encerrado", "enviado", "devolveu"}
# nesses o detalhe é do usuário (comentário, motivo); nos outros pode ser técnico
_COM_DETALHE = {"comentario", "aprovado", "reprovado"}


def avisar_historico(
    inst: Instancia, nome_processo: str, antes: int, autor: str, nomes: dict[str, str]
) -> None:
    """Cada mensagem nova do histórico (de `antes` em diante) vira aviso no sino de quem está
    no pedido (quem pediu e quem teve tarefa nele), menos de quem fez a ação."""
    envolvidos = {inst.solicitante} | {r for t in inst.tarefas for r in t.responsaveis}
    envolvidos.discard(autor)
    for e in inst.eventos[antes:]:
        if e.tipo in _SEM_AVISO_DO_HISTORICO:
            continue
        texto = f"{nome_processo} · #{inst.protocolo}"
        if e.usuario:
            texto += f" · {nomes.get(e.usuario, e.usuario)}"
        if e.detalhe and e.tipo in _COM_DETALHE:
            texto += f" · {e.detalhe[:140]}"
        for login in sorted(envolvidos):
            deps.get_avisos().registrar(login, "historico", e.titulo, texto, inst.protocolo)


class ProcessoResumo(BaseModel):
    codigo: str
    nome: str
    area: str
    descricao: str
    homologacao: str | None = None  # número da versão em teste (só os admins a veem)
    producao: str | None = None  # número da versão no ar (produção)


class OpcaoLista(BaseModel):
    valor: str
    rotulo: str
    extras: dict[str, Any] = {}


class Envio(BaseModel):
    respostas: dict[str, Any]
    inicio: str | None = None  # processo com mais de um início: qual a pessoa escolheu


class InicioSaida(BaseModel):
    id: str
    titulo: str
    quem: str | None  # a função que abre por aqui (vazio = qualquer pessoa)


def pode_iniciar(inicio: Etapa, usuario: UsuarioLogado, funcoes: RepositorioFuncoesMemoria) -> bool:
    """Início com função: só os membros dela (e os admins) abrem por ele."""
    r = inicio.responsavel
    if usuario.eh_dev or r is None or not r.funcao:
        return True
    return usuario.login in funcoes.membros(r.funcao)


def inicio_do_envio(
    p: Processo, escolhido: str | None, usuario: UsuarioLogado, funcoes: RepositorioFuncoesMemoria
) -> Etapa:
    inicios = p.inicios()
    if not inicios:
        raise HTTPException(status.HTTP_409_CONFLICT, "O processo não tem início.")
    meus = [e for e in inicios if pode_iniciar(e, usuario, funcoes)]
    if escolhido is None:
        if not meus:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Você não pode abrir este processo.")
        return meus[0]
    inicio = next((e for e in inicios if e.id == escolhido), None)
    if inicio is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Início não encontrado")
    if inicio not in meus:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Você não pode abrir o processo por este início."
        )
    return inicio


class SolicitacaoCriada(BaseModel):
    protocolo: str


def obter_processo_ou_404(
    repo: RepositorioProcessosMemoria, codigo: str, homologacao: bool = False
) -> Processo:
    """Com `homologacao` (admins, fora do modo produção), a versão em teste no lugar da do ar."""
    p = repo.obter(codigo, homologacao=homologacao)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Processo não encontrado")
    return p


def _campo(form: Formulario, campo_id: str, coluna: str | None) -> Campo:
    for c in form.campos():
        if c.id == campo_id:
            if coluna is None:
                return c
            for col in c.colunas:
                if col.id == coluna:
                    return col
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Campo não encontrado")


def _ler(catalogo: LeitorCatalogo, fonte: FonteLista, valores: dict[str, Any]) -> list[Linha]:
    """Lê o objeto com os campos ligados (IN, ou o filtro da view/tabela); vazio se falta algum."""
    if fonte.le_parametros:
        params = {p: valores.get(c) for p, c in fonte.parametros.items()}
        if any(v in (None, "") for v in params.values()):
            return []  # falta preencher o campo de que ele depende
        return catalogo.ler(fonte.procedure, fonte.objeto, params)

    def fixo(v: str | None) -> Any:
        # valor do sistema no filtro (ex.: $solicitante.login): quem chama o põe em `valores`
        return valores.get(v) if v and v.startswith("$") else (v or "")

    filtros = [
        (f.coluna, f.op, valores.get(f.campo) if f.campo else fixo(f.valor)) for f in fonte.filtros
    ]
    if any(v in (None, "") for _c, _o, v in filtros):
        return []  # o filtro depende de um componente ainda vazio
    return catalogo.ler(fonte.procedure, fonte.objeto, {}, filtros)


def opcoes(catalogo: LeitorCatalogo, campo: Campo, valores: dict[str, Any]) -> list[OpcaoLista]:
    """Opções da lista: a coluna escolhida (sem repetir) ou, sem coluna, as colunas id e rotulo."""
    assert campo.lista is not None
    coluna = campo.lista.coluna
    resultado: list[OpcaoLista] = []
    vistos: set[str] = set()
    for linha in _ler(catalogo, campo.lista, valores):
        valor = linha.get(coluna) if coluna else linha.get("id")
        rotulo = valor if coluna else linha.get("rotulo", valor)
        if valor in (None, "") or str(valor) in vistos:
            continue
        vistos.add(str(valor))
        resultado.append(OpcaoLista(valor=str(valor), rotulo=str(rotulo), extras=dict(linha)))
    return resultado


class RespostaConsulta(BaseModel):
    encontrado: bool
    valores: dict[str, Any] = {}  # coluna devolvida -> valor


def consultar(catalogo: LeitorCatalogo, campo: Campo, valores: dict[str, Any]) -> RespostaConsulta:
    """Botão, texto ou número: lê o objeto com os campos ligados e devolve a primeira linha."""
    assert campo.lista is not None
    linhas = _ler(catalogo, campo.lista, valores)
    return RespostaConsulta(encontrado=bool(linhas), valores=linhas[0] if linhas else {})


def le_um_valor(campo: Campo) -> bool:
    """Objeto de banco de dados que aparece como texto ou número (o valor vem sozinho)."""
    return (
        campo.tipo == TipoCampo.LISTA
        and campo.lista is not None
        and campo.lista.exibicao != Exibicao.LISTA
    )


def _valor_sistema(padrao: Any, usuario: UsuarioLogado) -> Any:
    if not isinstance(padrao, str):
        return padrao
    return {
        "$solicitante.nome": usuario.nome,
        "$solicitante.login": usuario.login,
        "$hoje": date.today().isoformat(),
    }.get(padrao, padrao)


def _conferir_listas(
    form: Formulario, respostas: dict[str, Any], catalogo: LeitorCatalogo
) -> dict[str, str]:
    """Escolhas precisam existir na lista; campos automáticos vêm da linha escolhida."""
    erros: dict[str, str] = {}
    for c in form.campos():
        if c.tipo == TipoCampo.CONSULTA and c.lista:
            # o servidor refaz a consulta: os campos que ela preenche não vêm do navegador
            r = consultar(catalogo, c, respostas)
            for coluna, destino in c.lista.saidas.items():
                if r.encontrado:
                    respostas[destino] = r.valores.get(coluna)
            # botão obrigatório (e visível): a pessoa precisa ter apertado
            apertado = respostas.get(c.id) is True
            if c.obrigatorio and not apertado and avaliar(c.mostrar_quando, respostas):
                erros[c.id] = f"Aperte o botão “{c.rotulo}”."
            continue
        if le_um_valor(c):
            # texto ou número lido do banco: o servidor lê de novo. Somente leitura (ou vazio):
            # vale o que o banco devolveu; senão a pessoa pode ter mudado o valor sugerido
            assert c.lista is not None
            r = consultar(catalogo, c, respostas)
            atual = respostas.get(c.id)
            if c.somente_leitura or atual in (None, ""):
                respostas[c.id] = r.valores.get(c.lista.coluna) if c.lista.coluna else None
            elif c.lista.exibicao == Exibicao.NUMERO:
                try:
                    float(str(atual).replace(",", "."))
                except ValueError:
                    erros[c.id] = "Informe um número."
            for coluna, destino in c.lista.saidas.items():
                respostas[destino] = r.valores.get(coluna)
            continue
        valor = respostas.get(c.id)
        if c.tipo == TipoCampo.LISTA and c.lista and valor not in (None, ""):
            linha = next((o for o in opcoes(catalogo, c, respostas) if o.valor == str(valor)), None)
            if linha is None:
                erros[c.id] = "Escolha uma opção da lista."
                continue
            for coluna, destino in c.lista.saidas.items():
                respostas[destino] = linha.extras.get(coluna)
        if c.tipo == TipoCampo.TABELA and isinstance(valor, list):
            for col in c.colunas:
                if col.tipo != TipoCampo.LISTA or col.lista is None:
                    continue
                validos = {o.valor for o in opcoes(catalogo, col, respostas)}
                for n, linha_tab in enumerate(valor, start=1):
                    v = linha_tab.get(col.id) if isinstance(linha_tab, dict) else None
                    if v not in (None, "") and str(v) not in validos:
                        erros[c.id] = f"Linha {n}: escolha “{col.rotulo}” da lista."
    return erros


def recalcular_valores(form: Formulario, respostas: dict[str, Any]) -> None:
    """Valor que depende de outra resposta: o servidor refaz a conta (na escolha única,
    com uma regra atendida só a opção dela aparece na tela, então ela também manda)."""
    for c in form.campos():
        if c.valores_por_condicao and (c.somente_leitura or c.tipo == TipoCampo.ESCOLHA_UNICA):
            achou, valor = valor_por_condicao(
                [(r.se, r.valor) for r in c.valores_por_condicao], respostas
            )
            if achou:
                respostas[c.id] = valor


# ---------- rotas ----------


def _rotulo_producao(repo: RepositorioProcessosMemoria, codigo: str) -> str | None:
    """Número da versão que está no ar (a de produção), ou None se nunca foi publicado."""
    no_ar = repo.obter(codigo)
    return repo.rotulo(codigo, no_ar.versao) if no_ar is not None else None


@router.get("/processos")
def listar_processos(
    _u: UsuarioDep, homologacao: VerHomologacaoDep, repo: RepoDep, q: str = ""
) -> list[ProcessoResumo]:
    def em_teste(p: Processo) -> str | None:
        h = repo.homologacao(p.codigo) if homologacao else None
        return repo.rotulo_do_rascunho(p.codigo, h) if h is not None and h is p else None

    return [
        ProcessoResumo(
            codigo=p.codigo,
            nome=p.nome,
            area=p.area,
            descricao=p.descricao,
            homologacao=em_teste(p),
            producao=_rotulo_producao(repo, p.codigo),
        )
        for p in repo.listar(q, homologacao=homologacao)
    ]


@router.get("/processos/{codigo}")
def obter_processo(
    codigo: str,
    usuario: UsuarioDep,
    homologacao: VerHomologacaoDep,
    repo: RepoDep,
    funcoes: RepoFuncoesDep,
    inicio: str | None = None,
) -> dict[str, Any]:
    """`inicio`: o formulário como ele aparece por aquele início (campos por etapa)."""
    p = obter_processo_ou_404(repo, codigo, homologacao)
    dados = p.model_dump(by_alias=True)
    meus = [e for e in p.inicios() if pode_iniciar(e, usuario, funcoes)]
    dados["inicios"] = [
        InicioSaida(
            id=e.id, titulo=e.titulo, quem=e.responsavel.descricao if e.responsavel else None
        ).model_dump()
        for e in meus
    ]
    escolhido = next((e for e in meus if e.id == inicio), meus[0] if meus else None)
    if escolhido is not None:
        dados["formulario"] = formulario_do_inicio(p, escolhido).model_dump(by_alias=True)
    # versão em homologação (só admins): a tela mostra o selo; o pedido sai como teste
    dados["homologacao"] = (
        repo.rotulo_do_rascunho(codigo, p) if repo.homologacao(codigo) is p else None
    )
    dados["producao"] = _rotulo_producao(repo, codigo)
    # na ordem do fluxo, para a revisão mostrar as etapas como o pedido vai andar
    dados["etapas"] = [e.model_dump(by_alias=True) for e in p.etapas_em_ordem()]
    for passo in dados["formulario"]["passos"]:
        for secao in passo["secoes"]:
            for campo in secao["campos"]:
                campo["padrao"] = _valor_sistema(campo["padrao"], usuario)
    return dados


@router.get("/processos/{codigo}/campos/{campo_id}/opcoes")
def opcoes_do_campo(
    codigo: str,
    campo_id: str,
    request: Request,
    _u: UsuarioDep,
    homologacao: VerHomologacaoDep,
    repo: RepoDep,
    catalogo: CatalogoDep,
    coluna: str | None = None,
) -> list[OpcaoLista]:
    campo = _campo(obter_processo_ou_404(repo, codigo, homologacao).formulario, campo_id, coluna)
    if campo.tipo != TipoCampo.LISTA or campo.lista is None or le_um_valor(campo):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Este campo não é uma lista")
    valores = {k: v for k, v in request.query_params.items() if k != "coluna"}
    valores["$solicitante.login"] = _u.login
    return opcoes(catalogo, campo, valores)


@router.get("/processos/{codigo}/campos/{campo_id}/consulta")
def consulta_do_campo(
    codigo: str,
    campo_id: str,
    request: Request,
    _u: UsuarioDep,
    homologacao: VerHomologacaoDep,
    repo: RepoDep,
    catalogo: CatalogoDep,
) -> RespostaConsulta:
    campo = _campo(obter_processo_ou_404(repo, codigo, homologacao).formulario, campo_id, None)
    if not (campo.tipo == TipoCampo.CONSULTA and campo.lista) and not le_um_valor(campo):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Este campo não é uma consulta")
    return consultar(catalogo, campo, {**request.query_params, "$solicitante.login": _u.login})


@router.post("/processos/{codigo}/solicitacoes", status_code=status.HTTP_201_CREATED)
def enviar_solicitacao(
    codigo: str,
    envio: Envio,
    usuario: UsuarioDep,
    homologacao: VerHomologacaoDep,
    repo: RepoDep,
    catalogo: CatalogoDep,
    usuarios: RepoUsuariosDep,
    funcoes: RepoFuncoesDep,
) -> SolicitacaoCriada:
    p = obter_processo_ou_404(repo, codigo, homologacao)
    inicio = inicio_do_envio(p, envio.inicio, usuario, funcoes)
    form = formulario_do_inicio(p, inicio)
    respostas = dict(envio.respostas)
    respostas["$solicitante.login"] = usuario.login

    for c in form.campos():  # somente leitura: o servidor decide o valor
        if c.somente_leitura:
            respostas[c.id] = _valor_sistema(c.padrao, usuario)  # sem padrão: vem da lista
    recalcular_valores(form, respostas)
    erros = _conferir_listas(form, respostas, catalogo)
    # de novo: a regra pode depender de um campo que a lista acabou de preencher
    recalcular_valores(form, respostas)
    erros |= {k: v for k, v in validar_respostas(form, respostas).items() if k not in erros}
    if erros:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {"campos": erros})

    inst = repo.nova_instancia(p, usuario.login, limpar_respostas(form, respostas), agora_local())
    try:
        criar_motor(repo, catalogo, usuarios, funcoes).iniciar(p, inst, inicio.id)
    except DecisaoInvalida as erro:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(erro)) from erro
    emails_pedido.apos_acao(inst, p.nome, 0, usuarios)
    return SolicitacaoCriada(protocolo=inst.protocolo)
