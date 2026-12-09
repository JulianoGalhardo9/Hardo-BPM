from pathlib import Path

from app.infra.avisos import AvisosMemoria
from app.infra.exemplos import funcoes_exemplo, processos_exemplo
from app.infra.funcoes import RepositorioFuncoesMemoria
from app.infra.persistencia import ArquivoDados
from app.infra.processos_memoria import RepositorioProcessosMemoria


def test_guarda_e_le_os_dados_do_prototipo(tmp_path: Path) -> None:
    funcoes = RepositorioFuncoesMemoria(funcoes_exemplo())
    avisos = AvisosMemoria()
    processos = RepositorioProcessosMemoria(processos_exemplo())
    caminho = tmp_path / "dados" / "prototipo.pkl"
    arquivo = ArquivoDados(
        caminho, {"funcoes": lambda: funcoes, "avisos": lambda: avisos, "p": lambda: processos}
    )

    funcoes.criar("Financeiro", ("ana",), por="admin", tem_subfuncao=True)
    avisos.registrar("ana", "tarefa", "Nova tarefa", "texto", "510001")
    arquivo.salvar()
    assert caminho.exists()

    # "reinicia a API": repositórios novos, só com os exemplos
    funcoes2 = RepositorioFuncoesMemoria(funcoes_exemplo())
    avisos2 = AvisosMemoria()
    processos2 = RepositorioProcessosMemoria([])
    lido = ArquivoDados(
        caminho, {"funcoes": lambda: funcoes2, "avisos": lambda: avisos2, "p": lambda: processos2}
    ).carregar()

    assert lido
    financeiro = next(f for f in funcoes2.listar() if f.nome == "Financeiro")
    assert financeiro.tem_subfuncao and financeiro.membros == ("ana",)
    assert avisos2.nao_lidos("ana") == 1
    avisos2.registrar("ana", "tarefa", "Outra", "texto", "510002")
    assert [a.id for a in avisos2.de("ana")] == [2, 1]  # os ids continuam depois do arquivo
    assert {p.codigo for p in processos2.listar()} == {p.codigo for p in processos.listar()}


def test_sem_arquivo_ou_arquivo_estragado_seguem_os_exemplos(tmp_path: Path) -> None:
    funcoes = RepositorioFuncoesMemoria(funcoes_exemplo())
    arquivo = ArquivoDados(tmp_path / "nao_existe.pkl", {"f": lambda: funcoes})
    assert not arquivo.carregar()

    estragado = tmp_path / "estragado.pkl"
    estragado.write_bytes(b"nada disso")
    assert not ArquivoDados(estragado, {"f": lambda: funcoes}).carregar()
    assert len(funcoes.listar()) == len(funcoes_exemplo())


def test_dados_antigos_ganham_campo_novo_com_padrao() -> None:
    """Um campo criado depois de o arquivo ser gravado não quebra a leitura."""
    import pickle

    from app.formularios.esquema import Campo, TipoCampo

    c = Campo(id="cpf", tipo=TipoCampo.TEXTO, rotulo="CPF")
    estado = c.__getstate__()
    del estado["__dict__"]["mascara"]  # como se tivesse sido gravado antes do formato existir
    antigo = Campo.__new__(Campo)
    antigo.__setstate__(estado)
    assert antigo.mascara is None
    assert pickle.loads(pickle.dumps(antigo)).mascara is None


class _MudaDuranteACopia:
    """Simula outra requisição mexendo na memória enquanto o arquivo é gravado."""

    vezes = 0

    def __reduce__(self) -> tuple[type, tuple[()]]:
        _MudaDuranteACopia.vezes += 1
        if _MudaDuranteACopia.vezes == 1:
            raise RuntimeError("dictionary changed size during iteration")
        return (dict, ())


class _RepoInstavel:
    _PERSISTIR = ("dados",)

    def __init__(self) -> None:
        self.dados = _MudaDuranteACopia()


def test_salvar_tenta_de_novo_se_a_memoria_mudar_durante_a_copia(tmp_path: Path) -> None:
    repo = _RepoInstavel()
    arquivo = ArquivoDados(tmp_path / "p.pkl", {"r": lambda: repo})
    arquivo.salvar()
    assert (tmp_path / "p.pkl").exists() and _MudaDuranteACopia.vezes == 2
