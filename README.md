<div align="center">

<img src="hardo-logo/hardo-lockup-light-bg.png" alt="Hardo" width="420" />

# Hardo BPM

**Organize os pedidos da sua empresa num só lugar: quem pede, quem aprova e em que pé está cada solicitação.**

[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)
![Código aberto](https://img.shields.io/badge/c%C3%B3digo-aberto-FF5A1F)
![Versão](https://img.shields.io/badge/vers%C3%A3o-1.0-121417)

</div>

> [!TIP]
> **Guia completo:** instalação (com e sem Docker), todas as configurações, como montar processos, o uso de cada tela, backup, atualização, segurança e solução de problemas estão em **[docs/GUIA.md](docs/GUIA.md)**.

---

## O que é

Toda empresa tem pedidos que passam por várias pessoas: liberar o acesso de um funcionário novo, reembolsar uma despesa, informar um desligamento. Quando isso corre por e-mail, mensagem ou papel, é comum o pedido se perder, ninguém saber com quem ele está e o prazo passar sem ninguém perceber.

O **Hardo BPM** resolve isso. Ele é um sistema **gratuito e de código aberto** onde:

1. a empresa **monta** cada processo uma vez, numa tela visual;
2. as pessoas **abrem pedidos** preenchendo um formulário simples;
3. o sistema **leva o pedido** para quem precisa agir, na ordem certa e com prazo;
4. todo mundo **acompanha** em que etapa o pedido está, até o fim.

> **BPM** vem do inglês *Business Process Management*, ou seja, gestão de processos de negócio.

## Como funciona, na prática

Imagine um **pedido de reembolso**:

1. **Ana** abre o processo "Reembolso de despesas", preenche o valor, o motivo e anexa a foto da nota.
2. O sistema envia o pedido para a **gerência da filial dela**, que recebe um aviso e tem **2 dias úteis** para responder.
3. **Bruno**, o gerente, aprova (ou reprova, explicando o motivo).
4. Depois de aprovado, o sistema **registra o reembolso sozinho** e avisa a Ana que terminou.

Em qualquer momento, a Ana vê em que etapa o pedido está, com quem e até quando. Se o prazo passar, o atraso aparece em destaque.

## Para quem é

| Quem | O que faz no sistema |
| --- | --- |
| **Quem pede** | Escolhe o processo, preenche o formulário em passos (o rascunho é salvo sozinho) e acompanha o andamento. |
| **Quem aprova ou executa** | Vê as suas **Pendências**, com as atrasadas primeiro, e aprova, reprova ou conclui cada tarefa. |
| **Quem administra** | Desenha os processos, cadastra as pessoas e as funções, e ajuda quando algum pedido trava. |

## O que dá para fazer

- **Desenhar processos sem programar:** as etapas são montadas arrastando formas na tela (início, tarefa, aprovação, decisão, fim).
- **Criar formulários sob medida:** texto, número, data, listas, tabelas, anexos e campos que só aparecem quando fazem sentido.
- **Definir quem faz cada etapa por função**, como "Gerência Regional" ou "RH", e não por uma pessoa fixa. Se alguém sai de férias ou muda de cargo, o processo continua funcionando.
- **Prazos em dias úteis**, com aviso de atraso e, se quiser, o pedido seguindo para outra pessoa quando o prazo vence.
- **Reprovar devolvendo:** em vez de encerrar, a reprovação pode mandar o pedido de volta para correção.
- **Avisos** no próprio sistema e por e-mail quando chega uma tarefa ou o pedido muda.
- **Comentários e anexos** em cada pedido.
- **Histórico completo:** quem fez o quê e quando, em cada pedido.
- **Área de suporte** para encontrar qualquer pedido pelo número e ver exatamente onde ele parou.
- **Testar antes de publicar:** um processo novo pode ser testado à parte antes de ir para todo mundo, e a publicação final precisa da aprovação de um segundo administrador.
- **Funciona no computador e no celular.**

## Palavras que você vai ver no sistema

| Palavra | O que significa |
| --- | --- |
| **Processo** | O "modelo" de um tipo de pedido, como "Reembolso de despesas". É criado uma vez e usado muitas vezes. |
| **Pedido** (ou protocolo) | Cada vez que alguém usa um processo. Todo pedido ganha um número, como #510042. |
| **Etapa** | Cada passo do caminho do pedido: preencher, aprovar, registrar, terminar. |
| **Função** | Um papel na empresa, como "RH" ou "Gerência Regional". As tarefas vão para quem tem a função. |
| **Pendências** | A lista de tarefas que estão esperando por você. |
| **Automação** | Uma etapa que o sistema faz sozinho, sem ninguém precisar clicar. |

## Experimente com os exemplos

O projeto já vem com três processos prontos, usando pessoas e dados **fictícios**, para você testar sem montar nada:

| Processo | O que mostra |
| --- | --- |
| **TI.01** · Solicitação de acesso a sistemas | Um pedido simples, sem aprovação: enviou, o sistema libera os acessos sozinho. |
| **FIN.01** · Reembolso de despesas | Um pedido com aprovação do gestor, prazo, tabela de despesas e anexos. |
| **RH.01** · Desligamento de colaborador | Um processo completo, com vários setores, prazos que escalam e devolução para correção. |

## Como baixar

**Jeito mais fácil:** no topo desta página, clique no botão verde **Code** e depois em **Download ZIP**. Descompacte o arquivo numa pasta do seu computador.

**Se você usa o Git:** clique em **Code**, copie o endereço e rode `git clone` seguido do endereço copiado.

## Experimentar no seu computador

Para conhecer o sistema com os exemplos. O Hardo BPM tem duas partes que precisam estar ligadas ao mesmo tempo: o **sistema** (que guarda e processa os pedidos) e as **telas** (o que você vê no navegador).

**1. Instale os programas necessários** (só na primeira vez):

- [Python 3.12](https://www.python.org/downloads/) e o [uv](https://docs.astral.sh/uv/getting-started/installation/), que rodam o sistema;
- [Node.js](https://nodejs.org/) (a versão LTS), que roda as telas.

**2. Abra dois terminais** (o "Terminal" no Mac ou o "Prompt de Comando" no Windows) dentro da pasta do projeto.

**3. No primeiro terminal, ligue o sistema:**

```bash
cd backend
uv sync
uv run uvicorn app.main:app --port 8000
```

**4. No segundo terminal, ligue as telas:**

```bash
cd frontend
npm install
npm run dev
```

Na primeira vez, esses comandos baixam o que o projeto precisa e podem levar alguns minutos. Deixe os dois terminais abertos enquanto usa o sistema.

**5. Abra no navegador:** **http://localhost:5173**

### Como entrar na demonstração

Na demonstração não há senha: basta digitar um dos nomes abaixo para entrar no papel de cada pessoa.

| Nome | Quem é | O que vale testar |
| --- | --- | --- |
| `ana.ribeiro` | Funcionária de loja | Abrir um reembolso e acompanhar o pedido |
| `bruno.costa` | Gerente regional | Ver as pendências e aprovar ou reprovar |
| `admin` | Administrador | Desenhar processos, cadastrar pessoas e ver todos os pedidos |

Dica: abra um pedido como `ana.ribeiro`, saia, entre como `bruno.costa` e aprove. Depois volte como `ana.ribeiro` para ver o pedido concluído.

## Usar na sua empresa

Para usar de verdade, o sistema roda num servidor da empresa (Windows ou Linux), começa vazio, sem os exemplos, e guarda tudo num banco de dados que é só da empresa.

### O que você precisa

| Item | Para quê | Obrigatório? |
| --- | --- | --- |
| **Um servidor** (Windows Server 2019+, Ubuntu 22.04+ ou parecido), com 2 GB de memória ou mais | Onde o sistema fica ligado | Sim |
| **[Python 3.12](https://www.python.org/downloads/)** e **[uv](https://docs.astral.sh/uv/getting-started/installation/)** | Rodar o sistema | Sim |
| **[Node.js](https://nodejs.org/)** (versão LTS) | Preparar as telas (só na instalação e nas atualizações) | Sim |
| **Um endereço com HTTPS** (certificado) na frente do sistema, pelo IIS, nginx, Caddy ou o que a TI já usa | Proteger as senhas e o login: sem HTTPS, o login não funciona fora da rede de teste | Sim |
| **Um banco de dados:** SQLite (já vem, nada a instalar), PostgreSQL 13+ ou SQL Server 2017+ | Guardar usuários, processos, pedidos e anexos | Sim (o SQLite é o padrão) |
| **[ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server)** | Só se o banco do sistema for SQL Server ou se for ligar a um SQL Server da empresa (os drivers de PostgreSQL, MySQL e Oracle já vêm junto) | Depende |
| **Uma rotina de backup** do banco (do arquivo `backend/dados/hardo.db`, no caso do SQLite) | Não perder os dados se o servidor tiver problema | Sim |
| **Um servidor de e-mail (SMTP)** | Avisar as pessoas por e-mail | Não |
| **Login corporativo com OIDC** (Google Workspace, Microsoft Entra ID, Okta, Keycloak) | Entrar com a conta da empresa, sem senha própria do sistema | Não |

### Jeito mais fácil: Docker

Com o [Docker](https://docs.docker.com/get-docker/) instalado no servidor, na pasta do projeto:

```bash
cp backend/.env.example .env        # depois preencha BPM_SESSION_SECRET e BPM_URL_SISTEMA
docker compose up -d                # com PostgreSQL: docker compose --profile postgres up -d
docker compose logs hardo-bpm       # mostra o código de instalação do primeiro acesso
```

O sistema fica em `http://servidor:8000`, com o banco num volume do Docker. Os detalhes (PostgreSQL, SQL Server, HTTPS, backup) estão no [guia](docs/GUIA.md#3-instalar-com-docker-recomendado).

### Sem Docker

**1. Baixe o projeto e instale os programas** do passo anterior no servidor.

**2. Prepare as telas** (uma vez, e de novo a cada atualização):

```bash
cd frontend
npm install
npm run build
```

**3. Configure o sistema:** dentro da pasta `backend`, copie o arquivo `.env.example` com o nome `.env` e preencha. O mínimo é:

- `BPM_AMBIENTE=prod`;
- `BPM_SESSION_SECRET` com um texto secreto longo (o próprio arquivo ensina a gerar um);
- `BPM_DATABASE_URL`, que diz onde guardar os dados:

| Banco | Quando usar | Exemplo |
| --- | --- | --- |
| **SQLite** (padrão) | Empresas pequenas: um arquivo, sem instalar nada | `sqlite:///dados/hardo.db` |
| **PostgreSQL** | Empresas que já têm ou preferem Postgres | `postgresql+psycopg://usuario:senha@servidor/banco` |
| **SQL Server** | Empresas que já usam SQL Server | `mssql+pyodbc://usuario:senha@servidor/banco?driver=ODBC+Driver+18+for+SQL+Server` |

O sistema cria sozinho a tabela de que precisa. Lembre de incluir o banco no backup da empresa.

**4. Ligue o sistema:**

```bash
cd backend
uv sync
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

As telas e o sistema ficam juntos em **http://servidor:8000**. Na internet ou na rede da empresa, coloque um endereço com **HTTPS** na frente (IIS, nginx, Caddy ou o que a TI já usa). Rode **um** processo do sistema por banco.

**5. Crie o primeiro administrador:** no primeiro acesso, a tela pede o **código de instalação**, que aparece no terminal do servidor quando o sistema liga (assim, só quem tem acesso ao servidor consegue criar o admin), e o nome, o e-mail e a senha de quem vai administrar. Depois, em **Administração › Usuários**, cadastre as pessoas com uma senha provisória, que cada uma troca no primeiro acesso.

### Antes de liberar para as pessoas

Confira esta lista:

- [ ] `BPM_AMBIENTE=prod` no arquivo `backend/.env` (sem isso, o sistema fica em modo de teste e avisa no log);
- [ ] `BPM_SESSION_SECRET` preenchido com um texto secreto longo, que só a empresa conhece;
- [ ] o endereço do sistema abre com **HTTPS**;
- [ ] o primeiro administrador foi criado e consegue entrar;
- [ ] o backup do banco está agendado e foi testado (restaurar uma cópia e abrir o sistema com ela);
- [ ] só **um** processo do sistema está ligado para esse banco;
- [ ] o arquivo `.env` e a pasta `backend/dados` não ficam acessíveis para outras pessoas do servidor.

### Atualizar para uma versão nova

1. Faça um backup do banco.
2. Baixe a versão nova por cima da pasta, mantendo o seu `backend/.env` e a pasta `backend/dados`.
3. Rode de novo `npm install` e `npm run build` na pasta `frontend`, e `uv sync` na pasta `backend`.
4. Ligue o sistema de novo. Os dados continuam lá.

### Opcional: login da empresa

Se a empresa usa Google Workspace, Microsoft 365 (Entra ID), Okta, Keycloak ou outro login com **OIDC**, preencha `BPM_OIDC_ISSUER`, `BPM_OIDC_CLIENT_ID` e `BPM_OIDC_CLIENT_SECRET`. A tela de login ganha o botão "Entrar com a conta da empresa". Quem estiver no grupo `BPM_GRUPO_DEV` entra como administrador.

### Opcional: ligar aos sistemas da empresa

Em **Administração › Fontes de dados**, o administrador escolhe o que os processos podem usar para preencher listas do formulário, buscar dados e fazer etapas automáticas:

- **APIs (HTTP):** qualquer sistema com uma API (ERP, RH, CRM). Basta cadastrar o endereço, os parâmetros e o que a resposta traz.
- **Bancos de dados:** PostgreSQL, MySQL/MariaDB, SQL Server, Oracle ou SQLite, quantos a empresa tiver. Na aba **Bancos de dados**, cadastre a conexão (servidor, banco, usuário e senha), clique em **Testar conexão**, veja os objetos do banco (tabelas, views, procedures e funções) e libere só o que os processos podem usar. Use um usuário de banco só com permissão de leitura e de executar as procedures liberadas: o Hardo BPM nunca altera tabelas nem procedures da empresa.

### Opcional: e-mails

Preencha as variáveis `BPM_SMTP_*` com o servidor de e-mail da empresa para que as pessoas recebam os avisos de tarefa nova, aprovação, reprovação e conclusão.

## Limites conhecidos

- **Um processo por banco:** ligue um processo só do sistema para cada banco. Com vários ao mesmo tempo, os dados podem se perder.
- **Tamanho:** os dados ficam carregados na memória enquanto o sistema roda. Para dezenas de milhares de pedidos está bem; volumes muito maiores pedem outra arquitetura.
- **Etapas automáticas sem nova tentativa:** se a API ou a procedure chamada falhar, o pedido se encerra com "Erro de automação" e o administrador vê o motivo em Administração › Protocolos.
- **Ainda sem uso em produção:** o sistema tem testes automáticos e foi testado com SQLite e PostgreSQL, também pelo Docker. SQL Server, MySQL, Oracle, o login corporativo e o e-mail estão prontos, mas ainda não foram postos à prova em uma empresa de verdade. Comece por um piloto com um processo.

## Perguntas frequentes

**É gratuito?**
Sim. O Hardo BPM é de código aberto, sob a licença MIT: você pode usar, copiar e adaptar sem pagar nada, inclusive numa empresa.

**Preciso saber programar para criar um processo?**
Não. Os processos e formulários são montados na própria tela, arrastando e preenchendo campos.

**Meus dados ficam guardados onde?**
No banco que você escolher (veja "Usar na sua empresa"). Na demonstração, num arquivo dentro da pasta do projeto: para começar do zero, apague a pasta `backend/dados`. Cada empresa que instala tem o seu próprio banco, no servidor dela: não existe banco central, e ninguém de fora (nem quem fez o Hardo BPM) vê os dados.

**Já dá para usar de verdade na minha empresa?**
Sim. Siga o passo a passo de "Usar na sua empresa": o sistema começa vazio, guarda tudo num banco de dados e tem login com senha ou com a conta da empresa.

**Funciona no celular?**
Sim. As telas se ajustam ao tamanho da tela.

## Licença

O Hardo BPM é distribuído sob a [licença MIT](LICENSE): você pode usar, copiar, modificar e distribuir livremente, inclusive para uso comercial. Os processos, pessoas e dados que vêm de exemplo são todos fictícios.

---

<div align="center">
<img src="hardo-logo/hardo-icon.svg" alt="" width="40" />
<br />
<sub>Feito pela <b>Hardo</b> · código aberto</sub>
</div>
