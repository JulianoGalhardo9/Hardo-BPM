<div align="center">

<img src="../hardo-logo/hardo-lockup-light-bg.png" alt="Hardo" width="360" />

# Guia completo do Hardo BPM

**Instalar, configurar e usar, do primeiro acesso ao dia a dia.**

</div>

---

## Sumário

1. [Visão geral](#1-visão-geral)
2. [Antes de instalar](#2-antes-de-instalar)
3. [Instalar com Docker](#3-instalar-com-docker-recomendado)
4. [Instalar sem Docker](#4-instalar-sem-docker)
5. [HTTPS e endereço do sistema](#5-https-e-endereço-do-sistema)
6. [Primeiro acesso](#6-primeiro-acesso)
7. [Todas as configurações](#7-todas-as-configurações)
8. [Pessoas, funções e lojas](#8-pessoas-funções-e-lojas)
9. [Login com a conta da empresa](#9-login-com-a-conta-da-empresa-oidc)
10. [Fontes de dados](#10-fontes-de-dados-bancos-e-apis)
11. [Criar um processo](#11-criar-um-processo)
12. [Publicar um processo](#12-publicar-um-processo)
13. [O dia a dia de quem usa](#13-o-dia-a-dia-de-quem-usa)
14. [Suporte e acompanhamento](#14-suporte-e-acompanhamento)
15. [E-mails](#15-e-mails)
16. [Backup e restauração](#16-backup-e-restauração)
17. [Atualizar para uma versão nova](#17-atualizar-para-uma-versão-nova)
18. [Segurança](#18-segurança)
19. [Solução de problemas](#19-solução-de-problemas)
20. [Limites conhecidos](#20-limites-conhecidos)

---

## 1. Visão geral

O Hardo BPM organiza os pedidos internos de uma empresa (acessos, reembolsos, desligamentos, compras e o que mais ela precisar):

- os **administradores** desenham cada processo (etapas, quem faz cada uma, prazos e o formulário);
- as **pessoas** abrem pedidos preenchendo o formulário;
- o sistema leva cada pedido a **quem precisa agir**, com prazo, e avisa por e-mail e no sino;
- todos **acompanham** em que etapa o pedido está, até o fim.

Cada empresa instala o próprio Hardo BPM, no próprio servidor, com o **próprio banco de dados**. Não existe um banco central: ninguém de fora, nem quem fez o sistema, vê os dados.

O sistema tem duas áreas:

| Área | Quem vê | O que tem |
| --- | --- | --- |
| **Workspace** | Todos | Processos (abrir pedidos), Pendências (tarefas) e Acompanhar (meus pedidos) |
| **Administração** | Só admins | Protocolos, Usuários, Construtor, Fontes de dados e Log de acessos |

---

## 2. Antes de instalar

### Do que você precisa

| Item | Para quê | Obrigatório? |
| --- | --- | --- |
| Um servidor (Linux ou Windows), com 2 GB de memória ou mais | Onde o sistema fica ligado | Sim |
| **Docker** (com Docker Compose) **ou** Python 3.12 + uv + Node.js LTS | Rodar o sistema (escolha um dos dois jeitos) | Sim |
| Um endereço com **HTTPS** (certificado) | Proteger as senhas; sem HTTPS o login não funciona fora da rede de teste | Sim |
| Um banco de dados: **SQLite** (já vem), **PostgreSQL 13+** ou **SQL Server 2017+** | Guardar tudo o que o sistema faz | Sim (o SQLite é o padrão) |
| Uma rotina de **backup** | Não perder os dados | Sim |
| Um servidor de e-mail (**SMTP**) | Avisos por e-mail | Não |
| Login corporativo com **OIDC** (Google, Microsoft, Okta, Keycloak) | Entrar com a conta da empresa | Não |

### Qual banco escolher para o sistema

| Banco | Quando usar |
| --- | --- |
| **SQLite** | Empresa pequena ou média, um servidor só. É um arquivo; não precisa instalar nada. |
| **PostgreSQL** | Quando a empresa já tem ou prefere Postgres, ou quer backups e réplicas gerenciados pela TI. |
| **SQL Server** | Quando a empresa já usa SQL Server. Precisa do driver ODBC 18 no servidor (ou a imagem Docker com `SQLSERVER=1`). |

O sistema cria sozinho a única tabela de que precisa (`bpm_registro`). O usuário do banco precisa de permissão para criar essa tabela na primeira vez, e para ler e gravar nela depois.

> **Importante:** ligue **um** processo do Hardo BPM por banco. Dois ou mais ao mesmo tempo, no mesmo banco, fazem os dados se perderem.

---

## 3. Instalar com Docker (recomendado)

### 3.1 Baixar

Baixe o projeto (botão **Code › Download ZIP** no GitHub, ou `git clone`) e abra um terminal na pasta dele.

### 3.2 Configurar

Copie o arquivo de exemplo para a raiz do projeto com o nome `.env`:

```bash
cp backend/.env.example .env
```

Abra o `.env` e preencha pelo menos:

```ini
BPM_AMBIENTE=prod
BPM_SESSION_SECRET=um-texto-secreto-longo-que-so-a-empresa-conhece
BPM_URL_SISTEMA=https://bpm.suaempresa.com.br
```

Para gerar um segredo bom:

```bash
python3 -c "import secrets;print(secrets.token_urlsafe(48))"
```

### 3.3 Subir

**Com SQLite** (o mais simples; o arquivo do banco fica num volume do Docker):

```bash
docker compose up -d
```

**Com PostgreSQL** (sobe um Postgres só para o Hardo BPM): acrescente ao `.env`

```ini
POSTGRES_SENHA=uma-senha-forte-para-o-postgres
BPM_DATABASE_URL=postgresql+psycopg://hardo:uma-senha-forte-para-o-postgres@postgres/hardo
```

e suba com o perfil `postgres`:

```bash
docker compose --profile postgres up -d
```

**Para ligar a bancos SQL Server** (como banco do sistema ou em Fontes de dados), construa a imagem com o driver da Microsoft (isso aceita a licença do driver ODBC):

```bash
SQLSERVER=1 docker compose up -d --build
```

### 3.4 Conferir

```bash
docker compose ps                 # o hardo-bpm deve ficar "healthy"
docker compose logs hardo-bpm     # mostra o código de instalação no 1º acesso
```

O sistema responde em `http://servidor:8000` (para trocar a porta, use `PORTA=8080` no `.env`). Coloque o HTTPS na frente (seção 5) e siga para o [primeiro acesso](#6-primeiro-acesso).

### 3.5 Comandos úteis

| Para | Comando |
| --- | --- |
| Ver os logs | `docker compose logs -f hardo-bpm` |
| Parar | `docker compose stop` |
| Ligar de novo | `docker compose start` |
| Reiniciar depois de mudar o `.env` | `docker compose up -d` |
| Ver os volumes (onde ficam os dados) | `docker volume ls` |

O container roda com um usuário sem privilégios, tem verificação de saúde (`/health`) e religa sozinho se o servidor reiniciar.

---

## 4. Instalar sem Docker

### 4.1 Programas

- [Python 3.12](https://www.python.org/downloads/) e [uv](https://docs.astral.sh/uv/getting-started/installation/);
- [Node.js](https://nodejs.org/) LTS (só para preparar as telas);
- para SQL Server: o [ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server).

### 4.2 Preparar as telas

```bash
cd frontend
npm install
npm run build
```

### 4.3 Configurar

```bash
cd backend
cp .env.example .env
```

Preencha o `backend/.env` (no mínimo `BPM_AMBIENTE=prod` e `BPM_SESSION_SECRET`; veja a [seção 7](#7-todas-as-configurações)).

### 4.4 Ligar

```bash
cd backend
uv sync
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

As telas e o sistema ficam juntos em `http://servidor:8000`.

### 4.5 Deixar ligado como serviço

**Linux (systemd)**, em `/etc/systemd/system/hardo-bpm.service`:

```ini
[Unit]
Description=Hardo BPM
After=network.target

[Service]
User=hardo
WorkingDirectory=/opt/hardo-bpm/backend
ExecStart=/opt/hardo-bpm/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now hardo-bpm
sudo journalctl -u hardo-bpm -f      # logs (e o código de instalação)
```

**Windows:** use o [NSSM](https://nssm.cc/) para registrar o comando `uvicorn` como serviço, com a pasta `backend` como diretório de trabalho; ou use o Docker Desktop.

---

## 5. HTTPS e endereço do sistema

Fora do modo de teste, o cookie de login só é enviado por **HTTPS**. Coloque um servidor com certificado na frente do Hardo BPM e encaminhe para a porta 8000.

**Caddy** (gera o certificado sozinho):

```
bpm.suaempresa.com.br {
    reverse_proxy 127.0.0.1:8000
}
```

**nginx**:

```nginx
server {
    listen 443 ssl;
    server_name bpm.suaempresa.com.br;
    ssl_certificate     /etc/ssl/bpm.crt;
    ssl_certificate_key /etc/ssl/bpm.key;
    client_max_body_size 12m;          # anexos de até 10 MB

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

**IIS** (Windows): instale o *URL Rewrite* e o *Application Request Routing* e crie uma regra de proxy reverso para `http://127.0.0.1:8000`.

Depois:

- em `BPM_URL_SISTEMA`, coloque o endereço com HTTPS (é o link dos e-mails);
- se o proxy está em **outra máquina ou outro container**, informe o IP dele em `FORWARDED_ALLOW_IPS`, para o sistema registrar o IP real de quem acessa.

> Só numa rede interna, sem HTTPS: `BPM_COOKIE_SEGURO=false` libera o login por HTTP. Não use isso na internet.

---

## 6. Primeiro acesso

1. Abra o endereço do sistema no navegador. A tela mostra **"Bem-vindo ao Hardo BPM"**.
2. Pegue o **código de instalação** no log do servidor:
   - Docker: `docker compose logs hardo-bpm`;
   - Linux: `journalctl -u hardo-bpm`;
   - terminal: aparece na tela onde o sistema foi ligado.

   A linha é assim: `INSTALAÇÃO NOVA: ... com o código de instalação A1B2C3D4`.
3. Preencha o código, o seu nome, o e-mail e uma senha (8 caracteres ou mais, com letras e números).
4. Pronto: você entra como o primeiro **administrador**.

O código vale uma vez só e muda a cada vez que o sistema liga, enquanto não houver um admin. Assim, só quem tem acesso ao servidor consegue criar o primeiro admin.

---

## 7. Todas as configurações

As configurações ficam no arquivo `.env` (na raiz do projeto com Docker; em `backend/.env` sem Docker). Depois de mudar, reinicie o sistema.

### Essenciais

| Variável | Padrão | O que faz |
| --- | --- | --- |
| `BPM_AMBIENTE` | `dev` (Docker: `prod`) | `prod` para uso real. `hml` para um ambiente de testes da empresa. `dev` só para desenvolvimento: tem login de teste sem senha (só no próprio computador). |
| `BPM_SESSION_SECRET` | aleatório em `dev` | Segredo que assina o login. **Obrigatório** fora de `dev`. Se mudar, todos precisam entrar de novo. |
| `BPM_DATABASE_URL` | `sqlite:///dados/hardo.db` | Banco do sistema. Veja os exemplos abaixo. |
| `BPM_URL_SISTEMA` | `http://localhost:5173` | Endereço do sistema, usado no botão dos e-mails. |
| `BPM_EXEMPLOS` | ligado só em `dev` | `true` carrega os processos e pessoas de exemplo (fictícios). |

Exemplos de `BPM_DATABASE_URL`:

```ini
# SQLite (um arquivo)
BPM_DATABASE_URL=sqlite:///dados/hardo.db
# PostgreSQL
BPM_DATABASE_URL=postgresql+psycopg://usuario:senha@servidor:5432/hardo
# SQL Server
BPM_DATABASE_URL=mssql+pyodbc://usuario:senha@servidor/hardo?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes
```

Se a senha do banco tiver caracteres especiais (`@`, `:`, `/`, `#`), troque-os pelo código de URL (`@` vira `%40`, `:` vira `%3A`, `/` vira `%2F`, `#` vira `%23`).

### Login

| Variável | Padrão | O que faz |
| --- | --- | --- |
| `BPM_LOGIN_SENHA` | `true` | Login com e-mail e senha do próprio sistema. |
| `BPM_OIDC_ISSUER` | vazio | Endereço do provedor de login da empresa (seção 9). |
| `BPM_OIDC_CLIENT_ID` | vazio | Identificador do aplicativo no provedor. |
| `BPM_OIDC_CLIENT_SECRET` | vazio | Segredo do aplicativo no provedor. |
| `BPM_OIDC_NOME` | `Entrar com a conta da empresa` | Texto do botão na tela de login. |
| `BPM_OIDC_ESCOPOS` | `openid profile email` | Acrescente `groups` se o provedor enviar os grupos. |
| `BPM_GRUPO_DEV` | `BPM-DEV` | Quem estiver neste grupo (vindo do login corporativo) é admin. |
| `BPM_SESSION_MAX_AGE_HORAS` | `10` | Depois de quantas horas o login expira. |
| `BPM_COOKIE_SEGURO` | ligado fora de `dev` | `false` libera o login sem HTTPS (só rede interna). |

### Integrações

| Variável | Padrão | O que faz |
| --- | --- | --- |
| `BPM_INTEGRACAO_SQL` | vazio | Opcional: uma conexão "principal" com um banco da empresa (URL do SQLAlchemy ou string ODBC do SQL Server). As outras conexões são cadastradas na tela. |
| `BPM_INTEGRACAO_TEMPO_LIMITE` | `60` | Segundos que cada chamada a banco ou API pode levar. |
| `BPM_EXPORTACAO_GRAVAR` | `false` | Liga a gravação da aba "Exportar dados" (só SQL Server, na conexão principal). |

### E-mail

| Variável | Padrão | O que faz |
| --- | --- | --- |
| `BPM_SMTP_SERVIDOR` | vazio | Servidor SMTP. Vazio: os e-mails não saem, só ficam registrados como "Simulado". |
| `BPM_SMTP_PORTA` | `587` | Porta do SMTP. |
| `BPM_SMTP_SEGURANCA` | `starttls` | `starttls`, `ssl` ou `nenhuma`. |
| `BPM_SMTP_USUARIO` / `BPM_SMTP_SENHA` | vazio | Login do SMTP. |
| `BPM_SMTP_REMETENTE` | `Hardo BPM <hardo-bpm@localhost>` | Quem aparece como remetente. |
| `BPM_EMAIL_DESVIO` | vazio | Manda **todo** e-mail para esta caixa (para testes). |

### Docker e rede

| Variável | Padrão | O que faz |
| --- | --- | --- |
| `PORTA` | `8000` | Porta do servidor onde o sistema fica (Docker). |
| `POSTGRES_SENHA` | vazio | Senha do PostgreSQL do perfil `postgres` (Docker). |
| `SQLSERVER` | `0` | `1` constrói a imagem com o driver do SQL Server (Docker). |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | IPs dos proxies em que o sistema confia para saber o IP real de quem acessa. |
| `BPM_PASTA_TELAS` | `../frontend/dist` | Pasta das telas já preparadas. |

---

## 8. Pessoas, funções e lojas

Tudo em **Administração › Usuários**.

### Usuários

- **Adicionar usuário:** informe o e-mail, o nome e uma **senha provisória**. A pessoa entra com ela e escolhe uma senha sua no primeiro acesso. Se a empresa usa só o login corporativo, deixe a senha vazia: a pessoa entra pelo botão da empresa.
- **Acesso:** *Usuário comum* ou *Admin*. Tirar o admin de alguém vale na hora.
- **Definir senha** (ícone de chave): redefine a senha como provisória, para quem esqueceu. As sessões abertas dessa pessoa caem.
- **Espelhar** (ícone de copiar): copia as funções e as lojas de outra pessoa.
- **Remover acesso:** a pessoa não entra mais, mas continua no histórico dos pedidos.
- **Apagar:** só para quem não aparece em nenhum pedido.
- Ninguém remove o próprio acesso, e o sistema sempre mantém pelo menos um admin.

Cada pessoa troca a própria senha no menu **Configurações › Trocar senha**.

### Funções

Funções são os papéis das pessoas nos processos ("RH", "Gerência Regional", "Financeiro"). Nos processos, cada etapa é feita por uma **função**, nunca por uma pessoa fixa: se alguém sai de férias ou muda de cargo, basta mudar quem está na função.

- Crie em **Usuários › Funções** e adicione as pessoas.
- Uma função **com subfunção** divide as tarefas por loja ou unidade (veja abaixo).
- Uma função em uso por um processo não pode ser apagada.

### Subfunções (lojas e unidades)

Para empresas com várias lojas ou unidades: em **Usuários › Subfunções**, cadastre as lojas, agrupadas por marca ou rede. Depois, em cada pessoa, marque as lojas (ou marcas inteiras) que ela atende.

Num processo, a etapa feita por uma função com subfunção vai **só para quem tem a loja do pedido**. Se ninguém da função tiver a loja, vai para a função inteira, para a tarefa nunca ficar sem dono.

---

## 9. Login com a conta da empresa (OIDC)

Funciona com Google Workspace, Microsoft Entra ID (Azure AD), Okta, Keycloak e outros provedores OIDC.

1. No provedor, crie um aplicativo do tipo **Web** com o endereço de retorno:
   `https://bpm.suaempresa.com.br/auth/callback`
2. Copie para o `.env`:

```ini
BPM_OIDC_ISSUER=https://accounts.google.com
BPM_OIDC_CLIENT_ID=...
BPM_OIDC_CLIENT_SECRET=...
```

| Provedor | `BPM_OIDC_ISSUER` |
| --- | --- |
| Google | `https://accounts.google.com` |
| Microsoft Entra ID | `https://login.microsoftonline.com/<id-do-tenant>/v2.0` |
| Okta | `https://<empresa>.okta.com/oauth2/default` |
| Keycloak | `https://<servidor>/realms/<realm>` |

3. Reinicie. A tela de login ganha o botão **"Entrar com a conta da empresa"**.

Quem entra pela primeira vez vira usuário comum. Para tornar alguém admin, marque na tela Usuários ou ponha a pessoa no grupo `BPM_GRUPO_DEV` do provedor (e acrescente `groups` em `BPM_OIDC_ESCOPOS`, se o provedor enviar grupos assim).

O login com senha e o login corporativo podem funcionar juntos. Para usar só o corporativo: `BPM_LOGIN_SENHA=false`.

---

## 10. Fontes de dados (bancos e APIs)

Em **Administração › Fontes de dados**, o admin decide o que os processos podem usar dos outros sistemas da empresa. Nada é usado sem estar liberado aqui.

A aba **Liberadas** mostra um bloco por processo, com o que cada um usa separado em procedures, funções, views, tabelas e APIs. Uma fonte usada por mais de um processo aparece em cada bloco ("Também em: …"); as liberadas que nenhum processo usa ficam no bloco **Sem processo**, no fim. A busca procura pelo nome da fonte ou do processo.

### Para que cada fonte serve

| Uso | Para quê | Exemplo |
| --- | --- | --- |
| **Lista** | Opções de um campo do formulário | Lista de clientes, filiais, produtos |
| **Consulta** | Botão do formulário que busca dados e preenche outros campos | "Validar CPF" que traz nome e cargo |
| **Ação** | Etapa automática do fluxo, que grava em outro sistema | Registrar o reembolso no financeiro |
| **Responsável** | Descobrir quem faz uma etapa (devolve logins) | O gestor do centro de custo |

### Bancos de dados

Aceita **PostgreSQL, MySQL/MariaDB, SQL Server, Oracle e SQLite**, quantos bancos a empresa tiver.

1. Aba **Bancos de dados › Nova conexão**: dê um nome curto (ex.: `erp`), escolha o tipo e preencha servidor, porta, banco, usuário e senha. Opções extras vão uma por linha (ex.: `TrustServerCertificate=yes` no SQL Server, `sslmode=require` no PostgreSQL).
2. **Testar conexão** confirma o acesso.
3. **Objetos do banco** lista as tabelas, views, procedures e funções que o usuário da conexão enxerga.
4. **Liberar** o que os processos podem usar, escolhendo o uso. O objeto ganha o nome `conexão.esquema.nome` (ex.: `erp.public.clientes`), que é o que você digita no formulário do processo.
5. Se o objeto mudar no banco, use **Atualizar do banco** (ícone de setas) na aba Liberadas.

Regras de segurança:

- o Hardo BPM **nunca** altera tabelas nem procedures da empresa: só lê tabelas e views e chama procedures e funções liberadas;
- os nomes são conferidos e os valores vão sempre como parâmetros;
- use um usuário de banco só com permissão de **leitura** e de **executar** as procedures liberadas;
- a senha da conexão fica guardada no banco do Hardo BPM e nunca volta para a tela.

Como cada banco funciona:

| Banco | Listas e consultas | Etapas automáticas (ação) |
| --- | --- | --- |
| SQL Server | Tabelas, views, funções e procedures que devolvem linhas | Procedures |
| MySQL / MariaDB | Tabelas, views, funções e procedures que devolvem linhas | Procedures |
| PostgreSQL | Tabelas, views e funções | Procedures (sem linhas de volta) |
| Oracle | Tabelas, views e funções | Procedures (sem linhas de volta) |
| SQLite | Tabelas e views | — |

Tabelas de itens e escolhas múltiplas vão para a procedure como **texto JSON**. Toda etapa automática recebe também `@chave_execucao` (se a procedure tiver esse parâmetro), para ela poder ignorar repetições.

### APIs (HTTP)

Para sistemas com API (ERP, RH, CRM): **APIs (HTTP) › Nova API**.

- **Nome**, **uso**, **método** (GET, POST ou PUT) e **URL**;
- **cabeçalhos**, um por linha (ex.: `Authorization: Bearer ...`), guardados e mostrados mascarados;
- **parâmetros**: o que o formulário manda (vão no corpo JSON, ou na URL no GET, sem o `@`);
- **colunas da resposta**: o que a API devolve;
- **onde está a lista** (opcional): o caminho até a lista na resposta, ex.: `dados.itens`.

A resposta precisa ser JSON: uma lista de objetos, um objeto ou, com "onde está a lista", a lista dentro dele. Toda etapa automática manda o cabeçalho `Idempotency-Key`.

### Testar

**Testar** roda a fonte de verdade e mostra as primeiras linhas. Fontes de **ação** não são testadas pela tela, porque gravam dados: teste-as pelo fluxo, com um pedido de homologação (seção 12).

---

## 11. Criar um processo

Em **Administração › Construtor › Novo processo**: informe o código (ex.: `FIN.02`), o nome e a área. O processo é montado em abas.

### 11.1 Começar

Nome, área, descrição e **quem mais pode cancelar** (uma função que vê e cancela qualquer pedido do processo, além de quem pediu e dos admins).

### 11.2 Fluxo

O desenho do processo, em BPMN (o padrão de mercado). À esquerda ficam as formas; arraste para o quadro.

- **Função (raia):** cada faixa horizontal é uma função. As atividades dentro dela são feitas por quem está na função. Escolha a função no painel à direita.
- **Início** e **Fim:** onde o pedido começa e termina. Um processo pode ter mais de um início (ex.: um para a loja e outro para a supervisão); cada pessoa só vê o início da sua função.
- **Tarefa:** algo que alguém faz (pode preencher campos do formulário).
- **Aprovação:** aprovar ou reprovar. Reprovar exige motivo. Tem prazo em dias úteis (padrão 2) ou "sem limite".
- **Automação:** o sistema faz sozinho, chamando uma fonte de **ação** (seção 10).
- **Decisão:** um desvio "Sim/Não" a partir das respostas do formulário.
- **Iniciar processo:** abre um pedido de outro processo, passando dados.
- **Seta:** liga as etapas. Duas setas especiais:
  - **"Prazo vencido":** se o prazo da etapa vencer, o pedido segue por ela (escalonamento);
  - **"Reprovado":** na aprovação, leva o pedido de volta para correção em vez de encerrar.
- **Campos desta etapa:** no painel de cada atividade, marque quais campos a pessoa preenche, só vê ou não vê.

Use **Conferir fluxo** para ver os problemas do desenho, cada um levando até o lugar certo.

### 11.3 Formulário

O formulário que a pessoa preenche, dividido em **abas** (os passos) e **blocos**.

- **Montar:** a estrutura à esquerda e as propriedades do componente à direita.
- **Pré-visualização:** o formulário como a pessoa verá; dá para preencher para testar, arrastar componentes e mudar a largura (1/3, 1/2, 2/3 ou inteira).

Tipos de componente:

| Tipo | Para quê |
| --- | --- |
| Texto curto e texto longo | Respostas escritas. O texto curto aceita formato: CPF, CNPJ, celular ou personalizado (`0` = número, `A` = letra, `*` = os dois). |
| Número | Valores. Também aceita formato. |
| Data | Com limite opcional (ex.: de hoje até 30 dias). |
| Escolha única e múltipla | Opções fixas. |
| **Objeto de banco de dados** | Lista, texto, número ou botão alimentado por uma fonte de dados (seção 10). |
| Anexo | Fotos ou PDF, até 10 MB cada. |
| Tabela de itens | Linhas repetidas (ex.: várias despesas). |
| Texto informativo | Orientações para quem preenche. |

Em cada componente:

- **Obrigatório**, **Somente leitura**, **Descrição** (ajuda) e **valor padrão** (pode ser `$solicitante.login`, `$solicitante.nome` ou `$hoje`);
- **Condições › Mostrar só quando:** o componente só aparece se outra resposta for igual, diferente, preenchida ou vazia (várias condições com E/OU);
- **Valor automático:** "se a resposta X for Y, este componente recebe Z".

**Objeto de banco de dados**, passo a passo:

1. Escolha **Buscar em**: Proc, View, Tabela ou Função.
2. Digite o **nome** da fonte liberada (ex.: `erp.public.clientes`). O construtor encontra as colunas e os parâmetros sozinho.
3. Escolha **como aparece**: Lista (a pessoa escolhe), Texto ou Número (preenchido sozinho) ou **Botão** (a pessoa aperta e outros campos são preenchidos).
4. Em **Entrada e saída**: ligue cada parâmetro (IN) a um componente e cada coluna devolvida (OUT) ao componente que ela preenche.
5. Em views e tabelas, use o **filtro de retorno** (ex.: `cidade = Filial`) para mostrar só as linhas que interessam.

### 11.4 Exportar dados (opcional)

Diz em que tabela e coluna da empresa cada dado do pedido é gravado, a cada mudança do pedido. Só funciona com SQL Server e com `BPM_EXPORTACAO_GRAVAR=true`; até lá, mostra o SQL que seria executado (**Ver o SQL**).

### 11.5 Versões

Cada publicação cria uma versão nova; um pedido aberto termina na versão em que começou. A aba **Versões** mostra o desenho e o formulário de qualquer versão e permite **restaurar** uma antiga como rascunho. O número sobe de 1 em 1 quando o fluxo muda (5 → 6) e de 0.1 quando só o resto muda (5 → 5.1).

---

## 12. Publicar um processo

O processo passa por um teste antes de ir para todo mundo:

1. **Publicar em homologação** (aba Publicar). O sistema confere o processo e mostra o que impede a publicação (campo obrigatório impossível de preencher, etapa sem responsável, fonte que não existe...).
2. **Testar:** só os admins veem a versão em teste no Workspace, com o selo "Em homologação". Abra pelo menos **1 pedido** de teste. Pedidos de teste levam o selo "Teste" e não aparecem para as outras pessoas.
3. **Pedir publicação em produção:** o sistema mostra a lista do que mudou. Quem pede conta como a 1ª verificação.
4. **Outro admin aprova** (ou recusa, com motivo). Ao aprovar, a versão entra no ar para todos. Os admins recebem aviso no sino e por e-mail.

---

## 13. O dia a dia de quem usa

### Processos (abrir um pedido)

Escreva com suas palavras o que precisa ("reembolso de táxi") ou o código do processo; ou escolha na lista, agrupada por área. O formulário vem em passos, com barra de progresso:

- os campos aparecem conforme as respostas;
- o **rascunho é salvo sozinho** neste navegador (e apagado ao sair);
- o último passo, **Resumo**, mostra tudo, quem vai aprovar e o prazo;
- ao enviar, o pedido ganha um número (protocolo).

### Pendências (tarefas)

As tarefas que esperam por você, com as atrasadas primeiro, e o contador no menu.

- Abra a tarefa, confira os dados e **aprove, reprove (com motivo) ou conclua**.
- Tarefa de uma função com várias pessoas: aparece para todas com **"Pegar para mim"**. Só quem pegou decide; quem pegou pode **devolver para a função**, e um admin pode liberar a tarefa de quem está ausente.

### Acompanhar

Os seus pedidos, com o progresso e o filtro *Todos / Em andamento / Encerrados*. Dentro de cada pedido:

- as **etapas**: onde está, com quem e até quando;
- o **histórico** completo, com **comentários**;
- os **anexos** (imagens abrem ampliadas; PDF abre numa aba nova);
- **Cancelar pedido** (quem pediu, enquanto está em andamento; o motivo é obrigatório).

### Sino de avisos

Avisa de tarefa nova, de pedido cancelado e de cada novidade no histórico dos pedidos em que você está.

---

## 14. Suporte e acompanhamento

Para os admins, em **Administração**:

- **Protocolos:** encontre qualquer pedido pelo número, pelo processo ou por quem pediu, com filtros (precisam de atenção, processo, data, produção ou teste). Dentro do pedido:
  - os alertas, onde ele está e com quem;
  - o **fluxo em imagem**, com o caminho percorrido;
  - o formulário com o valor que a pessoa vê e o gravado;
  - cada chamada a banco ou API, com os parâmetros, o retorno e o erro;
  - **Copiar resumo** (para um chamado), **Ver como o usuário vê** e **Cancelar pedido**.
- **Erro de automação:** se uma etapa automática falha, o pedido se encerra sozinho. Quem pediu é avisado, sem o motivo técnico, e orientado a abrir um chamado. O motivo fica na aba **Automações** do protocolo.
- **Log de acessos:** cada entrada, saída e tentativa barrada, com data, pessoa, forma de login e IP.

---

## 15. E-mails

Com o SMTP configurado (seção 7), o sistema manda e-mail:

- de **tarefa nova** para quem deve fazer;
- de **aprovado, reprovado ou concluído** para quem pediu;
- de **cancelado** para quem pediu e quem estava com a tarefa;
- de **erro de automação** para quem pediu;
- do **envio para produção** (pedido, aprovação, recusa) para os admins.

Pedidos de teste levam `[TESTE]` no assunto. Em testes, use `BPM_EMAIL_DESVIO` para mandar tudo para uma caixa só.

---

## 16. Backup e restauração

Faça backup **todo dia** e teste a restauração de vez em quando.

### SQLite (padrão)

O banco é o arquivo `backend/dados/hardo.db`.

**Sem Docker:**

```bash
sqlite3 backend/dados/hardo.db ".backup '/backups/hardo-$(date +%F).db'"
```

**Com Docker** (o arquivo fica num volume; veja o nome com `docker volume ls`):

```bash
docker compose stop hardo-bpm
docker run --rm -v hardo-bpm_hardo-dados:/dados -v "$PWD":/backup alpine \
  tar czf /backup/hardo-dados-$(date +%F).tgz -C /dados .
docker compose start hardo-bpm
```

Para restaurar, pare o sistema, devolva o arquivo (ou descompacte no volume) e ligue de novo.

### PostgreSQL

```bash
pg_dump -U hardo -d hardo -F c -f hardo-$(date +%F).dump        # backup
pg_restore -U hardo -d hardo --clean hardo-AAAA-MM-DD.dump        # restaurar
```

Com o Postgres do Docker: `docker compose exec postgres pg_dump -U hardo -d hardo -F c > hardo.dump`.

### SQL Server

Use o backup normal do SQL Server (plano de manutenção ou `BACKUP DATABASE`).

> O banco guarda também as **senhas das conexões** de Fontes de dados e os **anexos**: proteja os backups como dados sigilosos.

---

## 17. Atualizar para uma versão nova

1. Faça um **backup** (seção 16).
2. Baixe a versão nova, **mantendo** o seu `.env` e os dados.
3. **Com Docker:**

   ```bash
   docker compose up -d --build
   ```

   **Sem Docker:**

   ```bash
   cd frontend && npm install && npm run build
   cd ../backend && uv sync
   ```

   e reinicie o serviço.
4. Confira o `/health` e entre no sistema. Os dados continuam lá.

---

## 18. Segurança

O que o sistema já faz:

- senhas guardadas só como resumo (scrypt), nunca a senha;
- trava de 15 minutos depois de 5 senhas erradas seguidas (por usuário e endereço);
- código de instalação para criar o primeiro admin;
- sessão conferida a cada clique: remover o acesso ou trocar a senha derruba as sessões abertas;
- toda a Administração só para admins;
- proteção contra o sistema ser aberto dentro de outro site;
- arquivo do banco SQLite acessível só pelo usuário do sistema;
- nada de comandos que alterem tabelas ou procedures da empresa.

O que a empresa precisa garantir:

- [ ] `BPM_AMBIENTE=prod` e um `BPM_SESSION_SECRET` forte e secreto;
- [ ] HTTPS na frente do sistema;
- [ ] o `.env` e a pasta de dados acessíveis só para quem administra o servidor;
- [ ] usuários de banco com o mínimo de permissão (leitura e executar o que for liberado);
- [ ] backup diário, guardado com segurança e testado;
- [ ] um processo do sistema por banco;
- [ ] remover o acesso de quem sai da empresa (ou pelo login corporativo).

---

## 19. Solução de problemas

| Problema | O que fazer |
| --- | --- |
| O sistema não liga: "Defina BPM_SESSION_SECRET" | Preencha `BPM_SESSION_SECRET` no `.env` (fora de `dev` é obrigatório). |
| Entro com a senha certa e volto para o login | O endereço está sem HTTPS. Coloque o HTTPS (seção 5) ou, só em rede interna, `BPM_COOKIE_SEGURO=false`. |
| "Código de instalação incorreto" | Pegue o código mais recente no log: ele muda a cada vez que o sistema liga. |
| "Muitas tentativas erradas" | Espere 15 minutos, ou peça a um admin para definir uma senha provisória. |
| Esqueci a senha e não há outro admin | Use o comando de manutenção no servidor (veja abaixo). |
| Perdi o único admin (ex.: a pessoa saiu) | Use o comando `admin` no servidor (veja abaixo). |
| "Aguardando o banco de dados ficar disponível" no log | O banco ainda está subindo ou o endereço está errado. Confira o `BPM_DATABASE_URL`. |
| Testar conexão em Fontes de dados: "Não conectou" | Confira servidor, porta, firewall, usuário e senha. No SQL Server, o driver ODBC precisa estar instalado (Docker: `SQLSERVER=1`). |
| A lista do formulário vem vazia | Teste a fonte em Fontes de dados; confira se os parâmetros estão ligados aos campos certos e se o filtro de retorno faz sentido. |
| Pedido encerrado com "Erro de automação" | Veja o motivo em Protocolos › Automações. Corrija na fonte de dados ou no outro sistema e peça para a pessoa abrir o pedido de novo. |
| E-mails não chegam | Veja "Falha ao enviar o e-mail" no log da API e confira servidor, porta, segurança, usuário e senha do SMTP (`BPM_SMTP_*`). Com `BPM_SMTP_SERVIDOR` vazio, nada sai. |
| A página mostra o sistema mas não carrega dados | Confira o `/health` e o log. Se a tela foi preparada sem a API (`npm run dev`), use a porta da API (`8000`). |

### Comandos de manutenção

Rode no servidor, **com o sistema parado**, e ligue de novo depois:

| Para | Com Docker | Sem Docker (na pasta `backend`) |
| --- | --- | --- |
| Senha provisória para alguém | `docker compose run --rm hardo-bpm python -m app.cli senha maria@empresa.com` | `uv run python -m app.cli senha maria@empresa.com` |
| Tornar alguém admin | `docker compose run --rm hardo-bpm python -m app.cli admin maria@empresa.com` | `uv run python -m app.cli admin maria@empresa.com` |

O comando de senha mostra a senha provisória na tela; a pessoa entra com ela e escolhe uma senha sua.

---

## 20. Limites conhecidos

- **Um processo por banco:** ligar dois ou mais no mesmo banco faz os dados se perderem.
- **Tamanho:** os dados ficam carregados na memória enquanto o sistema roda. Para dezenas de milhares de pedidos está bem; volumes muito maiores pedem outra arquitetura.
- **Etapas automáticas sem nova tentativa:** se falhar, o pedido se encerra com erro (seção 14).
- **Procedures no PostgreSQL e no Oracle** não devolvem linhas: para listas e consultas, use funções, views ou tabelas.
- **Exportar dados** funciona só com SQL Server.
- **Uso em produção:** o sistema tem testes automáticos e foi testado com SQLite e PostgreSQL. SQL Server, MySQL, Oracle, o login corporativo e o e-mail estão prontos, mas ainda não foram postos à prova numa empresa. Comece por um piloto com um processo.

---

<div align="center">
<img src="../hardo-logo/hardo-icon.svg" alt="" width="36" />
<br />
<sub>Hardo BPM · código aberto sob a licença MIT</sub>
</div>
