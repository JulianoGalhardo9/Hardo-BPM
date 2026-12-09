"""Dados de exemplo do protótipo (pessoas fictícias e os processos TI.01, FIN.01 e RH.01)."""

from typing import Any

from app.construtor.definicao import Processo
from app.infra.funcoes import Funcao
from app.infra.usuarios import RegistroUsuario


def usuarios_exemplo() -> list[RegistroUsuario]:
    dominio = "exemplo.com.br"
    pessoas = [
        ("ana.ribeiro", "Ana Ribeiro"),  # gerente de loja
        ("bruno.costa", "Bruno Costa"),  # Gerência Regional
        ("carla.souza", "Carla Souza"),  # RH
        ("diego.lima", "Diego Lima"),  # compras
        ("eva.martins", "Eva Martins"),  # Supervisão Comercial
        ("gabriela.rocha", "Gabriela Rocha"),  # RH Rescisão
    ]
    return [
        RegistroUsuario(id=i, login=login, nome=nome, email=f"{login}@{dominio}")
        for i, (login, nome) in enumerate(pessoas, start=1)
    ]


def funcoes_exemplo() -> list[Funcao]:
    return [
        Funcao(
            id="gerencia_regional",
            nome="Gerência Regional",
            membros=("bruno.costa",),
            tem_subfuncao=True,
        ),
        Funcao(id="rh", nome="RH", membros=("carla.souza",)),
        Funcao(id="compras", nome="Compras", membros=("diego.lima",)),
        # RH.01 (desligamento)
        Funcao(
            id="gerencia_loja",
            nome="Gerência de Loja",
            membros=("ana.ribeiro",),
            tem_subfuncao=True,
        ),
        Funcao(
            id="supervisao_comercial",
            nome="Supervisão Comercial",
            membros=("eva.martins",),
            tem_subfuncao=True,
        ),
        Funcao(id="rh_rescisao", nome="RH Rescisão", membros=("gabriela.rocha",)),
    ]


def _sim_nao(id_: str, rotulo: str, rotulo_sim: str, **extra: Any) -> dict[str, Any]:
    return {
        "id": id_,
        "tipo": "escolha_unica",
        "rotulo": rotulo,
        "obrigatorio": True,
        "padrao": "sim",
        "opcoes": [{"valor": "sim", "rotulo": rotulo_sim}, {"valor": "nao", "rotulo": "Não"}],
        **extra,
    }


# TI.01 — Solicitação de acesso a sistemas para um colaborador.
# O formulário não coleta senhas de propósito: elas ficariam gravadas nos dados e no histórico.
TI01: dict[str, Any] = {
    "codigo": "TI.01",
    "nome": "Solicitação de acesso a sistemas",
    "area": "TI",
    "descricao": "Libera ERP, sistema de caixa (PDV) e Wi-Fi para um colaborador.",
    "palavrasBusca": [
        "acesso", "acessos", "liberar", "funcionario", "funcionaria", "colaborador", "nova",
        "novo", "admissao", "contratacao", "erp", "pdv", "caixa", "wifi", "wi-fi",
    ],
    "versao": 1,
    "formulario": {
        "passos": [
            {
                "titulo": "Colaborador",
                "secoes": [
                    {
                        "campos": [
                            {
                                "id": "requisicao_nome", "tipo": "texto",
                                "rotulo": "Requisição - Nome", "somenteLeitura": True,
                                "padrao": "$solicitante.login",
                                "ajuda": "Preenchido pelo sistema com quem está pedindo.",
                            },
                            {
                                "id": "tipo_funcionario", "tipo": "escolha_unica",
                                "rotulo": "Tipo de colaborador", "obrigatorio": True,
                                "padrao": "loja",
                                "opcoes": [
                                    {"valor": "loja", "rotulo": "Colaborador de loja"},
                                    {"valor": "matriz", "rotulo": "Colaborador da matriz"},
                                ],
                            },
                            {
                                "id": "filial", "tipo": "lista", "rotulo": "Filial",
                                "obrigatorio": True,
                                "lista": {
                                    "procedure": "TI01_LISTA_FILIAIS",
                                    "parametros": {"@tipo_funcionario": "tipo_funcionario"},
                                },
                            },
                            {
                                "id": "funcionario", "tipo": "lista",
                                "rotulo": "Nome do colaborador", "obrigatorio": True,
                                "largura": 2,
                                "lista": {
                                    "procedure": "TI01_LISTA_FUNCIONARIOS",
                                    "parametros": {"@filial": "filial"},
                                    "preenche": {
                                        "chapa": "funcionario_chapa",
                                        "cargo": "funcionario_cargo",
                                    },
                                },
                            },
                            {
                                "id": "funcionario_chapa", "tipo": "texto",
                                "rotulo": "Matrícula", "somenteLeitura": True,
                            },
                            {
                                "id": "funcionario_cargo", "tipo": "texto",
                                "rotulo": "Cargo", "somenteLeitura": True,
                            },
                        ]
                    }
                ],
            },
            {
                "titulo": "Acessos",
                "secoes": [
                    {
                        "campos": [
                            _sim_nao("erp", "Liberar acesso ao ERP", "Liberar acesso ao ERP"),
                            _sim_nao(
                                "pdv",
                                "Liberar acesso ao sistema de caixa (PDV)",
                                "Liberar acesso ao PDV",
                            ),
                            {
                                "id": "usuario_pdv", "tipo": "texto",
                                "rotulo": "Usuário no PDV", "obrigatorio": True,
                                "mostrarQuando": {"campo": "pdv", "op": "=", "valor": "sim"},
                            },
                            _sim_nao("wifi", "Acesso Wi-Fi", "Solicitar acesso"),
                            {
                                "id": "mac_address", "tipo": "texto",
                                "rotulo": "MAC Address do celular", "obrigatorio": True,
                                "ajuda": "Formato: AA:BB:CC:DD:EE:FF",
                                "mostrarQuando": {"campo": "wifi", "op": "=", "valor": "sim"},
                            },
                        ],
                    },
                ],
            },
        ]
    },
    # TI.01 não tem aprovação: enviou, a automação libera os acessos
    "etapas": [
        {"id": "inicio", "tipo": "inicio", "titulo": "Início"},
        {
            "id": "liberar_acessos",
            "tipo": "automacao",
            "titulo": "Liberação dos acessos",
            "procedure": "TI01_LIBERA_ACESSOS",
            "parametros": {
                "@protocolo": "$protocolo",
                "@chapa": "funcionario_chapa",
                "@erp": "erp",
                "@pdv": "pdv",
                "@usuario_pdv": "usuario_pdv",
                "@wifi": "wifi",
                "@mac_address": "mac_address",
            },
        },
        {"id": "fim", "tipo": "fim", "titulo": "Fim"},
    ],
}  # fmt: skip


_SO_AVULSA = {"campo": "tipo_reembolso", "op": "=", "valor": "avulsa"}
_SO_VIAGEM = {"campo": "tipo_reembolso", "op": "=", "valor": "viagem"}

_COLUNA_COLABORADOR = {
    "id": "colaborador",
    "tipo": "lista",
    "rotulo": "Colaborador",
    "obrigatorio": True,
    "lista": {"procedure": "FIN01_LISTA_COLABORADORES_REDE"},
}

# FIN.01 — Reembolso de despesas: tabelas de itens, comprovantes, aprovação com prazo pela
# Gerência Regional da filial, automação e exportação dos dados.
FIN01: dict[str, Any] = {
    "codigo": "FIN.01",
    "nome": "Reembolso de despesas",
    "area": "Financeiro",
    "descricao": "Pede o reembolso de despesas avulsas ou de viagem de um colaborador.",
    "palavrasBusca": [
        "reembolso", "reembolsar", "despesa", "despesas", "gasto", "viagem", "nota",
        "comprovante", "recibo", "centro de custo",
    ],
    "versao": 1,
    "formulario": {
        "passos": [
            {
                "titulo": "Despesas",
                "secoes": [
                    {
                        "campos": [
                            {
                                "id": "requisicao_nome", "tipo": "texto",
                                "rotulo": "Requisição - Nome", "somenteLeitura": True,
                                "padrao": "$solicitante.login",
                            },
                            {
                                "id": "filial", "tipo": "lista", "rotulo": "Filial",
                                "obrigatorio": True,
                                "lista": {"procedure": "FIN01_LISTA_FILIAIS"},
                            },
                            {
                                "id": "tipo_reembolso", "tipo": "escolha_unica",
                                "rotulo": "Tipo de reembolso", "obrigatorio": True,
                                "padrao": "avulsa",
                                "opcoes": [
                                    {"valor": "avulsa", "rotulo": "Despesa avulsa"},
                                    {"valor": "viagem", "rotulo": "Viagem"},
                                ],
                            },
                        ]
                    },
                    {
                        "titulo": "Despesa avulsa",
                        "campos": [
                            {
                                "id": "centro_custo", "tipo": "lista",
                                "rotulo": "Centro de custo", "obrigatorio": True, "largura": 2,
                                "mostrarQuando": _SO_AVULSA,
                                "lista": {
                                    "procedure": "FIN01_LISTA_CENTROS_CUSTO",
                                    "parametros": {"@filial": "filial"},
                                    "preenche": {"responsavel": "responsavel_centro"},
                                },
                            },
                            {
                                "id": "responsavel_centro", "tipo": "texto",
                                "rotulo": "Responsável pelo centro", "somenteLeitura": True,
                                "mostrarQuando": _SO_AVULSA,
                            },
                            {
                                "id": "quantidade", "tipo": "escolha_unica",
                                "rotulo": "Quantidade de despesas", "obrigatorio": True,
                                "padrao": "uma", "mostrarQuando": _SO_AVULSA,
                                "opcoes": [
                                    {"valor": "uma", "rotulo": "Uma despesa"},
                                    {"valor": "varias", "rotulo": "Várias despesas"},
                                ],
                            },
                            {
                                "id": "colaborador", "tipo": "lista", "rotulo": "Colaborador",
                                "obrigatorio": True,
                                "mostrarQuando": {"e": [
                                    _SO_AVULSA,
                                    {"campo": "quantidade", "op": "=", "valor": "uma"},
                                ]},
                                "lista": {
                                    "procedure": "FIN01_LISTA_COLABORADORES",
                                    "parametros": {"@filial": "filial"},
                                },
                            },
                            {
                                "id": "itens", "tipo": "tabela", "rotulo": "Despesas",
                                "obrigatorio": True, "largura": 3,
                                "mostrarQuando": {"e": [
                                    _SO_AVULSA,
                                    {"campo": "quantidade", "op": "=", "valor": "varias"},
                                ]},
                                "colunas": [
                                    {"id": "documento", "tipo": "texto",
                                     "rotulo": "Nº do comprovante", "obrigatorio": True},
                                    _COLUNA_COLABORADOR,
                                ],
                            },
                        ],
                    },
                    {
                        "titulo": "Viagem",
                        "campos": [
                            {
                                "id": "viagens", "tipo": "tabela",
                                "rotulo": "Trecho x Colaborador", "obrigatorio": True,
                                "largura": 3, "mostrarQuando": _SO_VIAGEM,
                                "colunas": [
                                    {"id": "trecho", "tipo": "texto",
                                     "rotulo": "Trecho", "obrigatorio": True},
                                    _COLUNA_COLABORADOR,
                                ],
                            },
                        ],
                    },
                ],
            },
            {
                "titulo": "Comprovantes",
                "secoes": [
                    {
                        "campos": [
                            {
                                "id": "comprovantes", "tipo": "anexo",
                                "rotulo": "Comprovantes", "largura": 3,
                                "ajuda": "Fotos ou PDF das notas fiscais e recibos.",
                            },
                            {
                                "id": "motivo", "tipo": "texto_longo",
                                "rotulo": "Motivo das despesas", "obrigatorio": True,
                                "largura": 3,
                            },
                        ],
                    }
                ],
            },
        ]
    },
    "etapas": [
        {"id": "inicio", "tipo": "inicio", "titulo": "Início"},
        {
            "id": "aprovacao_gerencia",
            "tipo": "aprovacao",
            "titulo": "Aprovação Gerência Regional",
            # Gerência Regional tem subfunção: vai só para quem tem a filial do pedido
            "responsavel": {
                "descricao": "Gerência Regional",
                "funcao": "gerencia_regional",
                "campoLoja": "filial",
            },
            "prazoDiasUteis": 2,
        },
        {
            "id": "registrar_reembolso",
            "tipo": "automacao",
            "titulo": "Registro do reembolso",
            "procedure": "FIN01_REGISTRA_REEMBOLSO",
            "parametros": {
                "@protocolo": "$protocolo",
                "@tipo_reembolso": "tipo_reembolso",
                "@filial": "filial",
                "@centro_custo": "centro_custo",
                "@colaborador": "colaborador",
                "@itens": "itens",
                "@viagens": "viagens",
            },
        },
        {"id": "fim", "tipo": "fim", "titulo": "Fim"},
    ],
    # tabelas e colunas fictícias, só para mostrar a aba "Exportar dados"
    "exportacao": {
        "habilitada": True,
        "estrategia": "insert_update",
        "transacao": {
            "tabela": "dbo.EXP_FIN01_PEDIDO",
            "colunas": {
                "$protocolo": "Protocolo", "$processo": "Processo",
                "$criado_em": "CriadoEm", "$status": "Situacao",
            },
        },
        "formulario": {
            "tabela": "dbo.EXP_FIN01_FORMULARIO",
            "colunas": {
                "$protocolo": "Protocolo", "requisicao_nome": "Solicitante",
                "filial": "Filial", "tipo_reembolso": "TipoReembolso",
                "centro_custo": "CentroCusto", "colaborador": "Colaborador",
            },
        },
        "itens": {
            "itens": {
                "tabela": "dbo.EXP_FIN01_ITENS",
                "colunas": {
                    "$protocolo": "Protocolo", "$linha": "Linha",
                    "documento": "Comprovante", "colaborador": "Colaborador",
                },
            },
            "viagens": {
                "tabela": "dbo.EXP_FIN01_VIAGENS",
                "colunas": {
                    "$protocolo": "Protocolo", "$linha": "Linha",
                    "trecho": "Trecho", "colaborador": "Colaborador",
                },
            },
        },
    },
}  # fmt: skip


def processos_exemplo() -> list[Processo]:
    return [
        Processo.model_validate(TI01),
        Processo.model_validate(FIN01),
        Processo.model_validate(RH01),
    ]


# RH.01 — Desligamento de colaborador (pessoas, lojas e procedures fictícias). Dois inícios
# (a loja, ou a supervisão quando quem sai é gerente), campos por etapa, escalonamento por
# prazo vencido, laço de correção e a etapa que abre o RH.03 (fica só no histórico enquanto
# o RH.03 não existir).
_S_N = [{"valor": "S", "rotulo": "Sim"}, {"valor": "N", "rotulo": "Não"}]
_PD = {"campo": "forma_desligamento", "op": "=", "valor": "PD"}
_FD = {"campo": "forma_desligamento", "op": "=", "valor": "FD"}
_GERENCIAL = {"campo": "cargo_gerencial", "op": "=", "valor": "Sim"}
# uma lista só dos cargos de gerência
CARGOS_GERENCIAIS = ("GERENTE", "GERENTE LOJA", "GERENTE DE LOJA", "GERENTE ASSISTENTE")
_AVISO_EMAIL = {"@protocolo": "$protocolo", "@filial": "filial", "@colaborador": "funcionario"}
_RESCISAO = ("extrato_fgts", "trct", "comprovante_trct", "documentos_rescisao")
_LOJA = {"descricao": "Gerência de Loja", "funcao": "gerencia_loja", "campoLoja": "filial"}
_SUPERVISAO = {
    "descricao": "Supervisão Comercial",
    "funcao": "supervisao_comercial",
    "campoLoja": "filial",
}
_REGIONAL = {
    "descricao": "Gerência Regional",
    "funcao": "gerencia_regional",
    "campoLoja": "filial",
}
_RH = {"descricao": "RH", "funcao": "rh"}
_RESC = {"descricao": "RH Rescisão", "funcao": "rh_rescisao"}


def _anexo(id_: str, rotulo: str, **extra: Any) -> dict[str, Any]:
    return {"id": id_, "tipo": "anexo", "rotulo": rotulo, **extra}


def _pos(coluna: float) -> dict[str, float]:
    return {"x": coluna, "y": 0}


RH01: dict[str, Any] = {
    "codigo": "RH.01",
    "nome": "Desligamento de colaborador",
    "area": "RH",
    "descricao": "Informar o desligamento de um funcionário (pediu demissão ou foi demitido).",
    "palavrasBusca": [
        "desligamento", "demissao", "demitir", "demitido", "pediu demissao", "rescisao",
        "aviso previo", "saida", "funcionario", "colaborador",
    ],
    "versao": 1,
    "funcaoCancelar": "rh_rescisao",
    "formulario": {"passos": [
        {"titulo": "Solicitação", "secoes": [
            {"titulo": "Quem sai", "campos": [
                {"id": "requisicao_nome", "tipo": "texto", "rotulo": "Requisição - Nome",
                 "somenteLeitura": True, "padrao": "$solicitante.nome"},
                {"id": "filial", "tipo": "lista", "rotulo": "Filial Origem", "obrigatorio": True,
                 "ajuda": "Só as lojas que você atende.",
                 "lista": {"procedure": "RH01_LISTA_FILIAIS_USUARIO",
                           "parametros": {"@usuario": "$solicitante.login"}}},
                {"id": "funcionario", "tipo": "lista", "rotulo": "Funcionário - Nome",
                 "obrigatorio": True, "largura": 2,
                 "lista": {"procedure": "RH01_LISTA_FUNCIONARIOS_ATIVOS",
                           "parametros": {"@filial": "filial"},
                           "preenche": {"cargo": "funcionario_cargo",
                                        "chapa": "funcionario_registro"}}},
                {"id": "funcionario_cargo", "tipo": "texto", "rotulo": "Funcionário - Cargo",
                 "somenteLeitura": True},
                {"id": "funcionario_registro", "tipo": "texto",
                 "rotulo": "Funcionário - Registro", "somenteLeitura": True},
                {"id": "cargo_gerencial", "tipo": "texto", "rotulo": "Cargo de gerência?",
                 "somenteLeitura": True,
                 "ajuda": "Decide quem acompanha o pedido (loja ou supervisão).",
                 "valoresPorCondicao": [
                     {"se": {"ou": [
                         {"campo": "funcionario_cargo", "op": "=", "valor": c}
                         for c in CARGOS_GERENCIAIS
                     ]}, "valor": "Sim"},
                     {"se": {"campo": "funcionario_cargo", "op": "preenchido"}, "valor": "Não"},
                 ]},
            ]},
            {"titulo": "Desligamento", "campos": [
                {"id": "forma_desligamento", "tipo": "escolha_unica",
                 "rotulo": "Forma de desligamento", "obrigatorio": True,
                 "opcoes": [{"valor": "PD", "rotulo": "Pediu demissão"},
                            {"valor": "FD", "rotulo": "Foi demitido"}]},
                {"id": "data_desligamento", "tipo": "data",
                 "rotulo": "Data do desligamento", "obrigatorio": True,
                 "dataMin": 0, "dataMax": 30, "ajuda": "De hoje até 30 dias para a frente."},
                {"id": "motivo", "tipo": "escolha_unica", "rotulo": "Motivo do desligamento",
                 "obrigatorio": True,
                 "opcoes": [{"valor": m, "rotulo": m} for m in (
                     "Comportamento", "Baixa Performance", "Redução do Quadro", "Outros",
                 )]},
                {"id": "solicita_substituicao", "tipo": "escolha_unica",
                 "rotulo": "Vai precisar de alguém no lugar?", "obrigatorio": True,
                 "opcoes": _S_N},
                {"id": "tipo_vaga", "tipo": "escolha_unica", "rotulo": "A vaga será",
                 "obrigatorio": True,
                 "mostrarQuando": {"campo": "solicita_substituicao", "op": "=", "valor": "S"},
                 "ajuda": "Externa: abre uma requisição de pessoal (RH.03).",
                 "opcoes": [{"valor": "Interna", "rotulo": "Interna"},
                            {"valor": "Externa", "rotulo": "Externa"}]},
            ]},
            {"titulo": "Documentos", "campos": [
                _anexo("carta_demissao_assinada", "Carta de demissão assinada",
                       mostrarQuando=_PD),
                _anexo("espelho_ponto", "Espelho de ponto"),
            ]},
        ]},
        {"titulo": "Aprovações", "secoes": [
            {"titulo": "Gerência", "campos": [
                {"id": "autoriza_substituicao", "tipo": "escolha_unica",
                 "rotulo": "Autoriza a substituição do colaborador?", "opcoes": _S_N},
            ]},
        ]},
        {"titulo": "Departamento Pessoal", "secoes": [
            {"titulo": "Aviso de desligamento", "campos": [
                _anexo("aviso_desligamento", "Aviso de desligamento"),
                {"id": "checklist_aviso", "tipo": "escolha_multipla", "rotulo": "Conferência",
                 "largura": 3,
                 "opcoes": [{"valor": v, "rotulo": v} for v in (
                     "Dados do colaborador conferidos", "Datas conferidas",
                 )]},
                _anexo("aviso_assinado", "Aviso de desligamento assinado"),
            ]},
            {"titulo": "Rescisão", "campos": [
                _anexo("trct", "TRCT"),
                _anexo("extrato_fgts", "Extrato do FGTS"),
                _anexo("comprovante_trct", "Comprovante do TRCT"),
                _anexo("documentos_rescisao", "Outros documentos"),
            ]},
        ]},
    ]},
    "etapas": [
        {"id": "inicio_loja", "tipo": "inicio", "titulo": "Informar desligamento",
         "responsavel": _LOJA, "posicao": _pos(0),
         "campos": {"carta_demissao_assinada": "obrigatorio"}},
        {"id": "inicio_supervisao", "tipo": "inicio",
         "titulo": "Informar desligamento de gerente", "responsavel": _SUPERVISAO,
         "posicao": _pos(0), "campos": {"carta_demissao_assinada": "oculto"}},
        {"id": "pediu_demissao", "tipo": "regra", "titulo": "Foi demitido?", "se": _FD,
         "entao": "ger_aprovar", "senao": "programar_rescisao", "posicao": _pos(1)},
        {"id": "ger_aprovar", "tipo": "aprovacao", "titulo": "Aprovar desligamento",
         "responsavel": _REGIONAL, "prazoDiasUteis": 2, "aoVencer": "rh_aprovar",
         "campos": {"autoriza_substituicao": "obrigatorio"}, "posicao": _pos(2)},
        {"id": "rh_aprovar", "tipo": "aprovacao", "titulo": "Aprovar desligamento (RH)",
         "responsavel": _RH, "prazoDiasUteis": 2, "aoVencer": "cargo_supervisora",
         "campos": {"autoriza_substituicao": "obrigatorio"}, "posicao": _pos(3)},
        {"id": "cargo_supervisora", "tipo": "regra", "titulo": "Quem sai é gerente?",
         "se": _GERENCIAL, "entao": "informar_diretoria", "senao": "informar_supervisao",
         "posicao": _pos(4)},
        {"id": "informar_supervisao", "tipo": "automacao", "titulo": "Avisar a supervisão",
         "procedure": "RH01_AVISA_SUPERVISAO", "parametros": _AVISO_EMAIL, "posicao": _pos(5)},
        {"id": "supervisao_autorizar", "tipo": "aprovacao", "titulo": "Autorizar desligamento",
         "responsavel": _SUPERVISAO, "prazoDiasUteis": 2, "aoVencer": "informar_diretoria",
         "posicao": _pos(6)},
        {"id": "informar_diretoria", "tipo": "automacao",
         "titulo": "Avisar diretoria, gerência regional e RH", "procedure": "RH01_AVISA_DIRETORIA",
         "parametros": _AVISO_EMAIL, "posicao": _pos(7)},
        {"id": "anexar_aviso", "tipo": "aprovacao", "titulo": "Anexar aviso de desligamento",
         "responsavel": _RESC, "prazoDiasUteis": 1, "posicao": _pos(8),
         "campos": {"aviso_desligamento": "obrigatorio", "checklist_aviso": "obrigatorio"}},
        {"id": "cargo_aviso", "tipo": "regra", "titulo": "Quem sai é gerente?",
         "se": _GERENCIAL, "entao": "sup_preencher_aviso", "senao": "loja_preencher_aviso",
         "posicao": _pos(9)},
        {"id": "loja_preencher_aviso", "tipo": "tarefa", "titulo": "Devolver aviso assinado",
         "responsavel": _LOJA, "prazoDiasUteis": 1, "posicao": _pos(10),
         "campos": {"aviso_assinado": "obrigatorio", "espelho_ponto": "obrigatorio"}},
        {"id": "sup_preencher_aviso", "tipo": "tarefa", "titulo": "Devolver aviso assinado",
         "responsavel": _SUPERVISAO, "prazoDiasUteis": 1, "posicao": _pos(10),
         "campos": {"aviso_assinado": "obrigatorio", "espelho_ponto": "obrigatorio"}},
        {"id": "programar_rescisao", "tipo": "aprovacao", "titulo": "Programar rescisão",
         "responsavel": _RESC, "prazoDiasUteis": 2, "posicao": _pos(11),
         "campos": {**{c: "editavel" for c in _RESCISAO}, "trct": "obrigatorio",
                    "extrato_fgts": "obrigatorio"}},
        {"id": "abrir_vaga", "tipo": "regra", "titulo": "Abrir vaga externa?",
         "se": {"e": [
             {"campo": "solicita_substituicao", "op": "=", "valor": "S"},
             {"campo": "tipo_vaga", "op": "=", "valor": "Externa"},
             {"campo": "autoriza_substituicao", "op": "!=", "valor": "N"},
         ]},
         "entao": "abrir_rh03", "senao": "cargo_homolog", "posicao": _pos(12)},
        {"id": "abrir_rh03", "tipo": "subprocesso", "titulo": "Abrir requisição de pessoal",
         "processoDestino": "RH.03", "posicao": _pos(13),
         "parametros": {"filial": "filial", "cargo": "funcionario_cargo",
                        "chapa_substituido": "funcionario_registro",
                        "nome_substituido": "funcionario", "data_requisicao": "$hoje"}},
        {"id": "cargo_homolog", "tipo": "regra", "titulo": "Quem sai é gerente?",
         "se": _GERENCIAL, "entao": "sup_homolog", "senao": "loja_homolog",
         "posicao": _pos(14)},
        {"id": "loja_homolog", "tipo": "aprovacao", "titulo": "Conferir homologação",
         "responsavel": _LOJA, "prazoDiasUteis": 2, "aoReprovar": "corrigir_pendencias",
         "posicao": _pos(15)},
        {"id": "sup_homolog", "tipo": "aprovacao", "titulo": "Conferir homologação",
         "responsavel": _SUPERVISAO, "prazoDiasUteis": 2, "aoReprovar": "corrigir_pendencias",
         "posicao": _pos(15)},
        {"id": "corrigir_pendencias", "tipo": "tarefa", "titulo": "Corrigir pendências",
         "responsavel": _RESC, "prazoDiasUteis": 2, "posicao": _pos(16),
         "campos": {c: "editavel" for c in _RESCISAO}},
        {"id": "informar_fim", "tipo": "automacao", "titulo": "Avisar o fim do desligamento",
         "procedure": "RH01_AVISA_FINALIZACAO", "parametros": _AVISO_EMAIL,
         "posicao": _pos(16)},
        {"id": "fim", "tipo": "fim", "titulo": "Desligamento concluído", "posicao": _pos(17)},
    ],
    "transicoes": [
        ["inicio_loja", "pediu_demissao"],
        ["inicio_supervisao", "pediu_demissao"],
        ["ger_aprovar", "cargo_supervisora"],
        ["rh_aprovar", "cargo_supervisora"],
        ["informar_supervisao", "supervisao_autorizar"],
        ["supervisao_autorizar", "informar_diretoria"],
        ["informar_diretoria", "anexar_aviso"],
        ["anexar_aviso", "cargo_aviso"],
        ["loja_preencher_aviso", "programar_rescisao"],
        ["sup_preencher_aviso", "programar_rescisao"],
        ["programar_rescisao", "abrir_vaga"],
        ["abrir_rh03", "cargo_homolog"],
        ["loja_homolog", "fim"],
        ["sup_homolog", "informar_fim"],
        ["informar_fim", "fim"],
        ["corrigir_pendencias", "programar_rescisao"],
    ],
}  # fmt: skip
