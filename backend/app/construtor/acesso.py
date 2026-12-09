"""Campos por etapa: o que cada início e cada atividade mostra, pede ou esconde.

O formulário é um só para o processo inteiro. Cada etapa diz o que faz com cada campo
(`Etapa.campos`):
- no início, o campo que não está na lista segue o formulário; o que alguma atividade humana
  preenche (e o início não cita) fica escondido, porque é a parte de outra pessoa;
- na atividade humana, o campo que não está na lista fica só para ver.
"""

from app.construtor.definicao import AcessoCampo, Etapa, Processo, TipoEtapa
from app.formularios.esquema import Campo, Formulario, Passo, Secao

HUMANAS = (TipoEtapa.APROVACAO, TipoEtapa.TAREFA)
PREENCHE = (AcessoCampo.EDITAVEL, AcessoCampo.OBRIGATORIO)


def campos_das_atividades(p: Processo) -> set[str]:
    """Campos que alguma atividade humana preenche (a parte de cada pessoa)."""
    return {
        cid for e in p.etapas if e.tipo in HUMANAS for cid, a in e.campos.items() if a in PREENCHE
    }


def acesso(p: Processo, etapa: Etapa, campo: Campo) -> AcessoCampo:
    if campo.id in etapa.campos:
        return etapa.campos[campo.id]
    if etapa.tipo != TipoEtapa.INICIO:
        return AcessoCampo.LEITURA
    if campo.id in campos_das_atividades(p):
        return AcessoCampo.OCULTO
    if campo.somente_leitura:
        return AcessoCampo.LEITURA
    return AcessoCampo.OBRIGATORIO if campo.obrigatorio else AcessoCampo.EDITAVEL


def _ajustar(c: Campo, a: AcessoCampo) -> Campo:
    return c.model_copy(
        update={
            "obrigatorio": a == AcessoCampo.OBRIGATORIO
            or (c.obrigatorio and a == AcessoCampo.LEITURA),
            "somente_leitura": a == AcessoCampo.LEITURA,
        }
    )


def _filtrar(p: Processo, etapa: Etapa, manter: tuple[AcessoCampo, ...]) -> Formulario:
    passos = []
    for passo in p.formulario.passos:
        secoes = []
        for s in passo.secoes:
            campos = [_ajustar(c, a) for c in s.campos if (a := acesso(p, etapa, c)) in manter]
            if campos:
                secoes.append(Secao(titulo=s.titulo, campos=campos))
        if secoes:
            passos.append(Passo(titulo=passo.titulo, secoes=secoes))
    return Formulario(passos=passos)


def formulario_do_inicio(p: Processo, inicio: Etapa) -> Formulario:
    """O formulário de abertura por este início (sem os campos escondidos)."""
    if not inicio.campos and not campos_das_atividades(p):
        return p.formulario  # processo sem campos por etapa: o formulário como sempre foi
    return _filtrar(p, inicio, (AcessoCampo.LEITURA, *PREENCHE))


def formulario_da_tarefa(p: Processo, etapa: Etapa) -> Formulario:
    """Só os campos que a pessoa preenche nesta atividade (o resto aparece nos dados)."""
    return _filtrar(p, etapa, PREENCHE)


def ocultos_no_pedido(p: Processo, inicio: Etapa | None) -> set[str]:
    """Campos que não aparecem nos dados enquanto estão vazios: a parte das atividades e o
    que o início usado escondeu."""
    ocultos = campos_das_atividades(p)
    if inicio:
        ocultos |= {
            c.id for c in p.formulario.campos() if acesso(p, inicio, c) == AcessoCampo.OCULTO
        }
    return ocultos
