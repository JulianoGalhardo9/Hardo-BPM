"""Gera um desenho BPMN 2.0 (XML com posições) a partir das etapas de um processo.

Usado para processos que ainda não têm desenho: uma Pool com uma raia por responsável
(Solicitante, cada papel humano e Sistema), as etapas em sequência e as setas entre elas.
"""

from xml.sax.saxutils import escape, quoteattr

from app.construtor.definicao import (
    Etapa,
    Processo,
    Raia,
    Responsavel,
    TipoEtapa,
    TipoResponsavel,
)

TIPO_BPMN = {
    TipoEtapa.INICIO: "startEvent",
    TipoEtapa.FIM: "endEvent",
    TipoEtapa.APROVACAO: "userTask",
    TipoEtapa.TAREFA: "userTask",
    TipoEtapa.AUTOMACAO: "serviceTask",
    TipoEtapa.AVISO: "sendTask",
    TipoEtapa.REGRA: "exclusiveGateway",
    TipoEtapa.SUBPROCESSO: "callActivity",
}
# setas das atividades que não são o caminho normal (o construtor lê o rótulo)
ROTULO_REPROVAR = "Reprovado"
ROTULO_VENCER = "Prazo vencido"
TAMANHO = {"startEvent": (36, 36), "endEvent": (36, 36), "exclusiveGateway": (50, 50)}
TAMANHO_TAREFA = (120, 80)

POOL_X, POOL_Y = 40, 40
ROTULO_POOL = 30  # faixa vertical com o nome da pool
ALTURA_RAIA = 150
PASSO_X = 180
INICIO_X = POOL_X + ROTULO_POOL + 70


def _ordem(p: Processo) -> list[Etapa]:
    """Etapas em ordem de caminhada a partir do início (as soltas vão no fim)."""
    vistos: list[str] = []
    fila = [e.id for e in p.inicios()]
    while fila:
        atual = fila.pop(0)
        if atual in vistos or p.etapa(atual) is None:
            continue
        vistos.append(atual)
        fila.extend(p.saidas(atual))
    resto = [e.id for e in p.etapas if e.id not in vistos]
    return [e for i in vistos + resto if (e := p.etapa(i))]


def _chave_raia(e: Etapa, fim: str = "Solicitante") -> str:
    if e.tipo == TipoEtapa.INICIO and e.responsavel:
        return e.responsavel.descricao  # início feito por uma função (ex.: a supervisora)
    if e.tipo == TipoEtapa.FIM:
        return fim
    if e.tipo == TipoEtapa.INICIO:
        return "Solicitante"
    if e.tipo in (TipoEtapa.APROVACAO, TipoEtapa.TAREFA):
        return e.responsavel.descricao if e.responsavel else "Responsável"
    return "Sistema"


def gerar(p: Processo) -> tuple[str, list[Raia]]:
    etapas = _ordem(p)
    # o fim fica na raia de quem abre (o primeiro início)
    inicios = p.inicios()
    fim = _chave_raia(inicios[0]) if inicios else "Solicitante"

    def _chave(e: Etapa) -> str:
        return _chave_raia(e, fim)

    nomes_raia: list[str] = []
    for e in etapas:
        k = _chave(e)
        if k not in nomes_raia:
            nomes_raia.append(k)
    # Solicitante primeiro e Sistema por último, como na leitura natural do fluxo
    nomes_raia.sort(key=lambda n: (n != "Solicitante", n == "Sistema"))

    raias: list[Raia] = []
    for i, nome in enumerate(nomes_raia, start=1):
        if nome == "Solicitante":
            resp: Responsavel | None = Responsavel(
                descricao="Solicitante", tipo=TipoResponsavel.SOLICITANTE
            )
        elif nome == "Sistema":
            resp = None
        else:
            modelo = next(
                (e.responsavel for e in etapas if e.responsavel and _chave(e) == nome), None
            )
            resp = modelo.model_copy() if modelo else None
        raias.append(Raia(id=f"raia_{i}", nome=nome, responsavel=resp))
    raia_de = {e.id: raias[nomes_raia.index(_chave(e))].id for e in etapas}

    # posições: coluna pela ordem (ou pela posição gravada na etapa), linha pela raia
    centro: dict[str, tuple[float, float]] = {}
    caixa: dict[str, tuple[float, float, float, float]] = {}
    # posição gravada só vale se alguém a definiu (etapas antigas ficam todas em x = 0)
    usa_posicao = any(e.posicao and e.posicao.x for e in etapas)
    for col, e in enumerate(etapas):
        tipo = TIPO_BPMN[e.tipo]
        w, h = TAMANHO.get(tipo, TAMANHO_TAREFA)
        linha = nomes_raia.index(_chave(e))
        cx = INICIO_X + (e.posicao.x if usa_posicao and e.posicao else col) * PASSO_X
        cy = POOL_Y + linha * ALTURA_RAIA + ALTURA_RAIA / 2
        centro[e.id] = (cx, cy)
        caixa[e.id] = (cx - w / 2, cy - h / 2, w, h)

    # setas
    setas: list[tuple[str, str, str, str | None]] = []
    for e in etapas:
        if e.tipo == TipoEtapa.REGRA:
            for destino, rotulo in ((e.entao, "Sim"), (e.senao, "Não")):
                if destino and p.etapa(destino):
                    setas.append((f"seta_{len(setas) + 1}", e.id, destino, rotulo))
        else:
            prox = p.proxima(e.id)
            if prox and p.etapa(prox):
                setas.append((f"seta_{len(setas) + 1}", e.id, prox, None))
        for destino, rotulo in ((e.ao_reprovar, ROTULO_REPROVAR), (e.ao_vencer, ROTULO_VENCER)):
            if destino and p.etapa(destino):
                setas.append((f"seta_{len(setas) + 1}", e.id, destino, rotulo))

    colunas = max((c[0] + c[2] for c in caixa.values()), default=INICIO_X) - INICIO_X
    largura_pool = INICIO_X - POOL_X + colunas + 120
    altura_pool = ALTURA_RAIA * len(raias)
    nome_pool = quoteattr(f"{p.codigo} {p.nome}")

    x: list[str] = []
    x.append(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<bpmn:definitions xmlns:bpmn="http://www.omg.org/spec/BPMN/20100524/MODEL" '
        'xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" '
        'xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" '
        'xmlns:di="http://www.omg.org/spec/DD/20100524/DI" '
        'id="Definicoes" targetNamespace="http://bpmn.io/schema/bpmn">'
    )
    x.append(
        '<bpmn:collaboration id="Colaboracao">'
        f'<bpmn:participant id="Pool" name={nome_pool} processRef="Processo"/>'
        "</bpmn:collaboration>"
    )
    x.append('<bpmn:process id="Processo" isExecutable="false"><bpmn:laneSet id="Raias">')
    for r in raias:
        refs = "".join(
            f"<bpmn:flowNodeRef>{e.id}</bpmn:flowNodeRef>" for e in etapas if raia_de[e.id] == r.id
        )
        x.append(f"<bpmn:lane id={quoteattr(r.id)} name={quoteattr(r.nome)}>{refs}</bpmn:lane>")
    x.append("</bpmn:laneSet>")
    for e in etapas:
        tipo = TIPO_BPMN[e.tipo]
        entra = "".join(
            f"<bpmn:incoming>{s}</bpmn:incoming>" for s, _a, b, _r in setas if b == e.id
        )
        sai = "".join(f"<bpmn:outgoing>{s}</bpmn:outgoing>" for s, a, _b, _r in setas if a == e.id)
        atributos = f"id={quoteattr(e.id)} name={quoteattr(e.titulo)}"
        x.append(f"<bpmn:{tipo} {atributos}>{entra}{sai}</bpmn:{tipo}>")
    for s, a, b, nome_seta in setas:
        rotulo_xml = f" name={quoteattr(nome_seta)}" if nome_seta else ""
        x.append(f'<bpmn:sequenceFlow id="{s}" sourceRef="{a}" targetRef="{b}"{rotulo_xml}/>')
    x.append("</bpmn:process>")

    x.append(
        '<bpmndi:BPMNDiagram id="Diagrama"><bpmndi:BPMNPlane id="Plano" bpmnElement="Colaboracao">'
    )
    x.append(
        f'<bpmndi:BPMNShape id="Pool_di" bpmnElement="Pool" isHorizontal="true">'
        f'<dc:Bounds x="{POOL_X}" y="{POOL_Y}" width="{largura_pool}" height="{altura_pool}"/>'
        "</bpmndi:BPMNShape>"
    )
    for i, r in enumerate(raias):
        x.append(
            f'<bpmndi:BPMNShape id="{r.id}_di" bpmnElement="{r.id}" isHorizontal="true">'
            f'<dc:Bounds x="{POOL_X + ROTULO_POOL}" y="{POOL_Y + i * ALTURA_RAIA}" '
            f'width="{largura_pool - ROTULO_POOL}" height="{ALTURA_RAIA}"/></bpmndi:BPMNShape>'
        )
    for e in etapas:
        sx, sy, sw, sh = caixa[e.id]
        x.append(
            f'<bpmndi:BPMNShape id="{e.id}_di" bpmnElement="{e.id}">'
            f'<dc:Bounds x="{sx:.0f}" y="{sy:.0f}" width="{sw:.0f}" height="{sh:.0f}"/>'
            "</bpmndi:BPMNShape>"
        )
    for s, a, b, _r in setas:
        ax, ay, aw, ah = caixa[a]
        bx, by, bw, bh = caixa[b]
        x1, y1 = ax + aw, ay + ah / 2
        x2, y2 = bx, by + bh / 2
        if x2 < x1:  # volta para trás: sai por baixo e entra por baixo
            pontos = [
                (ax + aw / 2, ay + ah),
                (ax + aw / 2, max(ay + ah, by + bh) + 30),
                (bx + bw / 2, max(ay + ah, by + bh) + 30),
                (bx + bw / 2, by + bh),
            ]
        elif abs(y1 - y2) < 1:
            pontos = [(x1, y1), (x2, y2)]
        else:
            meio = (x1 + x2) / 2
            pontos = [(x1, y1), (meio, y1), (meio, y2), (x2, y2)]
        wps = "".join(f'<di:waypoint x="{px:.0f}" y="{py:.0f}"/>' for px, py in pontos)
        x.append(f'<bpmndi:BPMNEdge id="{s}_di" bpmnElement="{s}">{wps}</bpmndi:BPMNEdge>')
    x.append("</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>")
    return "".join(x), raias


__all__ = ["gerar", "escape"]
