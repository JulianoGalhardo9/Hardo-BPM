"""Configuração lida de variáveis de ambiente (prefixo BPM_) ou do arquivo .env.

Senhas e segredos nunca ficam no código nem no repositório.
"""

import secrets
from enum import StrEnum
from functools import lru_cache

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SEGREDO_DEV = "segredo-apenas-para-desenvolvimento"


class Ambiente(StrEnum):
    DESENVOLVIMENTO = "dev"
    HOMOLOGACAO = "hml"
    PRODUCAO = "prod"


def _env(*nomes: str) -> AliasChoices:
    return AliasChoices(*nomes)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BPM_", env_file=".env", extra="ignore", populate_by_name=True
    )

    ambiente: Ambiente = Ambiente.DESENVOLVIMENTO

    # Banco onde o sistema guarda tudo (usuários, processos, pedidos, anexos). URL do SQLAlchemy:
    #   SQLite (padrão, um arquivo):  sqlite:///dados/hardo.db
    #   PostgreSQL:                   postgresql+psycopg://usuario:senha@servidor/banco
    #   SQL Server:                   mssql+pyodbc://usuario:senha@servidor/banco?driver=ODBC+Driver+18+for+SQL+Server
    # Vazio: nada é guardado (tudo some ao reiniciar; é o que os testes usam).
    database_url: SecretStr = SecretStr("sqlite:///dados/hardo.db")

    # Processos, pessoas e listas de exemplo (fictícios). Padrão: ligados só em dev.
    exemplos: bool | None = None

    # Sessão (cookie assinado)
    session_secret: SecretStr = SecretStr(_SEGREDO_DEV)
    session_max_age_horas: int = 10
    # Cookie só por HTTPS. Padrão: ligado fora de dev. Desligue só numa rede interna sem HTTPS.
    cookie_seguro: bool | None = None

    # Login com e-mail e senha do próprio sistema
    login_senha: bool = True
    # Login corporativo (OIDC): Google, Microsoft Entra, Okta, Keycloak... (BPM_OKTA_* ainda vale)
    oidc_issuer: str | None = Field(
        None, validation_alias=_env("BPM_OIDC_ISSUER", "BPM_OKTA_ISSUER")
    )
    oidc_client_id: str | None = Field(
        None, validation_alias=_env("BPM_OIDC_CLIENT_ID", "BPM_OKTA_CLIENT_ID")
    )
    oidc_client_secret: SecretStr | None = Field(
        None, validation_alias=_env("BPM_OIDC_CLIENT_SECRET", "BPM_OKTA_CLIENT_SECRET")
    )
    oidc_nome: str = "Entrar com a conta da empresa"  # texto do botão na tela de login
    oidc_escopos: str = "openid profile email"  # acrescente "groups" se o provedor enviar grupos

    # Grupo (vindo do login corporativo) cujos membros são admins do sistema
    grupo_dev: str = "BPM-DEV"

    # Integração com o SQL Server da empresa (procedures, views, tabelas e funções liberadas em
    # Administração › Fontes de dados). String de conexão ODBC, ex.:
    # DRIVER={ODBC Driver 18 for SQL Server};SERVER=srv;DATABASE=banco;UID=usuario;PWD=senha
    integracao_sql: SecretStr | None = None
    # Tempo limite de cada chamada de integração (procedure ou HTTP), em segundos
    integracao_tempo_limite: int = 60

    # Exportar dados da transação: só grava nas tabelas configuradas se for ligado de propósito
    # (e se houver a integração com o SQL Server).
    exportacao_gravar: bool = False

    # E-mail (SMTP). Sem servidor, o e-mail só fica registrado em Administração › E-mails.
    smtp_servidor: str | None = None
    smtp_porta: int = 587
    smtp_seguranca: str = "starttls"  # starttls, ssl ou nenhuma
    smtp_usuario: str | None = None
    smtp_senha: SecretStr | None = None
    smtp_remetente: str = "Hardo BPM <hardo-bpm@localhost>"
    # Desvio: se preenchido, TODO e-mail vai só para este endereço (use em dev e hml para não
    # mandar e-mail de teste para as pessoas). O assunto mostra para quem iria.
    email_desvio: str | None = None
    # Endereço do sistema, para o link "Abrir no Hardo BPM" dos e-mails
    url_sistema: str = "http://localhost:5173"

    # Pasta com as telas já compiladas (npm run build); se existir, a API também serve as telas
    pasta_telas: str = "../frontend/dist"

    # Login simulado: só existe em desenvolvimento, nunca em hml/prod
    dev_login_habilitado: bool = True
    # Logins que, no login simulado, entram como admin (ex.: BPM_DEV_LOGIN_ADMINS=["admin"])
    dev_login_admins: list[str] = ["admin"]

    @model_validator(mode="after")
    def _exigir_segredos_fora_de_dev(self) -> "Settings":
        if self.ambiente != Ambiente.DESENVOLVIMENTO:
            if self.session_secret.get_secret_value() == _SEGREDO_DEV:
                raise ValueError("Defina BPM_SESSION_SECRET fora do ambiente de desenvolvimento")
            if not (self.login_senha or self.oidc_configurado):
                raise ValueError("Ligue o login com senha ou configure o login corporativo (OIDC)")
        return self

    @property
    def oidc_configurado(self) -> bool:
        return bool(self.oidc_issuer and self.oidc_client_id and self.oidc_client_secret)

    @property
    def url_banco(self) -> str | None:
        return self.database_url.get_secret_value().strip() or None

    @property
    def carregar_exemplos(self) -> bool:
        if self.exemplos is not None:
            return self.exemplos
        return self.ambiente == Ambiente.DESENVOLVIMENTO

    @property
    def segredo_sessao(self) -> str:
        """O segredo do cookie. Em dev, sem BPM_SESSION_SECRET, um aleatório a cada vez que a API
        sobe (o texto padrão é público: com ele, qualquer um forjaria uma sessão de admin)."""
        segredo = self.session_secret.get_secret_value()
        return secrets.token_urlsafe(48) if segredo == _SEGREDO_DEV else segredo

    @property
    def cookie_so_https(self) -> bool:
        if self.cookie_seguro is not None:
            return self.cookie_seguro
        return self.ambiente != Ambiente.DESENVOLVIMENTO

    @property
    def dev_login_ativo(self) -> bool:
        return self.ambiente == Ambiente.DESENVOLVIMENTO and self.dev_login_habilitado


@lru_cache
def get_settings() -> Settings:
    return Settings()
