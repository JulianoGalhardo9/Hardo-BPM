"""Comandos de manutenção, rodados no servidor (com o sistema parado):

    python -m app.cli senha <e-mail ou login>   define uma senha provisória e a mostra na tela
    python -m app.cli admin <e-mail ou login>   torna a pessoa admin (ex.: perdeu o único admin)

Com Docker: docker compose run --rm hardo-bpm python -m app.cli senha maria@empresa.com
"""

import secrets
import sys

from app.config import get_settings
from app.infra.senhas import gerar_resumo
from app.infra.usuarios import Perfil


def main(argumentos: list[str]) -> int:
    if len(argumentos) != 2 or argumentos[0] not in ("senha", "admin"):
        print(__doc__)
        return 2
    acao, quem = argumentos
    settings = get_settings()
    url = settings.url_banco
    if not url:
        print("BPM_DATABASE_URL está vazio: não há banco para alterar.")
        return 1

    from app.api import deps
    from app.main import armazem_da_api, preparar_repositorios

    preparar_repositorios(False)
    armazem = armazem_da_api(url)
    armazem.carregar()
    repo = deps._repo_memoria
    registro = repo.por_credencial(quem)
    if registro is None or not registro.ativo:
        print(f"Não achei uma pessoa ativa com o e-mail ou login {quem}.")
        return 1
    if acao == "senha":
        provisoria = secrets.token_urlsafe(9)
        repo.definir_senha(registro.id, gerar_resumo(provisoria), True, por="linha de comando")
        armazem.salvar()
        print(f"Senha provisória de {registro.nome}: {provisoria}")
        print("A pessoa entra com ela e escolhe uma senha sua no primeiro acesso.")
    else:
        registro.perfil = Perfil.ADMIN
        armazem.salvar()
        print(f"{registro.nome} agora é admin.")
    print("Ligue o sistema de novo para valer.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
