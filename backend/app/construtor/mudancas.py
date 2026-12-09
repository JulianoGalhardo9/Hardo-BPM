"""O que mudou entre a versão de produção e a de homologação, em frases curtas.

Aparece antes de pedir o envio para produção e para quem aprova.
"""

from app.construtor import numeracao
from app.construtor.definicao import Etapa, Processo

_TIPOS = {
    "inicio": "início",
    "aprovacao": "aprovação",
    "tarefa": "tarefa",
    "regra": "decisão",
    "automacao": "automação",
    "aviso": "aviso",
    "fim": "fim",
}


def _etapa(e: Etapa) -> str:
    return f"{_TIPOS.get(e.tipo, e.tipo)} “{e.titulo}”"


def _prazo(e: Etapa) -> str:
    n = e.prazo_dias_uteis
    if not n:
        return "sem limite"
    return f"{n} dia útil" if n == 1 else f"{n} dias úteis"


def _mudancas_da_etapa(a: Etapa, b: Etapa) -> list[str]:
    nome = _etapa(b)
    saida = []
    if a.titulo != b.titulo:
        saida.append(f"Etapa “{a.titulo}” passou a se chamar “{b.titulo}”.")
    resp_a = a.responsavel.descricao if a.responsavel else "—"
    resp_b = b.responsavel.descricao if b.responsavel else "—"
    if a.responsavel != b.responsavel:
        saida.append(f"Responsável da {nome}: {resp_a} → {resp_b}.")
    if a.prazo_dias_uteis != b.prazo_dias_uteis and b.tipo == "aprovacao":
        saida.append(f"Prazo da {nome}: {_prazo(a)} → {_prazo(b)}.")
    if a.procedure != b.procedure:
        saida.append(f"Procedure da {nome}: {a.procedure or '—'} → {b.procedure or '—'}.")
    elif a.parametros != b.parametros:
        saida.append(f"Parâmetros da {nome} mudaram.")
    if (a.se, a.entao, a.senao) != (b.se, b.entao, b.senao):
        saida.append(f"Regra da {nome} mudou.")
    return saida


def listar(antes: Processo | None, depois: Processo) -> list[str]:
    """Frases do que mudou; `antes` vazio = processo novo."""
    if antes is None:
        campos = len(depois.formulario.campos())
        humanas = sum(1 for e in depois.etapas if e.tipo in ("aprovacao", "tarefa"))
        return [
            f"Processo novo: {len(depois.etapas)} etapas ({humanas} com pessoas) e "
            f"{campos} componentes no formulário."
        ]
    saida: list[str] = []
    for atributo, nome in (("nome", "Nome"), ("area", "Área"), ("descricao", "Descrição")):
        va, vb = getattr(antes, atributo), getattr(depois, atributo)
        if va != vb:
            saida.append(
                f"{nome}: “{va or '—'}” → “{vb or '—'}”."
                if nome != "Descrição"
                else "Descrição mudou."
            )

    # fluxo
    ea = {e.id: e for e in antes.etapas}
    eb = {e.id: e for e in depois.etapas}
    saida += [f"Etapa nova: {_etapa(e)}." for i, e in eb.items() if i not in ea]
    saida += [f"Etapa removida: {_etapa(e)}." for i, e in ea.items() if i not in eb]
    for i in ea.keys() & eb.keys():
        saida += _mudancas_da_etapa(ea[i], eb[i])
    _, setas_a = numeracao._fluxo(antes)
    _, setas_b = numeracao._fluxo(depois)
    if set(setas_a) != set(setas_b) and ea.keys() == eb.keys():
        saida.append("O caminho do fluxo (setas) mudou.")

    # formulário
    ca = {c.id: c for c in antes.formulario.campos()}
    cb = {c.id: c for c in depois.formulario.campos()}
    saida += [f"Componente novo: “{c.rotulo}”." for i, c in cb.items() if i not in ca]
    saida += [f"Componente removido: “{c.rotulo}”." for i, c in ca.items() if i not in cb]
    for i in ca.keys() & cb.keys():
        a, b = ca[i], cb[i]
        if a.rotulo != b.rotulo:
            saida.append(f"Componente “{a.rotulo}” passou a se chamar “{b.rotulo}”.")
        elif a.model_dump(exclude={"largura"}) != b.model_dump(exclude={"largura"}):
            saida.append(f"Componente “{b.rotulo}” mudou.")
    abas_a = [p.titulo for p in antes.formulario.passos]
    abas_b = [p.titulo for p in depois.formulario.passos]
    if abas_a != abas_b:
        saida.append(f"Abas do formulário: {', '.join(abas_a)} → {', '.join(abas_b)}.")

    if antes.exportacao != depois.exportacao:
        saida.append("Exportar dados mudou.")
    if not saida and antes.raias != depois.raias:
        saida.append("Funções das raias mudaram.")
    return saida or ["Só o desenho mudou (posição das caixas)."]
