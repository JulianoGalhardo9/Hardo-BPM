"""Verificação de um processo antes de publicar.

Regras da especificação: toda etapa humana tem responsável e prazo; toda regra aponta para
etapas existentes; todo parâmetro de procedure está ligado; não há etapas sem saída nem
etapas que nunca são alcançadas; o formulário só usa campos e procedures que existem.
"""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from app.construtor.definicao import Processo, TipoEtapa, TipoResponsavel
from app.exportacao.comandos import verificar as verificar_exportacao
from app.formularios.condicoes import CondicaoInvalida, campos_citados, validar
from app.formularios.esquema import Campo, Exibicao, TipoCampo, TipoObjeto
from app.formularios.mascara import LIMITE as LIMITE_MASCARA
from app.formularios.mascara import padrao_valido

VALORES_DO_SISTEMA = {"$protocolo", "$solicitante", "$processo", "$hoje"}
PARAMETROS_AUTOMATICOS = {"@chave_execucao"}
# valores do sistema que um objeto do formulário pode receber (IN) ou usar no filtro
VALORES_DO_FORMULARIO = {"$solicitante.login"}

Erro = Callable[[str | None, str], None]
Catalogo = Mapping[str, "ProcedureInfo"]


@dataclass(frozen=True)
class ProcedureInfo:
    tipo: str  # lista, consulta, acao, responsavel
    parametros: tuple[str, ...]
    objeto: str = "proc"  # proc, view, tabela ou funcao
    colunas: tuple[str, ...] = ()  # o que devolve (vazio = não conferir)


NOME_OBJETO = {"proc": "procedure", "view": "view", "tabela": "tabela", "funcao": "função"}


@dataclass(frozen=True)
class Problema:
    onde: str  # "formulario", "etapas", "exportacao" ou "geral"
    item: str | None  # id do campo ou da etapa
    mensagem: str


def verificar(
    p: Processo,
    catalogo: Mapping[str, ProcedureInfo],
    funcoes: Mapping[str, int] | None = None,
) -> list[Problema]:
    """`funcoes`: id -> quantidade de membros (None = não conferir as funções)."""
    problemas: list[Problema] = []
    campos = _verificar_formulario(p, catalogo, problemas)
    _verificar_etapas(p, catalogo, campos, problemas, funcoes)
    problemas += [Problema("exportacao", item, msg) for item, msg in verificar_exportacao(p)]
    return problemas


# ---------- formulário ----------


def _verificar_formulario(
    p: Processo, catalogo: Mapping[str, ProcedureInfo], problemas: list[Problema]
) -> set[str]:
    def erro(campo: str | None, msg: str) -> None:
        problemas.append(Problema("formulario", campo, msg))

    todos = p.formulario.campos()
    ids = [c.id for c in todos]
    repetidos = {i for i in ids if ids.count(i) > 1}
    for i in sorted(repetidos):
        erro(i, f"Há dois componentes com o mesmo identificador (“{i}”). Apague um e crie de novo.")
    if not [c for c in todos if c.tipo != TipoCampo.INFORMATIVO]:
        erro(None, "O formulário ainda não tem nenhum campo: adicione pelo menos um componente.")
    for n, passo in enumerate(p.formulario.passos, start=1):
        if not passo.campos():
            nome = f"A aba {n} (“{passo.titulo}”)" if passo.titulo.strip() else f"A aba {n}"
            erro(None, f"{nome} está vazia: adicione um componente ou apague a aba.")

    existentes = set(ids)
    for c in todos:
        _verificar_campo(c, existentes, catalogo, erro)
        for col in c.colunas:
            if col.tipo == TipoCampo.LISTA:
                _verificar_lista(col, existentes, catalogo, erro, dono=c.id)
    _verificar_sem_valor(todos, erro)
    return existentes


def _verificar_sem_valor(todos: list[Campo], erro: Erro) -> None:
    """Obrigatório e somente leitura sem nada que o preencha: ninguém consegue enviar.

    No somente leitura o servidor decide o valor; ele só vem do valor padrão, de uma regra de
    valor automático, da saída (OUT) de outro objeto ou da leitura do próprio objeto (texto e
    número). Sem nenhum desses, o campo chega sempre vazio.
    """
    preenchidos = {
        destino for c in todos if c.lista is not None for destino in c.lista.saidas.values()
    }
    for c in todos:
        if not (c.obrigatorio and c.somente_leitura):
            continue
        if c.padrao not in (None, "", []) or c.valores_por_condicao or c.id in preenchidos:
            continue
        le_sozinho = (
            c.tipo == TipoCampo.LISTA
            and c.lista is not None
            and c.lista.exibicao in (Exibicao.TEXTO, Exibicao.NUMERO)
        )
        if le_sozinho:
            continue
        erro(
            c.id,
            f"“{c.rotulo}” é obrigatório e somente leitura, mas nada o preenche: ninguém "
            "conseguiria enviar o pedido. Desmarque Somente leitura ou dê um valor a ele.",
        )


def _verificar_campo(c: Campo, existentes: set[str], catalogo: Catalogo, erro: Erro) -> None:
    nome = f"“{c.rotulo}”"
    if not c.rotulo.strip():
        erro(c.id, "Há um componente sem pergunta: escreva a pergunta dele.")
    if c.mostrar_quando is not None:
        try:
            validar(c.mostrar_quando)
        except CondicaoInvalida:
            erro(c.id, f"A condição para mostrar {nome} é inválida.")
        else:
            for citado in campos_citados(c.mostrar_quando) - existentes:
                erro(c.id, f"A condição de {nome} usa um campo que foi apagado (“{citado}”).")
            if c.id in campos_citados(c.mostrar_quando):
                erro(c.id, f"A condição de {nome} depende do próprio campo.")
    for n, regra in enumerate(c.valores_por_condicao, start=1):
        try:
            validar(regra.se)
        except CondicaoInvalida:
            erro(c.id, f"A regra {n} do valor de {nome} é inválida.")
            continue
        citados = campos_citados(regra.se)
        if not citados:
            erro(c.id, f"A regra {n} do valor de {nome} não diz de qual resposta depende.")
        for citado in citados - existentes:
            erro(c.id, f"A regra {n} do valor de {nome} usa um campo que foi apagado (“{citado}”).")
        if c.id in citados:
            erro(c.id, f"A regra {n} do valor de {nome} depende do próprio componente.")
        if c.tipo == TipoCampo.ESCOLHA_UNICA and regra.valor not in {o.valor for o in c.opcoes}:
            erro(c.id, f"A regra {n} de {nome} escolhe um valor que não está nas opções.")
    if c.tipo in (TipoCampo.ESCOLHA_UNICA, TipoCampo.ESCOLHA_MULTIPLA) and not c.opcoes:
        erro(c.id, f"O campo {nome} não tem opções.")
    if c.tipo == TipoCampo.TABELA and not c.colunas:
        erro(c.id, f"A tabela {nome} não tem colunas.")
    if c.tipo in (TipoCampo.LISTA, TipoCampo.CONSULTA):
        _verificar_lista(c, existentes, catalogo, erro)
    if c.mascara is not None and c.tipo == TipoCampo.TEXTO and not padrao_valido(c.mascara):
        erro(
            c.id,
            f"O formato de {nome} precisa ter 0 (número), A (letra) ou * (os dois), "
            f"com até {LIMITE_MASCARA} caracteres.",
        )
    if (
        c.mascara is not None
        and c.tipo == TipoCampo.NUMERO
        and (not padrao_valido(c.mascara) or any(x in c.mascara for x in "A*"))
    ):
        erro(
            c.id,
            f"O formato do número {nome} só pode usar 0 (número), "
            f"com até {LIMITE_MASCARA} caracteres.",
        )
    if c.tipo == TipoCampo.INFORMATIVO and not (c.texto or "").strip():
        erro(c.id, f"O texto informativo {nome} está vazio.")


def _verificar_lista(
    c: Campo,
    existentes: set[str],
    catalogo: Catalogo,
    erro: Erro,
    dono: str | None = None,
) -> None:
    """Objeto de banco de dados (lista, texto, número ou botão)."""
    alvo = dono or c.id
    nome = f"“{c.rotulo}”"
    fonte = c.lista
    if fonte is None or not fonte.procedure:
        erro(alvo, f"O componente {nome} não tem objeto de banco de dados escolhido.")
        return
    objeto = fonte.procedure
    info = catalogo.get(objeto)
    if info is None:
        erro(alvo, f"{objeto} não está nas Fontes de dados (não existe ou não foi liberado).")
        return
    if info.objeto != fonte.objeto:
        erro(alvo, f"{objeto} não é uma {NOME_OBJETO[fonte.objeto]}.")
        return
    if info.tipo not in ("lista", "consulta"):
        erro(alvo, f"{objeto} grava dados: ela só pode ser usada na Automação do fluxo.")
        return
    botao = c.tipo == TipoCampo.CONSULTA
    if botao and not fonte.le_parametros:
        erro(alvo, f"O botão {nome} precisa de uma procedure ou função (view e tabela só leem).")
    if fonte.coluna and info.colunas and fonte.coluna not in info.colunas:
        erro(alvo, f"A coluna {fonte.coluna} não existe em {objeto}.")
    sem_id_rotulo = fonte.objeto in (TipoObjeto.VIEW, TipoObjeto.TABELA)
    if not botao and not fonte.coluna and (sem_id_rotulo or fonte.exibicao != Exibicao.LISTA):
        if fonte.le_parametros:
            erro(alvo, f"Em {nome}, escolha na Entrada e saída o OUT que vai para Este componente.")
        else:
            erro(alvo, f"Escolha a coluna de {objeto} que vai ser retornada em {nome}.")
    if not fonte.le_parametros:
        for n, f in enumerate(fonte.filtros, start=1):
            if info.colunas and f.coluna not in info.colunas:
                erro(alvo, f"O filtro {n} de {nome} usa a coluna {f.coluna}, que {objeto} não tem.")
            if f.campo:
                if f.campo not in existentes:
                    erro(
                        alvo, f"O filtro {n} de {nome} usa um campo que foi apagado (“{f.campo}”)."
                    )
                elif f.campo == c.id:
                    erro(alvo, f"O filtro {n} de {nome} depende do próprio componente.")
            elif not (f.valor or "").strip():
                erro(alvo, f"O filtro {n} de {nome} não diz o valor (componente ou valor fixo).")
        return
    for param in info.parametros:
        origem = fonte.parametros.get(param)
        if param in PARAMETROS_AUTOMATICOS:
            continue
        if not origem:
            erro(alvo, f"O parâmetro {param} de {nome} não está ligado a nenhum campo.")
        elif origem not in existentes and origem not in VALORES_DO_FORMULARIO:
            erro(alvo, f"O parâmetro {param} de {nome} usa um campo que foi apagado (“{origem}”).")
    # parâmetro adicionado à mão (ou coluna trocada para IN) que o objeto não recebe
    for param in sorted(set(fonte.parametros) - set(info.parametros)):
        erro(alvo, f"{objeto} não recebe o parâmetro {param} (IN de {nome}).")
    entradas = set(fonte.parametros.values())
    for coluna, destino in fonte.saidas.items():
        if destino in entradas:
            erro(alvo, f"{nome} devolve a coluna {coluna} para um componente que é entrada (IN).")
        if info.colunas and coluna not in info.colunas:
            erro(alvo, f"{nome} preenche com a coluna {coluna}, que {objeto} não devolve.")
        if destino not in existentes:
            erro(alvo, f"{nome} preenche um campo que foi apagado (“{destino}”).")


# ---------- etapas e setas ----------


def _verificar_etapas(
    p: Processo,
    catalogo: Mapping[str, ProcedureInfo],
    campos: set[str],
    problemas: list[Problema],
    funcoes: Mapping[str, int] | None = None,
) -> None:
    def erro(etapa: str | None, msg: str) -> None:
        problemas.append(Problema("etapas", etapa, msg))

    ids = [e.id for e in p.etapas]
    for i in sorted({i for i in ids if ids.count(i) > 1}):
        erro(i, f"Há duas etapas com o mesmo identificador (“{i}”). Apague uma e desenhe de novo.")
    existentes = set(ids)
    inicios = [e for e in p.etapas if e.tipo == TipoEtapa.INICIO]
    if not inicios:
        erro(None, "O processo precisa ter pelo menos uma etapa de início.")
    if p.funcao_cancelar and funcoes is not None and p.funcao_cancelar not in funcoes:
        erro(None, "A função que pode cancelar os pedidos foi apagada: escolha outra em Começar.")
    if len(inicios) > 1:
        for e in inicios:
            r = e.responsavel
            if r and r.funcao and funcoes is not None and r.funcao not in funcoes:
                erro(e.id, f"O início “{e.titulo}” usa uma função que foi apagada.")
    if not any(e.tipo == TipoEtapa.FIM for e in p.etapas):
        erro(None, "O processo precisa ter pelo menos uma etapa de fim.")
    for de, para in p.transicoes:
        if de not in existentes or para not in existentes:
            erro(
                None,
                "Há uma seta solta no desenho: ligue as duas pontas a etapas ou apague a seta.",
            )

    origens_validas = campos | VALORES_DO_SISTEMA
    for e in p.etapas:
        nome = f"“{e.titulo}”"
        for cid in sorted(set(e.campos) - campos):
            erro(e.id, f"A etapa {nome} cita o campo “{cid}”, que não existe mais.")
        if e.campos and e.tipo not in (TipoEtapa.INICIO, TipoEtapa.APROVACAO, TipoEtapa.TAREFA):
            erro(e.id, f"A etapa {nome} não mostra formulário: tire os campos dela.")
        if e.ao_vencer:
            if e.ao_vencer not in existentes:
                erro(e.id, f"“Se o prazo vencer” da etapa {nome} aponta para etapa que não existe.")
            elif e.prazo_dias_uteis is None:
                erro(e.id, f"A etapa {nome} diz para onde ir se o prazo vencer, mas não tem prazo.")
        if e.ao_reprovar:
            if e.tipo != TipoEtapa.APROVACAO:
                erro(e.id, f"Só aprovação tem “se reprovar”: confira a etapa {nome}.")
            elif e.ao_reprovar not in existentes:
                erro(e.id, f"“Se reprovar” da etapa {nome} aponta para uma etapa que não existe.")
        if e.tipo == TipoEtapa.SUBPROCESSO:
            if not re.fullmatch(r"[A-Z]{2,5}\.\d{2}", e.processo_destino or ""):
                erro(e.id, f"A etapa {nome} não diz qual processo abrir (ex.: RH.03).")
            elif e.processo_destino == p.codigo:
                erro(e.id, f"A etapa {nome} abriria o próprio processo de novo.")
            for campo_de_la, origem in e.parametros.items():
                if origem not in origens_validas:
                    erro(e.id, f"A etapa {nome} manda “{origem}” para {campo_de_la}: não existe.")
        if e.tipo in (TipoEtapa.APROVACAO, TipoEtapa.TAREFA):
            r = e.responsavel
            tipo = r.tipo_efetivo() if r else None
            if r is None or tipo is None:
                erro(
                    e.id,
                    f"A etapa {nome} não tem responsável: coloque-a numa função.",
                )
            elif tipo == TipoResponsavel.PROCEDURE:
                if not r.procedure:
                    erro(e.id, f"A etapa {nome} não diz qual procedure define o responsável.")
                else:
                    _parametros(
                        e.id,
                        nome,
                        r.procedure,
                        r.parametros,
                        "responsavel",
                        catalogo,
                        origens_validas,
                        erro,
                    )
            elif tipo == TipoResponsavel.FUNCAO:
                if not r.funcao:
                    erro(e.id, f"A etapa {nome} está numa função sem nada escolhido.")
                elif funcoes is not None and r.funcao not in funcoes:
                    erro(e.id, f"A etapa {nome} usa uma função que foi apagada.")
                elif funcoes is not None and not funcoes[r.funcao]:
                    erro(e.id, f"A função “{r.descricao}” não tem ninguém: adicione pessoas.")
                if r.campo_loja and r.campo_loja not in campos:
                    erro(
                        e.id,
                        f"A função “{r.descricao}” pega a loja do campo “{r.campo_loja}”, "
                        "que não existe.",
                    )
            elif tipo == TipoResponsavel.GRUPO and not (r.grupo or "").strip():
                erro(e.id, f"A etapa {nome} não diz qual grupo do AD é o responsável.")
            elif tipo == TipoResponsavel.USUARIOS and not r.usuarios:
                erro(e.id, f"A etapa {nome} não tem nenhuma pessoa escolhida como responsável.")
            elif tipo == TipoResponsavel.GERENTE_LOJA:
                if not r.campo_loja:
                    erro(e.id, f"A etapa {nome} não diz em qual campo está a loja do pedido.")
                elif r.campo_loja not in campos:
                    erro(e.id, f"A etapa {nome} usa o campo “{r.campo_loja}”, que não existe.")
        if e.tipo == TipoEtapa.AUTOMACAO:
            if not e.procedure:
                erro(e.id, f"A automação {nome} não tem procedure escolhida.")
            else:
                _parametros(
                    e.id, nome, e.procedure, e.parametros, "acao", catalogo, origens_validas, erro
                )
        if e.tipo == TipoEtapa.REGRA:
            try:
                validar(e.se)
            except CondicaoInvalida:
                erro(e.id, f"A condição da regra {nome} é inválida.")
            if e.se is None:
                erro(e.id, f"A regra {nome} não tem condição.")
            else:
                for citado in campos_citados(e.se) - campos:
                    erro(e.id, f"A regra {nome} usa o campo “{citado}”, que não existe.")
            for lado, destino in (("Sim", e.entao), ("Não", e.senao)):
                if not destino:
                    erro(e.id, f"A regra {nome} não diz para onde ir quando a resposta é {lado}.")
                elif destino not in existentes:
                    erro(e.id, f"A regra {nome} aponta para uma etapa que não existe.")
        if e.tipo != TipoEtapa.FIM and not p.saidas(e.id):
            erro(e.id, f"A etapa {nome} não tem saída: ligue-a à próxima etapa.")
        if e.tipo == TipoEtapa.FIM and p.saidas(e.id) and p.transicoes:
            erro(e.id, f"A etapa de fim {nome} não pode ter seta saindo.")

    if inicios:
        alcancadas = set().union(*(_alcancaveis(p, i.id) for i in inicios))
        for e in p.etapas:
            if e.id not in alcancadas:
                erro(e.id, f"A etapa “{e.titulo}” nunca é alcançada a partir do início.")


def _parametros(
    etapa_id: str,
    nome: str,
    procedure: str,
    ligados: Mapping[str, str],
    tipo_esperado: str,
    catalogo: Catalogo,
    origens_validas: set[str],
    erro: Erro,
) -> None:
    info = catalogo.get(procedure)
    if info is None:
        erro(etapa_id, f"A procedure {procedure} da etapa {nome} não está liberada no catálogo.")
        return
    if info.tipo != tipo_esperado:
        erro(etapa_id, f"{procedure} não serve para esta etapa (é do tipo {info.tipo}).")
    for param in info.parametros:
        if param in PARAMETROS_AUTOMATICOS:
            continue
        origem = ligados.get(param)
        if origem is None:
            erro(etapa_id, f"O parâmetro {param} da etapa {nome} não está ligado.")
        elif origem not in origens_validas:
            erro(etapa_id, f"O parâmetro {param} da etapa {nome} usa “{origem}”, que não existe.")
    for param in set(ligados) - set(info.parametros):
        erro(etapa_id, f"{procedure} não tem o parâmetro {param}.")


def _alcancaveis(p: Processo, inicio: str) -> set[str]:
    vistos: set[str] = set()
    fila = [inicio]
    while fila:
        atual = fila.pop()
        if atual in vistos or p.etapa(atual) is None:
            continue
        vistos.add(atual)
        fila.extend(p.saidas(atual))
    return vistos
