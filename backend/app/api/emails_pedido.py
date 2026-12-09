"""E-mails dos pedidos (decidido em 09/12/2026: só os principais).

- tarefa nova → quem deve fazer;
- aprovado, reprovado e concluído → quem pediu (um e-mail por ação, nunca para quem agiu);
- cancelado → quem pediu e quem estava com tarefa aberta, menos quem cancelou;
- erro de automação → quem pediu, sem o motivo técnico.

Comentários, "pegou" e "devolveu" ficam só no sino.
"""

from app.api import deps
from app.infra.email import Destinatario
from app.infra.usuarios import RepositorioUsuarios
from app.motor.motor import Instancia, Status, Tarefa


def _contatos(usuarios: RepositorioUsuarios | None) -> dict[str, Destinatario]:
    if usuarios is None:
        return {}
    return {u.login: Destinatario(u.nome, u.email) for u in usuarios.listar() if u.ativo}


def _para(
    logins: set[str] | tuple[str, ...], usuarios: RepositorioUsuarios | None
) -> list[Destinatario]:
    contatos = _contatos(usuarios)
    return [contatos.get(login, Destinatario(login, None)) for login in sorted(logins)]


def _nome(login: str | None, usuarios: RepositorioUsuarios | None) -> str:
    if not login:
        return "o sistema"
    c = _contatos(usuarios).get(login)
    return c.nome if c else login


def _assunto(inst: Instancia, texto: str) -> str:
    return ("[TESTE] " if inst.teste else "") + f"{texto} · #{inst.protocolo}"


def _enviar(inst: Instancia, para: list[Destinatario], assunto: str, texto: str, link: str) -> None:
    if para:
        deps.get_enviador().enviar(
            para, _assunto(inst, assunto), texto, protocolo=inst.protocolo, link=link
        )


def tarefa_nova(
    t: Tarefa, inst: Instancia, nome_processo: str, usuarios: RepositorioUsuarios | None
) -> None:
    linhas = [
        f"{_nome(inst.solicitante, usuarios)} abriu o pedido #{inst.protocolo} "
        f"({nome_processo}) e a etapa “{t.titulo}” está com você."
    ]
    if t.compartilhada:
        linhas.append(
            "A tarefa caiu para a sua função: quem for fazer usa “Pegar para mim” em Pendências."
        )
    if t.prazo:
        linhas.append(f"Prazo: {t.prazo.strftime('%d/%m/%Y')}.")
    _enviar(
        inst,
        _para(t.responsaveis, usuarios),
        f"Nova tarefa: {t.titulo}",
        "\n\n".join(linhas),
        f"/tarefas/{inst.protocolo}",
    )


def apos_acao(
    inst: Instancia,
    nome_processo: str,
    antes: int,
    usuarios: RepositorioUsuarios | None,
) -> None:
    """Depois de enviar ou decidir: um e-mail para quem pediu com o resultado da ação."""
    novos = inst.eventos[antes:]
    tipos = {e.tipo for e in novos}
    decisao = next((e for e in reversed(novos) if e.tipo in ("aprovado", "reprovado")), None)
    quem = _nome(decisao.usuario if decisao else None, usuarios)
    motivo = f"\n\nObservação: {decisao.detalhe}" if decisao and decisao.detalhe else ""

    if "reprovado" in tipos and decisao and inst.status == Status.EM_ANDAMENTO:
        # reprovar que não encerra (ex.: pendências na homologação): o pedido volta uma etapa
        assunto = f"Pedido devolvido: {decisao.titulo.split(':')[0]}"
        texto = (
            f"{quem} devolveu o seu pedido #{inst.protocolo} ({nome_processo}) "
            f"para correção. Ele segue sozinho depois de corrigido.{motivo}"
        )
    elif "reprovado" in tipos and decisao:
        assunto = "Pedido reprovado"
        texto = f"{quem} reprovou o seu pedido #{inst.protocolo} ({nome_processo}).{motivo}"
    elif "concluido" in tipos and inst.status == Status.CONCLUIDA:
        assunto = "Pedido concluído"
        texto = f"O seu pedido #{inst.protocolo} ({nome_processo}) foi concluído."
        if decisao:
            texto += f"\n\nÚltima aprovação: {quem}.{motivo}"
    elif decisao:
        assunto = f"Aprovado: {decisao.titulo.split(':')[0]}"
        texto = (
            f"{quem} aprovou o seu pedido #{inst.protocolo} ({nome_processo}). "
            f"Ele segue para a próxima etapa.{motivo}"
        )
    else:
        return
    if decisao and decisao.usuario == inst.solicitante:
        return  # quem pediu foi quem decidiu: não precisa avisar a si mesmo
    _enviar(inst, _para({inst.solicitante}, usuarios), assunto, texto, f"/pedidos/{inst.protocolo}")


def cancelado(
    inst: Instancia,
    nome_processo: str,
    envolvidos: set[str],
    autor: str,
    motivo: str,
    usuarios: RepositorioUsuarios | None,
) -> None:
    texto = (
        f"{_nome(autor, usuarios)} cancelou o pedido #{inst.protocolo} ({nome_processo})."
        f"\n\nMotivo: {motivo}"
    )
    _enviar(
        inst,
        _para(envolvidos - {autor}, usuarios),
        "Pedido cancelado",
        texto,
        f"/pedidos/{inst.protocolo}",
    )


def erro_automacao(
    inst: Instancia, nome_processo: str, usuarios: RepositorioUsuarios | None
) -> None:
    texto = (
        f"O seu pedido #{inst.protocolo} ({nome_processo}) foi encerrado por um erro no sistema."
        f"\n\nAbra um chamado com a TI informando o protocolo #{inst.protocolo}."
    )
    _enviar(
        inst,
        _para({inst.solicitante}, usuarios),
        "Pedido encerrado por erro no sistema",
        texto,
        f"/pedidos/{inst.protocolo}",
    )
