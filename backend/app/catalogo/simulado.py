"""Catálogo SIMULADO (protótipo): procedures, views, tabelas e funções.

Nenhuma chamada sai da máquina e nenhum banco é tocado. Os nomes imitam o padrão
real (prefixo do processo em dbo), mas os dados são fictícios.

No MVP, esta classe é trocada por um executor que só faz `EXEC` das procedures
habilitadas no catálogo e `SELECT` nas views, tabelas e funções liberadas, sempre com
parâmetros e nomes conferidos — nunca ALTER, nunca escrita em dbo (ver CLAUDE.md).
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

Linha = dict[str, Any]


class ProcedureNaoLiberada(Exception):
    pass


@dataclass(frozen=True)
class ProcedureSimulada:
    nome: str
    tipo: str  # "lista", "consulta", "acao" ou "responsavel"
    descricao: str
    parametros: tuple[str, ...]
    executar: Callable[[Mapping[str, Any]], list[Linha]]
    colunas: tuple[str, ...] = ()  # o que devolve
    objeto: str = "proc"  # "proc", "view", "tabela" ou "funcao"


# usos que o formulário pode ler (as ações gravam e ficam na Automação do fluxo)
TIPOS_DO_FORMULARIO = ("lista", "consulta")


# lojas fictícias por marca (códigos 1xx Alfa, 2xx Beta, 3xx Gama)
_LOJAS_POR_MARCA = {
    "Alfa": ["CENTRO", "SHOPPING NORTE", "AVENIDA"],
    "Beta": ["PRAÇA", "VILA NOVA"],
    "Gama": ["SERRA", "LITORAL"],
}
_PREFIXO_MARCA = {"Alfa": 100, "Beta": 200, "Gama": 300}
_FILIAIS = [
    {"id": str(_PREFIXO_MARCA[marca] + i), "rotulo": f"{marca.upper()} {nome}", "marca": marca}
    for marca, nomes in _LOJAS_POR_MARCA.items()
    for i, nome in enumerate(nomes, start=1)
] + [{"id": "900", "rotulo": "MATRIZ - ESCRITÓRIO", "marca": ""}]

# (filial, chapa, nome, cpf, cargo, e-mail) — pessoas fictícias
_FUNCIONARIOS = [
    ("101", "200101", "MARINA ALVES TEIXEIRA", "000.000.001-91", "GERENTE LOJA", ""),
    ("101", "200102", "PAULO HENRIQUE DIAS", "000.000.002-72", "VENDEDOR", ""),
    ("102", "200201", "RENATA BORGES LIMA", "000.000.004-34", "GERENTE LOJA", ""),
    ("102", "200202", "TIAGO NUNES FARIA", "000.000.005-15", "VENDEDOR", ""),
    ("103", "200301", "CAMILA DUARTE SILVA", "000.000.006-04", "SUBGERENTE", ""),
    (
        "900",
        "100901",
        "FELIPE MARTINS CRUZ",
        "000.000.007-87",
        "ANALISTA FINANCEIRO",
        "felipe.cruz@exemplo.com.br",
    ),
]

# colaboradores por filial: (filial, código, nome) — fictícios
_COLABORADORES = [
    ("101", "C101", "PAULO HENRIQUE DIAS"),
    ("101", "C102", "LETICIA ROCHA MOURA"),
    ("102", "C201", "TIAGO NUNES FARIA"),
    ("103", "C301", "CAMILA DUARTE SILVA"),
]

# centros de custo por filial: (filial, código, data, descrição, orçamento, responsável)
_CENTROS_CUSTO = [
    ("101", "0025847", "01/12/2026", "OPERAÇÃO DA LOJA", 877.60, "C101"),
    ("101", "0025851", "01/12/2026", "MARKETING LOCAL", 349.90, "C102"),
    ("102", "0031177", "01/12/2026", "OPERAÇÃO DA LOJA", 499.00, "C201"),
    ("103", "0040021", "01/12/2026", "OPERAÇÃO DA LOJA", 189.90, "C301"),
]


def _brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _filiais(p: Mapping[str, Any]) -> list[Linha]:
    tipo = p.get("@tipo_funcionario")
    if tipo == "matriz":
        return [f for f in _FILIAIS if f["id"] == "900"]
    if tipo == "loja":
        return [f for f in _FILIAIS if f["id"] != "900"]
    return list(_FILIAIS)


def _funcionarios(p: Mapping[str, Any]) -> list[Linha]:
    filial = str(p.get("@filial") or "")
    return [
        {"id": chapa, "rotulo": nome, "cpf": cpf, "chapa": chapa, "cargo": cargo, "email": email}
        for (fil, chapa, nome, cpf, cargo, email) in _FUNCIONARIOS
        if fil == filial
    ]


def _lojas(_p: Mapping[str, Any]) -> list[Linha]:
    return [f for f in _FILIAIS if f["id"] != "900"]


def _lojas_por_marca(p: Mapping[str, Any]) -> list[Linha]:
    marca = p.get("@marca")
    return [f for f in _lojas(p) if not marca or f["marca"] == marca]


def _centros_custo(p: Mapping[str, Any]) -> list[Linha]:
    filial = str(p.get("@filial") or "")
    return [
        {
            "id": cod,
            "rotulo": f"Centro:{cod} / {desc} / Orçamento do mês:{_brl(valor)}",
            "centro": desc,
            "orcamento": _brl(valor),
            "responsavel": resp,
        }
        for (fil, cod, _data, desc, valor, resp) in _CENTROS_CUSTO
        if fil == filial
    ]


def _colaboradores(p: Mapping[str, Any]) -> list[Linha]:
    filial = str(p.get("@filial") or "")
    return [
        {"id": cod, "rotulo": f"{cod} - {nome}"}
        for (fil, cod, nome) in _COLABORADORES
        if fil == filial
    ]


def _colaboradores_rede(_p: Mapping[str, Any]) -> list[Linha]:
    return [{"id": cod, "rotulo": f"{cod} - {nome}"} for (_fil, cod, nome) in _COLABORADORES]


def _gerencia_regional(_p: Mapping[str, Any]) -> list[Linha]:
    return [{"login": "bruno.costa"}]


class ErroDaProcedure(Exception):
    """Erro de negócio lançado pela procedure (RAISERROR/THROW): vai para a fila de atenção."""


def _registra_reembolso(p: Mapping[str, Any]) -> list[Linha]:
    # falha simulada, para a demonstração do suporte: o reembolso é para o próprio
    # responsável pelo centro de custo
    resp = next(
        (r for (_f, cod, *_x, r) in _CENTROS_CUSTO if cod == str(p.get("@centro_custo"))), None
    )
    if resp and resp == p.get("@colaborador"):
        raise ErroDaProcedure(
            f"Msg 50000: o colaborador {resp} é o responsável pelo centro de custo "
            f"{p.get('@centro_custo')} e não pode receber reembolso por ele."
        )
    return [{"resultado": "Reembolso registrado no financeiro (simulado)"}]


def _valida_funcionario(p: Mapping[str, Any]) -> list[Linha]:
    """Procura pelo CPF (com ou sem pontuação) entre os funcionários fictícios."""
    cpf = "".join(ch for ch in str(p.get("@cpf") or "") if ch.isdigit())
    for filial, chapa, nome, cpf_f, cargo, email in _FUNCIONARIOS:
        if cpf and cpf == "".join(ch for ch in cpf_f if ch.isdigit()):
            return [
                {
                    "nome": nome,
                    "tipo": "matriz" if filial == "900" else "loja",
                    "cargo": cargo,
                    "matricula": chapa,
                    "email": email,
                }
            ]
    return []


def _lojas_ativas(p: Mapping[str, Any]) -> list[Linha]:
    return [{"codigo": f["id"], "loja": f["rotulo"], "marca": f["marca"]} for f in _lojas(p)]


def _funcionarios_view(_p: Mapping[str, Any]) -> list[Linha]:
    return [
        {"filial": fil, "chapa": chapa, "nome": nome, "cargo": cargo}
        for (fil, chapa, nome, _cpf, cargo, _email) in _FUNCIONARIOS
    ] + [
        {"filial": fil, "chapa": cod, "nome": nome, "cargo": "ASSISTENTE"}
        for (fil, cod, nome) in _COLABORADORES
        if nome not in {f[2] for f in _FUNCIONARIOS}
    ]


def _cargos(_p: Mapping[str, Any]) -> list[Linha]:
    return [{"cargo": c} for c in sorted({f[4] for f in _FUNCIONARIOS})]


_TIPOS_DESPESA = ["Transporte", "Alimentação", "Hospedagem"]
_DEPARTAMENTOS = ["Financeiro", "RH", "TI"]


def _tipos_despesa(_p: Mapping[str, Any]) -> list[Linha]:
    return [{"codigo": i, "tipo": t} for i, t in enumerate(_TIPOS_DESPESA, start=1)]


def _departamentos(_p: Mapping[str, Any]) -> list[Linha]:
    return [{"codigo": i, "departamento": d} for i, d in enumerate(_DEPARTAMENTOS, start=1)]


def _dados_centro_custo(p: Mapping[str, Any]) -> list[Linha]:
    return [
        {"centro": desc, "orcamento": _brl(valor), "responsavel": resp}
        for (_f, cod, _d, desc, valor, resp) in _CENTROS_CUSTO
        if cod == str(p.get("@centro_custo") or "")
    ]


def _orcamento_responsavel(p: Mapping[str, Any]) -> list[Linha]:
    responsavel = str(p.get("@responsavel") or "")
    valores = [valor for (*_x, valor, resp) in _CENTROS_CUSTO if resp == responsavel]
    return [{"total": round(sum(valores), 2), "centros": len(valores)}]


def _libera_acessos(p: Mapping[str, Any]) -> list[Linha]:
    return [{"resultado": "Acessos liberados (simulado)", "chave": p.get("@chave_execucao")}]


# RH.01 (desligamento): lojas que cada pessoa atende — fictício; quem não está aqui vê todas
_LOJAS_DO_USUARIO = {"ana.ribeiro": ("101", "102"), "eva.martins": ("101", "102", "103")}

# (filial, chapa, nome, cargo)
_ATIVOS_RH = [
    ("101", "200101", "MARINA ALVES TEIXEIRA", "GERENTE LOJA"),
    ("101", "200102", "PAULO HENRIQUE DIAS", "VENDEDOR"),
    ("102", "200201", "RENATA BORGES LIMA", "GERENTE DE LOJA"),
    ("102", "200202", "TIAGO NUNES FARIA", "VENDEDOR"),
    ("103", "200301", "CAMILA DUARTE SILVA", "SUBGERENTE"),
]


def _filiais_do_usuario(p: Mapping[str, Any]) -> list[Linha]:
    minhas = _LOJAS_DO_USUARIO.get(str(p.get("@usuario") or ""))
    return [f for f in _lojas(p) if minhas is None or f["id"] in minhas]


def _ativos_rh(p: Mapping[str, Any]) -> list[Linha]:
    filial = str(p.get("@filial") or "")
    return [
        {"id": chapa, "rotulo": nome, "chapa": chapa, "cargo": cargo}
        for (fil, chapa, nome, cargo) in _ATIVOS_RH
        if fil == filial
    ]


def _aviso_por_email(p: Mapping[str, Any]) -> list[Linha]:
    return [{"resultado": "E-mail enviado (simulado)", "chave": p.get("@chave_execucao")}]


_PARAMS_AVISO_RH = ("@protocolo", "@filial", "@colaborador", "@chave_execucao")

PROCEDURES: dict[str, ProcedureSimulada] = {
    p.nome: p
    for p in [
        ProcedureSimulada(
            "TI01_LISTA_FILIAIS",
            "lista",
            "Filiais ativas",
            ("@tipo_funcionario",),
            _filiais,
            ("id", "rotulo", "marca"),
        ),
        ProcedureSimulada(
            "TI01_LISTA_FUNCIONARIOS",
            "lista",
            "Colaboradores da filial, com CPF, matrícula, cargo e e-mail",
            ("@filial",),
            _funcionarios,
            ("id", "rotulo", "cpf", "chapa", "cargo", "email"),
        ),
        ProcedureSimulada(
            "TI01_LIBERA_ACESSOS",
            "acao",
            "Libera ERP, PDV e Wi-Fi",
            (
                "@protocolo",
                "@chapa",
                "@erp",
                "@pdv",
                "@usuario_pdv",
                "@wifi",
                "@mac_address",
                "@chave_execucao",
            ),
            _libera_acessos,
        ),
        ProcedureSimulada(
            "TI01_VALIDA_CPF",
            "consulta",
            "Valida o CPF/CNPJ e devolve os dados do colaborador",
            ("@cpf",),
            _valida_funcionario,
            ("nome", "tipo", "cargo", "matricula", "email"),
        ),
        ProcedureSimulada(
            "FIN01_LISTA_FILIAIS", "lista", "Lojas", (), _lojas, ("id", "rotulo", "marca")
        ),
        ProcedureSimulada(
            "CAD_LISTA_LOJAS",
            "lista",
            "Lojas ativas com a marca (Alfa, Beta, Gama)",
            ("@marca",),
            _lojas_por_marca,
            ("id", "rotulo", "marca"),
        ),
        ProcedureSimulada(
            "FIN01_LISTA_CENTROS_CUSTO",
            "lista",
            "Centros de custo da filial, com o orçamento do mês",
            ("@filial",),
            _centros_custo,
            ("id", "rotulo", "centro", "orcamento", "responsavel"),
        ),
        ProcedureSimulada(
            "FIN01_LISTA_COLABORADORES",
            "lista",
            "Colaboradores da filial",
            ("@filial",),
            _colaboradores,
            ("id", "rotulo"),
        ),
        ProcedureSimulada(
            "FIN01_LISTA_COLABORADORES_REDE",
            "lista",
            "Colaboradores de todas as filiais",
            (),
            _colaboradores_rede,
            ("id", "rotulo"),
        ),
        ProcedureSimulada(
            "FIN01_GERENCIA_REGIONAL",
            "responsavel",
            "Login da Gerência Regional responsável pela filial",
            ("@filial",),
            _gerencia_regional,
        ),
        ProcedureSimulada(
            "FIN01_REGISTRA_REEMBOLSO",
            "acao",
            "Registra o reembolso no financeiro",
            (
                "@protocolo",
                "@tipo_reembolso",
                "@filial",
                "@centro_custo",
                "@colaborador",
                "@itens",
                "@viagens",
                "@chave_execucao",
            ),
            _registra_reembolso,
        ),
        ProcedureSimulada(
            "RH01_LISTA_FILIAIS_USUARIO",
            "lista",
            "Lojas que a pessoa atende (quem abre o desligamento)",
            ("@usuario",),
            _filiais_do_usuario,
            ("id", "rotulo", "marca"),
        ),
        ProcedureSimulada(
            "RH01_LISTA_FUNCIONARIOS_ATIVOS",
            "lista",
            "Colaboradores ativos da loja, com cargo e matrícula",
            ("@filial",),
            _ativos_rh,
            ("id", "rotulo", "chapa", "cargo"),
        ),
        ProcedureSimulada(
            "RH01_AVISA_SUPERVISAO",
            "acao",
            "Avisa por e-mail a supervisão da loja",
            _PARAMS_AVISO_RH,
            _aviso_por_email,
        ),
        ProcedureSimulada(
            "RH01_AVISA_DIRETORIA",
            "acao",
            "Avisa por e-mail a diretoria, a gerência regional e o RH",
            _PARAMS_AVISO_RH,
            _aviso_por_email,
        ),
        ProcedureSimulada(
            "RH01_AVISA_FINALIZACAO",
            "acao",
            "Avisa por e-mail que o desligamento foi finalizado",
            _PARAMS_AVISO_RH,
            _aviso_por_email,
        ),
        ProcedureSimulada(
            "VW_LOJAS_ATIVAS",
            "lista",
            "Lojas ativas, com o código e a marca",
            (),
            _lojas_ativas,
            ("codigo", "loja", "marca"),
            "view",
        ),
        ProcedureSimulada(
            "VW_FUNCIONARIOS",
            "lista",
            "Colaboradores de todas as filiais, com a filial e o cargo",
            (),
            _funcionarios_view,
            ("filial", "chapa", "nome", "cargo"),
            "view",
        ),
        ProcedureSimulada(
            "VW_CARGOS", "lista", "Cargos dos colaboradores", (), _cargos, ("cargo",), "view"
        ),
        ProcedureSimulada(
            "TB_TIPOS_DESPESA",
            "lista",
            "Tipos de despesa reembolsável",
            (),
            _tipos_despesa,
            ("codigo", "tipo"),
            "tabela",
        ),
        ProcedureSimulada(
            "TB_DEPARTAMENTOS",
            "lista",
            "Departamentos da matriz",
            (),
            _departamentos,
            ("codigo", "departamento"),
            "tabela",
        ),
        ProcedureSimulada(
            "FN_DADOS_CENTRO_CUSTO",
            "lista",
            "Descrição, orçamento e responsável de um centro de custo",
            ("@centro_custo",),
            _dados_centro_custo,
            ("centro", "orcamento", "responsavel"),
            "funcao",
        ),
        ProcedureSimulada(
            "FN_ORCAMENTO_RESPONSAVEL",
            "lista",
            "Orçamento total e quantidade de centros de custo de um responsável",
            ("@responsavel",),
            _orcamento_responsavel,
            ("total", "centros"),
            "funcao",
        ),
    ]
}


def _passa(valor: Any, op: str, esperado: Any) -> bool:
    a, b = str(valor if valor is not None else "").casefold(), str(esperado).casefold()
    if op == "contem":
        return b in a
    return (a == b) == (op == "=")


class CatalogoSimulado:
    def procedures(self) -> list[ProcedureSimulada]:
        return sorted(PROCEDURES.values(), key=lambda p: p.nome)

    def executar(self, nome: str, parametros: Mapping[str, Any]) -> list[Linha]:
        proc = PROCEDURES.get(nome)
        if proc is None:
            raise ProcedureNaoLiberada(nome)
        desconhecidos = set(parametros) - set(proc.parametros)
        if desconhecidos:
            raise ProcedureNaoLiberada(f"{nome}: parâmetros desconhecidos {sorted(desconhecidos)}")
        return proc.executar(parametros)

    def ler(
        self,
        nome: str,
        objeto: str,
        parametros: Mapping[str, Any],
        filtros: Sequence[tuple[str, str, Any]] = (),
    ) -> list[Linha]:
        """Leitura do formulário (objeto de banco de dados): procedure, view, tabela ou função.

        Só objetos de uso do formulário (lista ou consulta) e do tipo pedido; view e tabela
        não recebem parâmetros, mas podem ser filtradas: (coluna, "=" | "!=" | "contem", valor),
        todos juntos (E). No MVP: `SELECT ... WHERE coluna = ?` com a coluna conferida.
        """
        proc = PROCEDURES.get(nome)
        if proc is None or proc.tipo not in TIPOS_DO_FORMULARIO or proc.objeto != objeto:
            raise ProcedureNaoLiberada(nome)
        if objeto not in ("view", "tabela"):
            return self.executar(nome, parametros)
        for coluna, _op, _v in filtros:
            if coluna not in proc.colunas:
                raise ProcedureNaoLiberada(f"{nome}: coluna desconhecida {coluna}")
        return [
            linha
            for linha in self.executar(nome, {})
            if all(_passa(linha.get(c), op, v) for c, op, v in filtros)
        ]

    def listar(self, nome: str, parametros: Mapping[str, Any]) -> list[Linha]:
        proc = PROCEDURES.get(nome)
        if proc is None or proc.tipo != "lista":
            raise ProcedureNaoLiberada(nome)
        return self.executar(nome, parametros)

    def consultar(self, nome: str, parametros: Mapping[str, Any]) -> Linha | None:
        """Consulta (botão do formulário): a primeira linha devolvida, ou nada."""
        proc = PROCEDURES.get(nome)
        if proc is None or proc.tipo != "consulta":
            raise ProcedureNaoLiberada(nome)
        linhas = self.executar(nome, parametros)
        return linhas[0] if linhas else None
