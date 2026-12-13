# Hardo BPM — Especificação do MVP

Projeto de código aberto (licença MIT).

Este documento é o guia de construção do novo BPM: um motor genérico onde a TI só desenha processos, os usuários só preenchem e acompanham, e todo trabalho operacional roda pelas stored procedures que já existem no SQL Server. Ele foi escrito para ser levado ao Claude Code como especificação do projeto.

## ⛔ REGRA ABSOLUTA: procedures e dados existentes são somente leitura

**É proibido alterar qualquer procedure ou dado existente no banco.** Não há exceção, nem para "corrigir", "testar" ou "melhorar".

- **Nunca** executar `ALTER`, `CREATE OR ALTER`, `DROP`, `CREATE` ou `RENAME` em procedures, views, funções, triggers ou tabelas do `dbo`, nem em qualquer objeto que não seja do schema `bpm`.
- **Nunca** executar `UPDATE`, `INSERT`, `DELETE`, `MERGE` ou `TRUNCATE` nas tabelas de negócio (`dbo`), com uma única exceção abaixo (Exportar dados).
- **Exceção (03/12/2026): Exportar dados da transação.** O próprio sistema, em produção, poderá fazer `INSERT`/`UPDATE` **só** nas tabelas e colunas configuradas na aba "Exportar dados" de cada processo, com comandos parametrizados e nomes conferidos (`backend/app/exportacao/comandos.py`), como as plataformas de BPM costumam fazer. Nunca `DELETE`, `MERGE`, `TRUNCATE` ou DDL.
  - **Hoje está desligado:** no protótipo a exportação é **simulada** (os comandos são montados, nada é gravado). Em produção, só grava se a variável `BPM_EXPORTACAO_GRAVAR` for ligada de propósito.
  - O Claude **nunca** executa esses comandos nem conecta no banco para testá-los. As procedures continuam intocáveis.
- **Nunca** gerar scripts de alteração de procedures para alguém rodar, nem sugerir mudar uma procedure como solução. Se uma procedure parecer errada, apenas **avisar quem mantém o projeto** e seguir sem ela.
- O sistema só **executa** procedures (`EXEC`) habilitadas no catálogo e só **lê** os metadados (`sys.procedures`, `sys.parameters`). Desde 07/12/2026 o formulário também **lê** (`SELECT`, com nomes conferidos e parâmetros) views, tabelas e funções liberadas no catálogo; só leitura, nunca escrita. As únicas tabelas que o sistema cria e altera são as do schema `bpm`.
- O login de banco do sistema terá apenas `EXECUTE` nas procedures liberadas e leitura e escrita no schema `bpm`; `INSERT`/`UPDATE` fora do `bpm` só nas tabelas de exportação liberadas, quando a exportação for ligada. Nenhuma permissão de `ALTER`, `DELETE` ou DDL fora do `bpm`.

## 📌 Ao começar uma sessão

Se existir o arquivo `SEGUIMENTO.md` na raiz do projeto, **leia-o antes de tudo**. São notas locais de quem mantém a instalação (o ponto em que paramos e a lista do que falta, com prioridade); ficam fora do git, porque podem citar sistemas internos de quem usa o Hardo BPM. Atualize-o ao fim de cada sessão.

## 🚀 Fase atual: versão 1.0, código aberto (10/12/2026)

O Hardo BPM deixou de ser protótipo: qualquer empresa instala, começa vazia e usa (guia no README, "Usar na sua empresa"). Decisões do mantenedor em 09/12/2026: SQLite, PostgreSQL ou SQL Server; login com senha e login corporativo opcional; instalação manual; integrações por procedure e por HTTP.

- **O Claude nunca conecta em banco nenhum** (nem de desenvolvimento nem de produção) e nunca pede dados de conexão. A integração com o SQL Server é escrita e testada com conexões falsas (`tests/test_fontes.py`).
- **Banco do sistema (`infra/armazem.py`):** os repositórios continuam trabalhando na memória; depois de cada alteração (middleware em `main.py`, fora do laço de eventos) o armazém grava no banco só o que mudou, numa tabela única `bpm_registro` (uma linha por item: um pedido, um usuário, um processo), em JSON (`infra/codec.py`, sem pickle; só reconstrói classes `app.`). Ao subir, lê tudo de volta. `BPM_DATABASE_URL` (padrão `sqlite:///dados/hardo.db`; vazia = só memória, como nos testes). Cada repositório diz o que guardar em `_PERSISTIR`; itens com `_impressao()` (pedido, anexo, e-mail) só são convertidos de novo quando mudam; itens de lista têm uma sequência estável. A tabela é criada sozinha; não há Alembic. **Limite:** um processo da API por banco.
- **Exemplos opcionais:** `BPM_EXEMPLOS` (padrão: só em `dev`). Sem exemplos, a instalação começa vazia e a tela de login cria o primeiro admin (`POST /auth/instalacao`, só enquanto não há admin).
- **Login (`api/auth.py`):** e-mail e senha do sistema (`BPM_LOGIN_SENHA`, padrão ligado; resumo scrypt em `infra/senhas.py`; 5 erros seguidos travam o login por 15 min); login corporativo OIDC genérico (`BPM_OIDC_*`; as `BPM_OKTA_*` antigas continuam valendo); login simulado só em `dev`. O admin define uma **senha provisória** (cadastro ou "esqueci a senha"); com ela, a API só deixa ver `/api/me` e trocar a senha (`POST /auth/senha`) até a pessoa escolher a sua. Fora de `dev`, o cookie só vai por HTTPS (`BPM_COOKIE_SEGURO=false` desliga, só para rede interna).
- **Fontes de dados (`catalogo/`, `api/fontes.py`, tela `pages/Fontes.tsx`):** o catálogo junta os exemplos simulados, os objetos dos **bancos de dados** liberados pelo admin (`catalogo/banco.py`, desde 10/12/2026 qualquer banco: PostgreSQL, MySQL/MariaDB, SQL Server, Oracle e SQLite, com quantas **conexões** a empresa quiser, cadastradas na tela (`FontesDados._conexoes`, senha mascarada) e mais a principal opcional `BPM_INTEGRACAO_SQL` (URL do SQLAlchemy ou ODBC do SQL Server); tabelas e views lidas pelo `inspect` do SQLAlchemy, procedures e funções pelo catálogo de cada banco; nome no catálogo `conexão.esquema.nome` (a principal sem a conexão); só `EXEC`/`CALL` de procedures, funções e `SELECT` de views e tabelas, com nomes conferidos e valores como parâmetros; a exportação de dados só no SQL Server) e chamadas HTTP cadastradas (`catalogo/http.py`: JSON, cabeçalhos mascarados na tela, `Idempotency-Key` com a chave de execução). Ação não é testada pela tela (grava dados); fonte em uso não é desligada nem apagada. A aba Liberadas agrupa as fontes **por processo** (no ar, em homologação ou rascunho) e, dentro de cada um, por tipo (procedures, funções, views, tabelas, APIs), com o bloco "Sem processo" no fim (13/12/2026).
- **Docker (10/12/2026):** `Dockerfile` (duas etapas: telas com Node, sistema com Python e uv; usuário sem privilégios; `BPM_AMBIENTE=prod`; `SQLSERVER=1` inclui o driver ODBC da Microsoft) e `docker-compose.yml` (volume dos dados; perfil `postgres`). O armazém espera o banco subir (até 1 min). Comandos de manutenção no servidor: `python -m app.cli senha|admin <e-mail>` (`app/cli.py`).
- **A API serve as telas** compiladas (`BPM_PASTA_TELAS`, padrão `../frontend/dist`): na instalação, um processo só.
- A "Fila de atenção" saiu (a tela Protocolos tem o filtro "Precisam de atenção").
- **Segurança (revisão de 10/12/2026):**
  - Instalação nova: o primeiro admin só é criado com o **código de instalação** que a API mostra no log ao subir (`app.state.codigo_instalacao`, vale uma vez).
  - O login de teste (`dev`) só aceita quem está no próprio computador da API (`auth.dev_login_liberado`); em `dev`, sem `BPM_SESSION_SECRET`, o segredo do cookie é aleatório a cada vez que a API sobe.
  - A cada chamada, a sessão é conferida contra o cadastro: acesso, funções e lojas valem na hora (tirar o admin não espera novo login) e trocar ou redefinir a senha derruba as outras sessões (marca da senha na sessão).
  - Login com senha: a trava conta os erros por usuário + IP, e o tempo da resposta é o mesmo com ou sem o usuário.
  - Cabeçalhos em toda resposta: `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `nosniff`, `Referrer-Policy: same-origin`.
  - Arquivo SQLite e a pasta dele só para o usuário do sistema operacional que roda a API (600/700).
  - Cada instalação tem o seu banco; não há banco central nem dados que saiam da empresa.
- Ainda não há fila com retentativa para as automações (rodam na hora) nem worker separado; os prazos são conferidos por um job dentro da API.

## Visão e princípios

O sistema substitui plataformas de BPM que separam a criação em várias telas (Processos, Workflows, eForms, Componentes), exige configuração técnica a cada processo e deixa tarefas sem prazo e sem responsável.

1. **Genérico.** Nenhum processo é programado. TI.01, reembolso ou qualquer outro existem só como dados (definição + formulário), criados pela TI no construtor.
2. **A TI só cria processos.** Não há tarefa manual da TI dentro dos fluxos. A TI só é acionada quando uma automação falha.
3. **Procedures são a única integração.** Listas do formulário (funcionários, filiais, produtos) e ações (liberar acesso, registrar pedido) são procedures do mesmo banco SQL Server. O sistema lê os parâmetros sozinho; criar processo nunca exige código.
4. **Simples para quem usa.** Busca em linguagem natural, formulário em passos, só os campos relevantes, salvamento automático, e sempre visível quem está com o pedido e até quando.
5. **Toda tarefa tem dono e prazo.** Responsável é sempre um papel ("supervisor da filial de quem pediu"), nunca uma pessoa fixa.
6. **Versões imutáveis.** Publicar cria uma versão nova; um pedido aberto termina na versão em que começou.
7. **Seguro por padrão.** Auditoria, histórico, anexos, comentários e prazos vêm ligados em todo processo.

## Escopo do MVP

O MVP está pronto quando um processo real, criado só pelo construtor, roda de ponta a ponta em produção: formulário com listas de procedures, aprovação com prazo, regra, automação por procedure e acompanhamento.

| Entra no MVP | Fica para depois |
| --- | --- |
| Login pelo Okta (AD), usuários, grupos e papéis | Geração de rascunho de processo por IA (texto → etapas) |
| Construtor: etapas (início, aprovação, tarefa, regra, automação, aviso, fim) | Modelos prontos e cópia de processo |
| Construtor de formulário com pré-visualização ao vivo e campos condicionais | Dashboards e indicadores de SLA |
| Catálogo de procedures: listas e automações, parâmetros lidos do banco | Integrações fora do SQL Server (APIs, e-mail recebido) |
| Versionamento: rascunho, testar, publicar, versões imutáveis | Aplicativo mobile (o web já será responsivo) |
| Início do usuário com busca, minhas tarefas e minhas solicitações | Assinatura eletrônica |
| Formulário em passos com salvamento automático | Importação dos processos de outra plataforma |
| Acompanhamento em linha do tempo, comentários e anexos |  |
| Prazos por etapa, lembretes e aviso de atraso |  |
| Auditoria completa e view de relatório por processo |  |

## Arquitetura e stack recomendada

O backend será em Python 3.12 com FastAPI, e o frontend em React com TypeScript. Python conversa bem com SQL Server pelo pyodbc, e o desenho do sistema não muda com a escolha da linguagem.

&#91;embedded content: arquitetura do MVP · 3 camadas\]

O navegador só fala com a API. Dentro dela, o construtor grava definições, o motor avança os pedidos e o catálogo é o único caminho até as procedures; automações e prazos rodam em jobs com fila.

| Peça | Escolha | Por quê |
| --- | --- | --- |
| API | Python 3.12 + FastAPI | Rápido de desenvolver, validação com Pydantic e documentação da API gerada sozinha |
| Banco do sistema | SQLAlchemy 2 (SQLite, PostgreSQL ou SQL Server) | Tabela única criada sozinha; ver "Fase atual" |
| Chamada de procedures | pyodbc + ODBC Driver 18 for SQL Server | Execução de procedures com parâmetros tipados, sem SQL montado em texto |
| Jobs e retentativas | Worker Python separado (APScheduler), com a fila numa tabela do schema bpm | Sem infraestrutura nova; Celery com Redis só se o volume exigir |
| Frontend | React + TypeScript + Vite | Construtor e formulários dinâmicos com pré-visualização ao vivo |
| Login | Okta via OIDC (Authlib), com os grupos do AD enviados pelo Okta | Usuários e grupos que a empresa já mantém |
| Hospedagem | Windows Server: API e worker como serviços do Windows, com o IIS na frente como proxy reverso | O servidor de produção da empresa é Windows |

## Modelo de dados

Todas as tabelas do sistema ficam num schema próprio, `bpm`, no mesmo SQL Server das procedures. A definição de cada processo (etapas, regras e formulários) é guardada como JSON numa versão imutável; os dados preenchidos ficam em JSON na instância. A aba **Exportar dados** de cada processo diz em que tabela e coluna cada dado vai (decidido em 03/12/2026; ver a exceção na regra absoluta).

| Tabela | Guarda | Campos principais |
| --- | --- | --- |
| `Usuario`, `Grupo`, `UsuarioGrupo` | Pessoas e grupos, vindos do Okta a cada login | login, nome, e-mail, ativo |
| `Processo` | O processo em si | código, nome, área, palavras de busca, quem pode abrir |
| `ProcessoVersao` | Cada versão publicada ou em rascunho | número, status (rascunho, publicada, arquivada), definição JSON, publicada por/em |
| `ProcedureCatalogo` | Procedures liberadas para uso | nome, tipo (lista, ação, responsável), parâmetros lidos do banco, habilitada |
| `Instancia` | Cada pedido (protocolo) | protocolo, versão, status, solicitante, dados JSON, criada/concluída em |
| `Tarefa` | Cada etapa humana de um pedido | etapa, responsável resolvido, status, prazo, decisão, concluída por/em |
| `ExecucaoAutomacao` | Cada chamada de procedure | procedure, parâmetros enviados, resultado, tentativa, erro, duração |
| `Evento` | Trilha de auditoria | instância, tipo, usuário, data, antes/depois |
| `Comentario`, `Anexo` | Conversa e arquivos do pedido | autor, texto ou arquivo, data |

Um rascunho em preenchimento é uma `Instancia` com status rascunho; o salvamento automático só atualiza o JSON de dados. No protótipo o rascunho fica no navegador, separado por login e apagado ao sair, para um computador compartilhado não mostrar o rascunho de outra pessoa.

Exemplo resumido da definição de uma versão:

```json
{
  "etapas": [
    { "id": "inicio", "tipo": "inicio", "formulario": "f_pedido" },
    { "id": "aprov", "tipo": "aprovacao", "responsavel": { "procedure": "sp_supervisor_da_filial", "param": "filial" }, "prazoDiasUteis": 1 },
    { "id": "regra1", "tipo": "regra", "se": { "campo": "quantidade", "op": ">", "valor": 5 }, "entao": "aprovRH", "senao": "registrar" },
    { "id": "registrar", "tipo": "automacao", "procedure": "sp_registra_pedido_uniforme", "parametros": { "@quantidade": "quantidade", "@protocolo": "$protocolo" }, "seErro": "retentar3" },
    { "id": "fim", "tipo": "fim" }
  ],
  "transicoes": [["inicio","aprov"],["aprov","regra1"],["registrar","fim"]],
  "formularios": { "f_pedido": { "passos": [ { "titulo": "Pedido", "campos": [ { "id": "quantidade", "tipo": "numero", "rotulo": "Quantidade", "obrigatorio": true } ] } ] } }
}
```

## Motor de execução e catálogo de procedures

O motor avança cada pedido etapa por etapa a partir da definição da versão: etapas humanas viram `Tarefa` com prazo, regras são avaliadas na hora, e automações vão para uma fila de jobs com retentativa.

**Três usos de procedure**, todos cadastrados no catálogo:

| Tipo | Para que serve | Contrato esperado |
| --- | --- | --- |
| Lista | Opções de um campo (funcionários, filiais) | Recebe filtros opcionais; devolve `id`, `rotulo` e colunas extras, que podem preencher outros campos sozinhas |
| Ação | Etapa de automação (liberar acesso, registrar pedido) | Recebe parâmetros ligados a campos ou ao sistema (`$protocolo`, `$solicitante`); pode devolver uma linha cujos valores voltam para os dados do pedido |
| Responsável | Resolver um papel relativo ("supervisor da filial X") | Recebe um valor do pedido; devolve um ou mais logins |

**Leitura dos parâmetros.** O catálogo lê `sys.procedures` e `sys.parameters` (nome, tipo, tamanho, se é de saída) e guarda em cache. Ao escolher a procedure no construtor, cada parâmetro é ligado automaticamente ao campo de nome mais parecido; a TI só confere. Um botão "Atualizar do banco" relê os parâmetros quando uma procedure mudar, e o construtor avisa as versões afetadas.

**Padrão das procedures.** Elas ficam em `dbo` e começam pelo código do processo (`TI01_`, `FIN01_`, `RH01_`); o catálogo usa esse prefixo para agrupá-las por processo. Cópias de backup e teste (terminadas em `_BKP`, `_BKP_<data>`, `_TESTE`, `_dev`, uma data ou um nome de pessoa) ficam ocultas por padrão. O catálogo também avisa sobre prefixos quase iguais, como `FINO5_` (com a letra O) ao lado de `FIN05_` (com zero).

Procedures de aviso e de prazo, como `FIN03_NOTIFICA_SLA_ATRASO`, podem continuar como etapas de automação, mas o motor já controla prazos e avisos sozinho; decida caso a caso ao migrar cada processo.

**Execução.** Sempre pelo pyodbc com parâmetros nomeados e tipados (`EXEC dbo.procedure @param = ?`), com o nome da procedure conferido contra o catálogo antes de cada chamada; nunca SQL montado com texto vindo do usuário. O sistema usa um login de banco próprio, com permissão só de `EXECUTE` nas procedures liberadas e de leitura e escrita no schema `bpm`. Só procedures marcadas como habilitadas no catálogo podem ser usadas.

**Falhas.** Cada chamada gera um registro em `ExecucaoAutomacao`. A política padrão é tentar de novo 3 vezes com intervalo crescente; se ainda falhar, **o pedido se encerra sozinho** (decidido em 04/12/2026), com status "Erro de automação". Quem pediu recebe um aviso de que o pedido foi encerrado por erro no sistema, sem o motivo técnico, e a orientação de abrir um chamado com a TI informando o protocolo. A TI vê o motivo em Administração › Protocolos.

**Prazos.** Um job periódico calcula prazos em dias úteis (com calendário de feriados), manda lembrete antes do vencimento e marca atraso. Se a etapa estiver configurada para isso, o atraso repassa a tarefa ao gestor.

## Telas e comportamento

São seis telas no MVP, todas responsivas; as telas do protótipo servem de referência visual.

| Tela | Quem usa | Comportamento essencial |
| --- | --- | --- |
| Início | Todos | Busca por texto livre nos nomes e palavras-chave dos processos que a pessoa pode abrir; mais usados; minhas tarefas ordenadas por prazo (atrasadas primeiro); minhas solicitações com progresso |
| Preencher | Solicitante e responsáveis | Formulário em passos com barra de progresso; campos condicionais; listas e preenchimento automático por procedure; salvamento automático; revisão final mostrando quem aprova e o prazo |
| Tarefa | Responsável | Os dados do pedido, o formulário da etapa (se houver) e os botões de decisão; reprovar exige motivo |
| Acompanhar | Solicitante e envolvidos | Linha do tempo com etapa atual, responsável e prazo; enviar lembrete; comentários e anexos; histórico completo |
| Criar processo | TI | Quatro passos: começar, etapas, formulário (com pré-visualização ao vivo), publicar com verificação automática |
| Catálogo e atenção | TI | Habilitar procedures, ver parâmetros, reler do banco; fila de automações com erro para reexecutar |

**Campos do formulário no MVP:** texto curto e longo, número, data, escolha única e múltipla, objeto de banco de dados (antes "lista de procedure"), anexo, tabela de itens (linhas repetidas) e texto informativo. Cada campo tem pergunta, ajuda opcional, obrigatório, valor padrão e condição para aparecer ("mostrar quando campo X = valor"). **Formato do texto curto (08/12/2026):** livre ou com máscara, prontos CPF, CNPJ e celular (telefone fixo, CEP e placa saíram em 08/12/2026), ou personalizado (`0` = número, `A` = letra, `*` = os dois; ex.: `000-000-000-00`). A pessoa digita só números e letras e a pontuação aparece sozinha; o valor é gravado com a pontuação, e o servidor confere o formato ao enviar (`Campo.mascara`, `formularios/mascara.py`). **Também no número (08/12/2026):** só formatos com `0` (CPF, CNPJ, celular ou personalizado); com formato, o número é gravado como texto com a pontuação. O Formato fica logo abaixo do Tipo do componente.

**Verificação ao publicar:** campo obrigatório e somente leitura precisa ter algo que o preencha (valor padrão, valor automático, saída de outro objeto ou objeto lido como texto/número), senão ninguém consegue enviar (08/12/2026); toda etapa humana tem responsável (prazo: tarefa não tem; aprovação tem dias úteis ou "sem limite", desde 03/12/2026); toda regra aponta para etapas existentes; todo parâmetro obrigatório de procedure está ligado; nenhum campo obrigatório fica impossível de preencher; não há etapas sem saída.

## Arquitetura técnica

O código é um monólito modular num único repositório, com o motor de execução isolado em Python puro. Estas regras valem desde a Fase 1 e o Claude Code deve segui-las em todas as fases.

### Organização do código

```text
bpm/
  backend/
    app/
      api/          # rotas FastAPI: só entrada, saída e permissões
      motor/        # motor de execução: Python puro, sem FastAPI e sem banco
      construtor/   # definições, validação e publicação de versões
      formularios/  # esquema de campos, condições e validação de respostas
      catalogo/     # leitura de parâmetros e execução de procedures
      infra/        # SQLAlchemy, pyodbc, Okta, e-mail, arquivos
      worker/       # jobs: automações, prazos e lembretes
    tests/
  frontend/         # React + TypeScript + Vite
  CLAUDE.md         # esta especificação (fonte única)
```

As dependências só vão num sentido: `api` → módulos → `motor`. O motor nunca importa `infra`; ele recebe por injeção as interfaces de que precisa (repositório de pedidos, executor de procedure, notificador, relógio). Assim o motor é testado sozinho, sem banco.

### Ambientes e modo de teste

| Ambiente | Banco | Procedures |
| --- | --- | --- |
| Desenvolvimento | Banco de desenvolvimento | Simuladas por padrão |
| Homologação | Cópia do banco de produção | Executadas de verdade |
| Produção | Banco de produção | Executadas de verdade |

**Separar produção e desenvolvimento (08/12/2026).**
- `BPM_AMBIENTE` = `dev`, `hml` ou `prod`. Cada ambiente tem o seu `.env`, o seu banco, o seu login de banco e o seu aplicativo no Okta; o login de homologação nunca tem acesso ao banco de produção. Homologação usa uma cópia restaurada do backup de produção, atualizada de tempos em tempos.
- **Código:** pull request → `main` → instala em homologação → testa → versão (tag) → produção.
- **Processos (são dados, não código): publicados em homologação, testados e levados para produção com 2 verificações de admin (08/12/2026, substitui o exportar/importar manual).**
  - **Publicar em homologação:** na aba Publicar, o botão principal publica o rascunho em homologação (com confirmação e a verificação). A situação fica "Publicado na homologação: vN". Só os **admins** veem essa versão no Workspace › Processos, com o selo "Em homologação" (ao lado do selo verde "Produção · vN", a versão no ar, que todos veem no Workspace e no Preencher desde 09/12/2026), e só fora do modo Produção: no modo Produção ninguém a vê e o processo continua como estava antes da alteração; os pedidos dela ficam marcados como teste (`Instancia.teste`), aparecem com o selo "Teste" e **somem na tela de produção** (modo Produção ou produção de verdade: Pendências, Acompanhar, sino e página do pedido; 09/12/2026), e não prendem a versão nem o processo (apagar versão e apagar processo os ignoram). Publicar de novo em homologação troca a versão em teste e cancela um pedido de produção em aberto.
  - **Regra:** pelo menos **1 protocolo** criado na versão de homologação antes de mandar para produção; até lá o botão "Publicar em produção" fica desligado, com a mensagem da regra e o botão "Testar no Workspace".
  - **Publicar em produção:** mostra a **lista das mudanças** feitas no desenvolvimento em relação à produção (`construtor/mudancas.py`) e pede confirmação. São **2 verificações: quem pede conta como a 1ª, e falta 1 admin diferente aprovar**. Os outros admins recebem aviso no sino e e-mail. O 2º admin aprova (a versão vai para o ar) ou recusa com motivo (fica na homologação); quem pediu pode cancelar.
  - **E-mail automático** ao aprovar ("publicado em produção") ou recusar (com o motivo), para os admins e quem pediu. No protótipo é simulado: fica guardado no envio e aparece em "Envios para produção" na aba Publicar; no MVP vai pelo SMTP.
  - Rotas: `POST .../processos/{codigo}/homologacao`, `GET .../publicacao`, `POST .../producao` (pedir), `POST .../producao/aprovar`, `POST .../producao/recusar` e `DELETE .../producao` (cancelar). Não há mais rota de publicar direto.
  - Por dentro, cada versão que passa pela homologação ganha um número interno novo, que nunca se repete (os pedidos de teste o citam).
  - **Exportar e Importar saíram das telas (08/12/2026):** o pacote (`construtor/pacote.py`) e as rotas continuam no backend, mas o caminho é a aprovação acima. No MVP, a aprovação dispara a subida para o ambiente de produção.
- **Faixa do ambiente** no topo de todas as telas, inclusive o login (`components/FaixaAmbiente.tsx`): âmbar "Homologação" em `hml`, escura "Desenvolvimento" em `dev`, nada em produção. O título da aba ganha `[HML]` (em `dev` fica sem marca desde 09/12/2026). O ambiente vem de `GET /auth/config`.
- **Modo Produção / Desenvolvimento (08/12/2026):** só quando a API roda em `dev`, o admin troca o modo na **engrenagem** do menu ("Produção" / "Homologação/Admin") ou no botão "Ver como produção" da faixa. O modo Produção vale para todos, até a API reiniciar, e deixa a tela como será em produção: some a faixa e o `[DEV]` do título; o login fica sem a cara de teste (sem "Login de desenvolvimento" nem o aviso do Okta); a **Administração some** (seletor Workspace/Administração, Ctrl+K e endereços `/admin` levam ao Workspace; a engrenagem continua para voltar); e o Construtor fica **só leitura**, como em produção de verdade: não cria processo, não edita rascunho, não restaura versão, não publica em homologação nem pede produção (a API responde 409, `deps.edicao_de_processo`); só aprova ou recusa o envio para produção, descarta e apaga. Dados e procedures continuam de desenvolvimento. Em `hml` e `prod` não há troca (`PUT /api/admin/modo` responde 409), e em `prod` de verdade o Construtor também é só leitura.
- Depende da infraestrutura: o banco de homologação, os servidores, os dois aplicativos no Okta e uma caixa de e-mail de teste.

O botão "Testar como usuário" cria pedidos marcados como teste. Neles as automações não rodam: o histórico registra qual procedure seria chamada e com quais parâmetros. Um pedido de teste nunca executa uma procedure de produção.

### Execução segura das automações

- **Sem execução duplicada:** cada execução tem uma chave única (protocolo + etapa + versão, e o número da passagem quando um laço passa de novo pela mesma automação), gravada em `ExecucaoAutomacao` com índice único. O worker nunca repete uma chave que terminou com sucesso. Quando a procedure aceitar, a chave também vai como parâmetro (`@chave_execucao`), para ela própria ignorar repetições.
- **Retentativa só quando faz sentido:** timeout, deadlock (erro 1205) e queda de conexão são tentados de novo. Erro de negócio lançado pela procedure (`RAISERROR`/`THROW`) vai direto para a fila de atenção da TI.
- **Tempo limite:** 60 segundos por chamada, ajustável por procedure no catálogo.
- **Consistência:** o resultado da procedure e o avanço do pedido são gravados juntos, na mesma transação do schema `bpm`.

### Concorrência

- `Instancia` e `Tarefa` têm coluna `rowversion`. Toda decisão envia a versão que a tela leu; se mudou, a API responde 409 e a tela avisa que a tarefa já foi concluída por outra pessoa.
- O worker reserva jobs com `UPDATE TOP (n) ... WITH (UPDLOCK, READPAST, ROWLOCK) OUTPUT ...`, para que mais de um worker possa rodar sem pegar o mesmo job.

### Regras e condições

Regras e condições de campo são uma árvore JSON (`campo`, `op`, `valor`, combinadas com `e`/`ou`), avaliada por um interpretador próprio com operadores fixos. Nunca se usa `eval` ou `exec`. Toda regra é validada na publicação.

### Avisos

Uma interface `Notificador` com duas implementações no MVP: e-mail por SMTP (servidor da empresa) e notificação dentro do sistema. Teams pode entrar depois sem mudar o motor.

**E-mail (09/12/2026, já no protótipo).** `infra/email.py` envia pelo SMTP quando `BPM_SMTP_SERVIDOR` está preenchido (também `BPM_SMTP_PORTA`, `_SEGURANCA` starttls/ssl/nenhuma, `_USUARIO`, `_SENHA`, `_REMETENTE`); sem servidor, o e-mail fica só registrado ("Simulado"). `BPM_EMAIL_DESVIO` manda **todo** e-mail para uma caixa de teste (usar em dev e hml), com o assunto dizendo para quem iria; `BPM_URL_SISTEMA` monta o botão "Abrir no Hardo BPM". O envio roda numa thread à parte e cada e-mail (enviado, simulado, com erro ou sem e-mail cadastrado) fica registrado; a aba Administração › E-mails saiu da tela em 13/12/2026, e o registro continua só pela API (`GET /api/admin/emails`, usado nos testes) e no log (falhas de SMTP). Quais e-mails saem (`api/emails_pedido.py`, só os principais):
- **tarefa nova** → quem deve fazer (função com várias pessoas: todas, com a dica de "Pegar para mim");
- **aprovado, reprovado ou concluído** → quem pediu, um e-mail por ação, nunca para quem decidiu;
- **cancelado** → quem pediu e quem estava com a tarefa, menos quem cancelou, com o motivo;
- **erro de automação** → quem pediu, sem o motivo técnico, com a orientação de abrir chamado;
- **envio para produção** (pedido, aprovação, recusa) → os admins.

Comentários, "pegou" e "devolveu" ficam só no sino. Pedido de teste leva `[TESTE]` no assunto. No MVP o registro vira uma tabela do schema `bpm`.

### Testes

- **Motor, regras e formulários:** testes unitários com pytest, sem banco, cobrindo todos os tipos de etapa e caminhos de regra.
- **Catálogo e repositórios:** testes de integração contra um SQL Server 2022 de desenvolvimento.
- **Ponta a ponta:** Playwright cobrindo criar processo, preencher, aprovar e executar automação.
- Nenhuma fase do plano termina com teste falhando.

### Deploy e operação

- Git com integração contínua rodando ruff (estilo), mypy (tipos), pytest e o build do frontend a cada alteração.
- No Windows Server 2022, a API (Uvicorn) e o worker rodam como serviços do Windows; o IIS faz o HTTPS, serve o frontend e repassa as chamadas para a API.
- Configuração por variáveis de ambiente; senha do banco e segredo do Okta nunca ficam no código nem no repositório.
- Logs estruturados em JSON, com o protocolo em cada linha; endpoint `/health` para monitoramento; o schema `bpm` entra no backup do banco.

## Plano de construção para o Claude Code

A construção vai em sete fases, cada uma pedida ao Claude Code como uma tarefa separada e testada antes da próxima.

**Documentação.** Este `CLAUDE.md` é a fonte única da especificação. Para quem instala e usa, há o `docs/GUIA.md` (guia completo, linkado no README); quando uma mudança afetar instalação, configuração ou uso, atualize o guia também. Ao concluir uma fase, marque-a como `✅` na lista abaixo. Quando uma decisão mudar esta especificação, edite a seção afetada aqui mesmo (o histórico fica no git).

1. **Fundação.** Estrutura do repositório (backend, frontend, banco), scripts de migração do schema `bpm`, login pelo Okta, layout base com o menu do protótipo.
   - Pronto quando: um usuário entra pelo Okta e vê o Início vazio.
   - Status no protótipo: ✅ login de desenvolvimento, layout com a marca e as duas telas iniciais do DEV, com dados em memória. A validação com banco e Okta fica para o MVP.
   - **Okta adiado (01/12/2026):** depende do time de infraestrutura. Até lá, o login de desenvolvimento é usado; o fluxo OIDC já está pronto e só precisa das variáveis `BPM_OKTA_*`.
   - ✅ Tela **Usuários** na Administração (no protótipo, em memória, com 4 pessoas fictícias de exemplo):
     - Lista quem já entrou e permite cadastrar um e-mail antes do primeiro login.
     - Marca ou desmarca quem é admin. No MVP, isso vira uma coluna em `bpm.Usuario`, sem tabela nova.
     - É admin quem está no grupo `BPM_GRUPO_DEV` **ou** marcado nessa tela.
     - Cada mudança vai para a auditoria: quem fez, para quem e quando.
     - Ninguém remove o próprio acesso, e o último admin não pode ser removido.
     - A permissão vale a partir do próximo login; remover o acesso (ou apagar o usuário) derruba na hora a sessão aberta, porque cada chamada da API confere se a pessoa continua ativa (`RepositorioUsuarios.ativo`).
2. **Catálogo de procedures.** Leitura de `sys.procedures`/`sys.parameters`, tela de habilitar procedures, execução segura com log em `ExecucaoAutomacao`.
   - Status: ✅ (10/12/2026) Administração › Fontes de dados, com SQL Server e HTTP (ver "Fase atual"); testado com conexões falsas.
   - Pronto quando: a TI habilita uma procedure real e executa um teste pela tela.
3. **Construtor de formulário.** Tipos de campo, condições, listas por procedure, preenchimento automático e pré-visualização ao vivo.
   - Pronto quando: um formulário criado na tela abre na pré-visualização igual ao que o usuário verá.
4. **Construtor de etapas e versões.** Etapas, regras, responsáveis por grupo ou procedure, prazos, verificação e publicação.
   - Pronto quando: um processo é publicado, editado e republicado sem afetar pedidos da versão anterior.
   - Status no protótipo: ✅ (02/12/2026). O critério está coberto pelo teste `test_republicar_nao_afeta_pedido_aberto`. A Fase 3 (construtor de formulário com pré-visualização) também foi feita junto.
5. **Motor de execução.** Instâncias, tarefas, avaliação de regras, fila de automações com retentativa, prazos em dias úteis e lembretes.
   - Pronto quando: um pedido de teste passa por aprovação, regra e automação até o fim sozinho.
6. **Telas do usuário.** Início com busca, preenchimento em passos com salvamento automático, tarefa, acompanhamento, comentários e anexos.
   - Pronto quando: um gerente de loja abre, acompanha e recebe o resultado sem ajuda.
7. **Relatórios e produção.** Views por processo, fila de atenção da TI, testes de carga, implantação no servidor e piloto com um processo real. Depois do piloto, os demais processos migram aos poucos, um por vez, enquanto a plataforma anterior segue rodando os que ainda não migraram.
   - Pronto quando: o piloto roda em produção por duas semanas sem intervenção manual além de falhas de automação.

## Questões em aberto

Já decidido: login pelo Okta (AD), a configurar com a infraestrutura; SQL Server 2022 Enterprise (CU27) em Windows Server 2022; procedures em `dbo` com o prefixo do processo; migração gradual, um processo por vez, começando por um piloto.

- **Tabelas existentes e novas (01/12/2026, confirmado).**
  - **Dados do negócio (já existem, não mexer):** as tabelas de cada processo e as procedures em `dbo`. Só são lidas ou gravadas pelas procedures do catálogo.
  - **Controle do fluxo (novas, no schema `bpm`):** `Usuario`, `Processo`, `ProcessoVersao`, `ProcedureCatalogo`, `Instancia`, `Tarefa`, `ExecucaoAutomacao`, `Evento`, `Comentario` e `Anexo`. Cada uma é criada na fase que a usa.
  - **Separadas da plataforma anterior:** nada é compartilhado com as tabelas de controle dela (incluindo usuários), porque ela segue rodando os processos que ainda não migraram.
- **Administração só para desenvolvedores (01/12/2026).** As telas da TI (Construtor, Fontes de dados) ficam no painel `/admin`, acessível apenas ao grupo do AD configurado em `BPM_GRUPO_DEV` (padrão `BPM-DEV`). A API bloqueia com 403 tudo em `/api/admin/*`. O DEV tem duas telas iniciais, **Processos** (`/`) e **Administração** (`/admin`, que abre em **Protocolos** desde 08/12/2026; a tela Painel saiu em 04/12/2026), trocadas por um seletor no topo do menu, que quem não é DEV não vê. O botão "Buscar…" saiu do menu lateral; a busca rápida continua no Ctrl+K. **Engrenagem (08/12/2026):** no pé do menu, no lugar do nome e das iniciais, a engrenagem "Configurações" abre só "Produção" (ou "Homologação/Admin"; só admin, só em `dev`) e "Sair"; o nome da pessoa aparece embaixo de "Configurações".
- **Acesso de usuário (02/12/2026; chamado de "Acesso" desde 03/12, antes "Função").** No código, `perfil`. **Desde 04/12/2026 há só dois acessos: usuário comum e admin** (o "gerente de loja" saiu; registros antigos com `gerente` aparecem como usuário comum).
  - Os admins definem o acesso na tela Usuários. Admin pelo grupo do AD aparece como "Admin *AD" e só é tirado pelo AD.
  - **Subfunção (04/12/2026) = as lojas a que a pessoa tem acesso**, para qualquer usuário (antes só o gerente tinha lojas). São **marcas inteiras** (ex.: Alfa, Beta, Gama nos dados de exemplo: todas as lojas da marca, inclusive as que abrirem depois) e **lojas avulsas**. Pode ficar vazia.
  - A lista de lojas com a marca vem da procedure `CAD_LISTA_LOJAS`, simulada no protótipo.
  - **Aba Subfunções (04/12/2026)** em Usuários: as lojas agrupadas por marca, com quantas pessoas têm acesso a cada uma. **Nova subfunção** cadastra uma loja só com nome e marca (uma das marcas que já existem; o código é gerado sozinho). Qualquer loja pode ser apagada, desde que ninguém a tenha como loja avulsa; apagar uma loja da procedure só a esconde no BPM, nada muda no banco da empresa. Ao passar o mouse na loja aparecem o lápis (editar nome e marca, também só no BPM; o código não muda) e a lixeira (07/12/2026). Tudo fica no BPM (`backend/app/infra/lojas.py`; no MVP, uma tabela do schema `bpm`).
  - O responsável "gerente da loja" do motor passou a ser quem tem a loja na subfunção.
  - A sessão traz `perfil`, `marcas` e `lojas`.
  - **Tela Usuários (04/12/2026):** colunas Usuário, Acesso, Funções e Subfunção (a coluna Última entrada saiu em 07/12/2026; as entradas ficam no Log de acessos). Funções e subfunção são editadas na própria linha (painel lateral), e também escolhidas ao adicionar o usuário. O filtro é por **função** (e "Sem função"). As mensagens somem sozinhas depois de alguns segundos.
  - **Apagar usuário (07/12/2026):** lixeira na linha (ao passar o mouse), com confirmação. Apaga de vez e tira de todas as funções; o histórico registra "apagou". Só para quem não aparece em nenhum pedido (como solicitante ou responsável); para os outros, "Remover acesso". Mesmas travas do remover: não a si mesmo, nem admin pelo AD, nem o último admin. Diferença: quem é apagado e entra de novo pelo login volta como usuário novo; quem tem o acesso removido não entra mais.
  - **Espelhar usuário (07/12/2026):** na linha da pessoa (ao passar o mouse), o botão de copiar abre "Espelhar outro usuário": escolhe-se de quem copiar, a tela mostra "Hoje" e "Depois de espelhar", e a pessoa fica com as mesmas funções e subfunção da outra (`POST /api/admin/usuarios/{id}/espelhar`). O acesso (Usuário comum ou Admin) não é copiado. Ao adicionar usuário, "Copiar de outro usuário" já preenche as funções e as lojas.
  - **Remover usuário (03/12/2026):** tira o acesso (o registro fica, `ativo = False`, para o histórico dos pedidos). A pessoa não entra mais (403 no login) e sai de todas as funções. Ninguém remove a si mesmo, o último admin não sai e admin pelo AD só sai pelo AD. Adicionar de novo devolve o acesso.
- **Protocolos, o suporte dos admins (04/12/2026).** Aba em Administração (`/admin/protocolos`, a primeira do menu desde 04/12/2026) para procurar qualquer pedido por protocolo, processo ou quem pediu, com o filtro "Precisam de atenção" e, desde 09/12/2026, os filtros Processo, Aberto em (hoje, 7, 30 ou 90 dias) e Tipo (produção ou teste), guardados no endereço; os pedidos de teste têm o selo "Teste". O resumo do pedido (`backend/app/api/suporte.py`, só leitura) mostra:
  - os alertas: campo do formulário inválido, etapa sem ninguém (função vazia ou pessoas sem acesso) e atraso. O erro de automação não vira alerta: aparece na situação e, com o motivo, na aba Automações;
  - onde o pedido está, com quem, desde quando e o prazo;
  - o **fluxo em imagem** (aba Fluxo, antes do Histórico; só para ver: abre com o fluxo inteiro na tela e, desde 09/12/2026, tem zoom (−, +, ver tudo), arrastar o fundo para mover e "Ampliar a área"; a rodinha continua rolando a página): o desenho BPMN da versão do pedido, com as etapas feitas em verde, a atual em índigo, a com erro em vermelho e o caminho percorrido destacado (`pages/FluxoPedido.tsx`);
  - o formulário com o valor que a pessoa vê e o valor gravado, que é o que vai para as procedures;
  - as etapas, com quem fez cada uma e quando: só as que o pedido percorreu, na ordem em que passou ("passou N vezes" nos laços), com animação (09/12/2026); o motor guarda o caminho em `Instancia.caminho`, que também pinta no desenho só as setas seguidas;
  - cada chamada de procedure com os parâmetros enviados, o retorno, o erro e a duração (o motor guarda em `Instancia.execucoes`, que no MVP é a tabela `ExecucaoAutomacao`);
  - o histórico.

  Na lista, clicar no número do protocolo copia só o número (para colar numa consulta no banco).
  As abas não mostram contagem; Formulário e Automações ficam em vermelho quando têm problema.
  A lista mostra só a etapa em que o pedido está (ou "Erro de automação", sem explicação), a última mudança e quando foi aberto; os detalhes ficam dentro do protocolo.
  Botões "Copiar resumo" (texto para colar num chamado), "Ver como o usuário vê" e "Cancelar pedido" (09/12/2026; o admin cancela qualquer pedido em andamento, com motivo). No protótipo, a automação simulada do FIN.01 falha de propósito quando o reembolso é para o próprio responsável pelo centro de custo, para demonstrar o suporte.
- **Log de acessos (04/12/2026).** Aba em Administração (`/admin/acessos`) com cada entrada, saída e tentativa barrada (acesso removido): quando, quem, como entrou (Okta ou login de desenvolvimento) e IP. No protótipo fica na memória (`backend/app/infra/acessos.py`); no MVP vira `bpm.Evento`.
- **Funções (03/12/2026).** Papéis que as pessoas exercem nos processos ("Gerência Regional", "RH"), com nome e membros (`backend/app/infra/funcoes.py`).
  - Criadas e editadas em Usuários › **Funções**; o construtor só escolhe entre as que já existem (desde 04/12/2026).
  - No desenho, cada raia do BPMN é uma **função**: as atividades dela vão para os membros (`Responsavel.tipo = "funcao"`).
  - Função em uso num processo (publicado ou rascunho) não pode ser apagada; a verificação ao publicar acusa função apagada ou sem ninguém.
  - **Função com subfunção (07/12/2026):** ao criar (ou editar) a função, pergunta-se se ela tem subfunção. Só quem tem uma função com subfunção recebe lojas: nas outras pessoas a coluna Subfunção mostra "—", e ao adicionar usuário a parte de lojas só aparece quando uma função escolhida tem subfunção. A Gerência Regional de exemplo tem subfunção.
  - **Tarefa só para quem tem a loja (07/12/2026):** numa raia cuja função tem subfunção, o painel pede a **Loja do pedido** (o campo do formulário com a loja; sugere a lista de filial/loja). A atividade vai só para os membros da função que têm essa loja (a loja avulsa ou a marca inteira). Se ninguém da função tiver a loja, ou o pedido não disser a loja, vai para a função inteira, para a tarefa nunca ficar sem dono. Grava `Responsavel.campoLoja`; a verificação ao publicar acusa campo apagado. O FIN.01 de exemplo usa a Filial.
  - **Cada botão edita só a sua parte (07/12/2026):** "Adicionar funções" (ou clicar nas funções) abre o painel só com as funções; "Adicionar lojas" (ou clicar nas lojas) só com a subfunção.
  - **Aba Funções (07/12/2026):** o cartão mostra só o nome, quantas pessoas e se tem subfunção; as pessoas aparecem ao clicar no cartão (painel lateral com o selo "Função" ao lado do nome, busca quando são muitas). No painel dá para tirar uma pessoa (ícone ao lado do nome, com confirmação) e "Adicionar pessoa"; as mudanças só são gravadas no "Salvar", que pede confirmação mostrando quem entra e quem sai ("Cancelar" descarta). Editar e apagar a função aparecem ao passar o mouse no cartão.
  - No MVP vira a tabela `bpm.Funcao` (+ membros).
- **Workspace (01/12/2026).** O espaço do usuário se chama **Workspace**, e a tela Início foi retirada. A primeira aba é **Processos** ("Olá, nome. Escolha o processo desejado"), com a busca em linguagem natural, que abre a lista de processos enquanto se digita, e todos os processos que a pessoa pode abrir, agrupados por área. Depois vêm **Pendências** (antes "Minhas tarefas", renomeada em 04/12/2026) e Acompanhar, que destaca a sigla do processo e o protocolo. No preenchimento, a última etapa se chama **Resumo**.
- **TI.01 como processo de exemplo (01/12/2026).** Solicitação de acesso a sistemas (ERP, sistema de caixa e Wi-Fi), em 2 abas curtas, em `backend/app/infra/exemplos.py`, com pessoas e filiais fictícias e procedures simuladas `TI01_*`. O formulário **não coleta senhas** de propósito, porque elas ficariam gravadas nos dados do pedido e no histórico. **O TI.01 não tem aprovação:** enviou, a automação libera os acessos e o pedido termina. Aprovação só existe nos processos que precisam dela.
- **FIN.01 como segundo exemplo (09/12/2026).** Reembolso de despesas:
  - Formulário em 2 abas: despesas (filial, tipo de reembolso; despesa avulsa com centro de custo, que preenche o responsável sozinho, e uma ou várias despesas em tabela, ou viagem com trechos em tabela); comprovantes e motivo.
  - Tem tabelas de itens, anexos e campos condicionais.
  - Etapa **Aprovação Gerência Regional** (prazo de 2 dias úteis), só para quem tem a filial do pedido. Reprovar exige motivo.
  - Depois vem a automação simulada `FIN01_REGISTRA_REEMBOLSO`.
  - **Anexos (07/12/2026):** o arquivo vai para a API ao ser escolhido (`POST /api/anexos`, só imagem ou PDF, até 10 MB) e o pedido guarda id, nome, tamanho e tipo. Na página do pedido (Pendências, Acompanhar) as imagens aparecem em miniatura e abrem ampliadas, com "Abrir em nova aba" e "Baixar"; o PDF abre numa aba nova. Só abre o arquivo quem enviou ou quem pode ver o pedido, inclusive a função que cancela pedidos do processo (`GET /api/anexos/{id}`). Anexos de antes disso só têm o nome ("Arquivo não guardado"). No protótipo os arquivos ficam na memória (e no arquivo local); no MVP, `bpm.Anexo`.
- **RH.01 como terceiro exemplo (09/12/2026).** Desligamento de colaborador, o exemplo mais completo do fluxo, com um formulário enxuto (quem sai, forma, data, motivo, vaga e documentos) e nomes e procedures fictícios (`RH01_*`). Decisões:
  - **Dois inícios:** "Informar desligamento" (Gerência de Loja) e "Informar desligamento de gerente" (Supervisão Comercial). Com mais de um início, a pessoa escolhe por onde começa e cada início só aparece para a sua função (a raia em que ele está) e para os admins.
  - **Escalonamento:** a atividade com prazo pode ter a seta **"Prazo vencido"** (`Etapa.aoVencer`): vencido o prazo, a tarefa sai de quem estava ("vencida") e o pedido segue por ela. Um job confere os prazos a cada 5 minutos; em dev, Protocolos tem o botão "Simular prazo vencido" (`POST /api/admin/protocolos/{p}/vencer-prazo`). Isso substitui o "SLA com escalonamento fica fora" só onde o processo desenhar a seta.
  - **Reprovar devolve:** a aprovação pode ter a seta **"Reprovado"** (`Etapa.aoReprovar`), que leva a outra etapa (ex.: corrigir pendências) em vez de encerrar o pedido; o e-mail diz "Pedido devolvido". Num laço, cada passagem pela mesma automação ganha a sua chave de execução.
  - **Iniciar processo** (`subprocesso`, callActivity no desenho): abre um pedido de outro processo (`processoDestino`) em nome de quem pediu, com os dados ligados em `parametros` (campo de lá ← campo daqui ou `$protocolo`/`$solicitante`/`$hoje`). Se o processo não estiver publicado, ou se já foi aberto na mesma cadeia (A abre B, que abriria A), só fica no histórico ("não aberto") e o pedido segue. Pronto para o RH.03.
  - **Campos por etapa** (`Etapa.campos`: oculto, leitura, editavel, obrigatorio; `construtor/acesso.py`): na atividade, a pessoa preenche ao concluir só os campos marcados (o resto ela vê); no início, o que alguma atividade preenche fica escondido, salvo outra escolha. Configurado no painel da atividade e do início ("Campos desta etapa").
  - Tarefa também pode ter prazo (dias úteis ou sem limite).
  - **Quem mais pode cancelar** (`Processo.funcaoCancelar`, aba Começar): a função vê e cancela qualquer pedido do processo e abre os anexos dele.
  - Data com limite (`dataMin`/`dataMax`, em dias a partir de hoje) e `$solicitante.login` como parâmetro ou filtro de lista (ex.: só as lojas de quem pede).
- **Motor no protótipo (02/12/2026).** `backend/app/motor/motor.py`, em Python puro e testado sem banco.
  - Etapas humanas viram tarefas com prazo em dias úteis.
  - Regras desviam o caminho.
  - Automações rodam **na hora**, sem fila nem worker no protótipo; a fila com retentativa entra no MVP.
  - Decisão dupla (outra aba ou outra pessoa) responde 409.
  - Só o solicitante, os responsáveis e os DEVs veem um pedido.
- **Construtor de processos (02/12/2026).** Fica em Administração › Construtor, com as abas Começar, **Fluxo** (antes "Etapas"), Formulário, **Exportar dados**, Publicar e **Versões**; ao abrir um processo, começa na aba **Começar** (08/12/2026). O campo "Palavras de busca" saiu da aba Começar (03/12/2026).
  - **Versões (03/12/2026):** lista as versões publicadas, com quem publicou e quantos pedidos cada uma tem; mostra o desenho **e o formulário** (desde 08/12/2026, só para ver) de qualquer uma e permite **restaurar** uma antiga como rascunho (só entra no ar ao publicar).
  - **Número da versão (08/12/2026):** sobe de 1 em 1 quando o **fluxo** muda (etapas, responsáveis, prazos, procedures, setas; mexer só na posição do desenho não conta) e de 0.1 em 0.1 quando só muda o resto (formulário, nomes, exportação): 5 → 5.1 → 5.2 → 6. É só a forma de mostrar (`construtor/numeracao.py`): por dentro a versão continua um inteiro sequencial, que é o que os pedidos guardam. O número é gravado ao publicar; o rascunho mostra o que vai ganhar.
  - **Apagar versão (04/12/2026):** só a versão sem nenhum pedido e nunca a única (para tirar do ar, "Apagar processo"). Se for a versão no ar, a anterior volta a valer.
  - **Publicar pede confirmação (04/12/2026):** desde 08/12/2026 em duas etapas, homologação e produção (ver "Separar produção e desenvolvimento").
  - **Apagar processo (03/12/2026):** botão vermelho no topo; só sem pedidos em andamento. Some do Workspace e do Construtor, mas os pedidos já feitos continuam consultáveis. Se o processo teve pedidos, o código fica reservado (os pedidos o citam); se nunca teve, o código fica livre para um processo novo.
  - **Fluxo (03/12/2026, substitui o React Flow):** modelador **BPMN 2.0** com `bpmn-js` (`construtor/ModeladorBpmn.tsx`), no estilo dos modeladores BPMN clássicos: paleta de formas com nome à esquerda, Pool com **raias** no centro, atalhos ao lado do elemento e propriedades à direita.
    - **A raia é a função (na tela, "Função"):** define quem faz as atividades dentro dela. Na tela só se escolhe uma **função** cadastrada, e o nome no desenho é o da função; o painel mostra os membros com o acesso de cada um (Usuário comum ou Admin). Os tipos antigos (solicitante, gerente da loja, grupo, procedure) continuam no motor, mas saíram da tela (03/12/2026).
    - A definição guarda o XML (`bpmn`) e as `raias`; `bpmnParaDefinicao.ts` converte o desenho em `etapas` e `transicoes`, que é o que o motor executa.
    - **Prazos (03/12/2026):** a **tarefa não tem prazo**. A **aprovação** tem prazo em dias úteis (padrão 2) ou **sem limite**, e aí fica com o responsável até ele decidir. As bolinhas de começo e fim se chamam "Início" e "Fim".
    - Formas: Início, Fim, Tarefa e Aprovação (userTask), Automação (serviceTask, com procedure de ação) e Decisão (gateway exclusivo, com as saídas rotuladas "Sim" e "Não").
    - **Ajustes de 04/12/2026:**
      - A **Pool saiu da paleta**: ela fica só por baixo, segurando as raias, e não pode ser apagada.
      - O **nome da raia não se digita**: a função é escolhida no painel de propriedades, entre as já cadastradas, e a raia fica com o nome dela. Não se cria função pelo construtor; elas são criadas em Usuários › Funções.
      - A ferramentinha (trocar o tipo) só oferece **Task, Service task, Send task e Receive task**, e só aparece nas atividades. Send e receive task são atividades humanas, feitas pela função da raia.
      - A lixeira da seta aparece **no meio da seta**.
      - **Ao esticar ou encolher uma raia (09/12/2026)**, o que está em cada raia anda junto com ela; as atividades não caem na raia vizinha (outra função).
      - No desenho, a **rodinha do mouse só dá zoom** (não rola o desenho nem a página); para mover, arraste o fundo. O menu da ferramentinha fecha quando a página rola.
    - Processos sem desenho ganham um gerado no backend (`construtor/bpmn.py`), com uma raia por responsável, mais "Solicitante" e "Sistema".
  - **Parâmetros de procedure:** ligados automaticamente ao campo de nome mais parecido; a TI só confere.
  - **Componentes são do processo (03/12/2026):** não há biblioteca de componentes reaproveitáveis. Quem cria o processo cria cada componente do zero, na aba Formulário, e o configura no painel "Campo".
    - O identificador não aparece na tela: é gerado a partir da pergunta e acompanha a pergunta enquanto o campo é novo.
    - **Objeto de banco de dados (07/12/2026, antes "Lista de procedure" e "Consulta")**: o painel diz **"Tipo do componente"** e **"Descrição"** (antes "Ajuda"; no código continua `ajuda`). Todo componente tem **Somente leitura**, menos o botão. Dentro do objeto:
      - **Como aparece:** Lista (a pessoa escolhe uma opção), Texto ou Número (o valor é lido sozinho; já vem marcado Somente leitura, e desmarcado a pessoa pode mudar o valor sugerido) ou **Botão** (ex.: "Validar CPF" → `TI01_VALIDA_CPF`: a pessoa aperta e os componentes ligados na saída são preenchidos).
      - **Nome digitado (08/12/2026):** o nome do objeto é digitado à mão (o banco tem objetos demais para uma lista). O construtor procura o nome nas **Fontes de dados** (o catálogo, que continua: só o que a TI liberou é usado) e, se achar, traz sozinho as colunas e os parâmetros. Senão avisa: não encontrado (confira o nome ou peça para a TI liberar), é de outro tipo (troque em "Buscar em") ou grava dados (use na Automação do fluxo).
      - **Buscar em:** Proc, View, Tabela ou Função. **View e tabela:** só o nome e a coluna que vai para o componente. **Proc e função:** o nome, a coluna e a tabela "Entrada e saída", com cada parâmetro (**IN**, recebe o valor de um componente) e cada coluna devolvida (**OUT**, preenche um componente). As linhas vêm do catálogo, mas a TI pode **trocar o tipo** (IN/OUT) e **adicionar parâmetro**; a verificação ao publicar acusa o que o objeto não recebe ou não devolve. O botão só usa proc ou função. O bloco se chama **"Configuração do objeto"**. A coluna que aparece e é gravada no próprio componente é escolhida assim: em view e tabela, na pergunta **"Qual coluna do objeto será retornada no formulário?"**; em proc e função, numa linha OUT da Entrada e saída com o componente **"Este componente"** (no código, as duas viram `lista.coluna`). O botão pode ser **"Obrigatório apertar"**: a pessoa não segue (nem envia) sem apertar, e se mudar o que ele envia precisa apertar de novo; vale apertar mesmo que não encontre nada.
      - No código: os tipos de campo `lista` (lista, texto, número) e `consulta` (botão), com `lista.objeto`, `lista.coluna`, `lista.exibicao`, `lista.parametros` (IN) e `lista.preenche` (OUT). Lista de procedure sem coluna continua usando as colunas `id` e `rotulo`.
      - Ao enviar o pedido, o servidor lê de novo o texto, o número e o botão; no texto e no número somente leitura (ou vazios) vale o valor do banco, não o do navegador.
      - **Só leitura (decidido em 07/12/2026):** o formulário só usa objetos de uso `lista` ou `consulta` do catálogo. A procedure que **grava** continua na **Automação do fluxo**, depois da aprovação; a verificação ao publicar recusa uma procedure de ação no formulário, coluna que o objeto não devolve, parâmetro sem componente e saída que volta para o próprio componente de entrada.
      - **Filtro de retorno (07/12/2026, opcional, só view e tabela):** linhas "coluna = / ≠ / contém valor", com o valor vindo de um componente ou fixo, todas juntas (E). Ex.: `VW_FUNCIONARIOS` com `filial = Filial` traz só os colaboradores da filial; enquanto o componente do filtro está vazio, a lista espera. Grava `lista.filtros`; no MVP vira `WHERE coluna = ?` com a coluna conferida no catálogo. A verificação acusa coluna que o objeto não tem, componente apagado e filtro sem valor.
      - No protótipo, views, tabelas e funções são simuladas (`VW_FUNCIONARIOS`, `VW_LOJAS_ATIVAS`, `VW_CARGOS`, `TB_TIPOS_DESPESA`, `TB_DEPARTAMENTOS`, `FN_DADOS_CENTRO_CUSTO`, `FN_ORCAMENTO_RESPONSAVEL`, em `catalogo/simulado.py`).
  - **Exportar dados (03/12/2026):** uma tabela para a transação (protocolo, processo, data, status), uma para o formulário e uma por tabela de itens (com protocolo e nº da linha como chave). Estratégia "Inserir e atualizar" ou "Só inserir (histórico)". Botões "Sugerir colunas" e "Ver o SQL". Roda a cada mudança do pedido (motor → `ao_mudar`). O FIN.01 de exemplo já vem configurado, com tabelas fictícias.
  - **Abas e blocos (04/12/2026):** na tela do construtor, o formulário é dividido em **abas** (no código, `passos`) e cada aba em **blocos** (no código, `secoes`). Cada aba é um cartão cinza e cada bloco um cartão branco dentro dela, com o rótulo "Aba N"/"Bloco N"; o botão "Adicionar bloco" é menor que o "Adicionar aba". Abas, blocos e **componentes** mudam de lugar **arrastando pela alça** (sem setas); um componente pode ir para outro bloco ou outra aba.
  - **Conferir fluxo (04/12/2026):** botão na aba Fluxo que salva e mostra só os problemas do desenho, cada um levando até o elemento.
  - **Condições do componente (04/12/2026):** seção "Condições" › "Mostrar só quando", com várias condições ligadas por **E** ou **OU** (ex.: Nome preenchido E CPF preenchido). Operadores: =, ≠, preenchido e não preenchido. Grava `{"e": [...]}` ou `{"ou": [...]}`, que o motor já avalia.
  - **Valor automático (04/12/2026):** na mesma seção, regras "se resposta X = valor, este componente recebe Y" (ex.: Cor = verde → 120 reais; Cor = azul → 100 reais), para texto, número, data e escolha única. Vale a primeira regra que bater; se nenhuma bater, o componente fica vazio. Na escolha única, com uma regra atendida só a opção dela aparece (sem regra atendida, aparecem todas). "=" em resposta de escolha múltipla quer dizer "tem essa opção marcada". Grava `valoresPorCondicao: [{se, valor}]`. Se o componente for somente leitura ou de escolha única, o servidor refaz a conta ao enviar. A verificação ao publicar acusa campo apagado, regra que depende do próprio componente e valor fora das opções.
  - **Formulário:** dois modos no topo (03/12/2026): **Montar** (estrutura e campo lado a lado) e **Pré-visualização** (largura toda, dá para preencher para testar). **Na pré-visualização também se monta (08/12/2026):** ao passar o mouse num componente aparecem o contorno, a alça (arrastar para outro lugar, inclusive outro bloco da aba; uma linha mostra onde cai) e a borda direita (arrastar muda a largura, encaixando em 1/3, 1/2, 2/3 ou inteira, com a etiqueta do tamanho). Grava no rascunho como no Montar. A pré-visualização busca as listas do rascunho pela API, mas só de procedures de lista do catálogo.
  - **Rascunho:** só é gravado quando alguém altera algo. Publicar cria uma versão nova e imutável.
  - **Verificação ao publicar:** feita em `backend/app/construtor/validacao.py`.
- **Telas do Workspace (02/12/2026).**
  - **Pendências** (antes "Minhas tarefas"): atrasadas primeiro, com o contador no menu.
  - **Página do pedido:** etapas, histórico com comentários, dados lidos e o painel de decisão quando a etapa está com a pessoa.
  - **Decidir só em Pendências (07/12/2026):** aberto pelas Pendências (`/tarefas/{protocolo}`, também pelo sino quando chega tarefa nova), o pedido mostra primeiro os **dados**, depois as **etapas**, o bloco de **aprovar/reprovar** e o histórico. Aberto por Acompanhar e pelos outros caminhos (`/pedidos/{protocolo}`), é só para ver: não tem aprovar nem reprovar; se a etapa estiver com a pessoa, aparece "está com você" com o botão "Abrir em Pendências".
  - **Pegar para mim (08/12/2026):** quando a tarefa cai para mais de uma pessoa (função com várias pessoas), todas a veem em Pendências com o selo "Da função" e o botão **"Pegar para mim"** (no cartão e na página do pedido). Só quem pegou decide: sem pegar, aprovar e reprovar não aparecem (a API responde 422).
    - As outras pessoas continuam vendo o pedido, em Pendências › "Com outras pessoas da função", com "Fulano pegou em…". Ele não conta no número do menu, e elas não podem pegar, decidir nem devolver (409 "Fulano já pegou esta tarefa.").
    - **Devolver para a função** (abandonar): quem pegou devolve, com confirmação. A tarefa volta para todos, e os outros recebem um aviso no sino ("Tarefa disponível").
    - **Admin libera:** na página do pedido, um DEV vê "Fulano pegou…" com o botão "Liberar para a função" (ex.: a pessoa saiu de férias); quem estava com ela é avisado.
    - Pegar e devolver entram no histórico. Nas etapas e na situação aparece só quem pegou ("Bruno Costa (pegou)").
    - Tarefa de uma pessoa só não precisa pegar. No motor: `Tarefa.pegada_por`/`pegada_em`, `Motor.pegar` e `Motor.devolver`. Rotas `POST /api/tarefas/{id}/pegar` e `/devolver`, com a versão lida (no MVP, colunas de `bpm.Tarefa`).
  - **Voltar no Preencher (09/12/2026):** a barra de baixo sempre tem "Voltar": volta uma aba; na primeira, volta à escolha do início (processo com mais de um) ou a Workspace › Processos. O rascunho continua salvo.
  - **Acompanhar:** os pedidos da pessoa com barra de progresso, com filtro Todos / Em andamento / Encerrados.
  - **Visual novo (04/12/2026):** Processos, Preencher, Pendências, Acompanhar e a página do pedido já usam os componentes novos (peças comuns em `pages/visual.tsx`).
  - **Cancelar pedido (04/12/2026):** só o solicitante (ou um DEV), enquanto o pedido está em andamento ou com erro na automação. O motivo é obrigatório. As tarefas abertas saem das Pendências de quem estava com elas, e o pedido fica "Cancelada". Não dá para desfazer.
  - **Erro de automação (04/12/2026):** o pedido **se encerra sozinho** e não pode mais ser cancelado. Na página do pedido aparece só "Erro de automação · pedido encerrado sozinho", para todos, sem o motivo técnico; no histórico, "Erro no sistema". Quem pediu recebe um aviso no sino. O motivo fica só em Administração › Protocolos, na aba Automações.
  - **Avisos dentro do sistema (04/12/2026):** um sino no menu (`components/SinoAvisos.tsx`). Avisa quando chega uma tarefa nova e quando um pedido em que a pessoa estava é cancelado, com um aviso flutuante e o botão "Abrir". **Desde 08/12/2026** também chega no sino cada mensagem nova do **histórico** dos pedidos em que a pessoa está (quem pediu e quem teve tarefa): comentários, aprovações, reprovações, pegou, automação e conclusão; quem fez a ação não é avisado, e o que já tem aviso próprio (tarefa nova, cancelado, erro) não se repete. O botão **Limpar** apaga os avisos da pessoa (`DELETE /api/avisos`). No protótipo a tela consulta a cada 15 segundos e os avisos ficam na memória (`backend/app/infra/avisos.py`). No MVP viram uma tabela do schema `bpm`, que é a implementação "dentro do sistema" do `Notificador`.
- **Frontend profissional (02/12/2026).** A pilha visual passa a ser:
  - **Tailwind CSS v4** e **componentes no padrão shadcn/ui sobre Radix UI**, escritos à mão em `frontend/src/components/ui/`, porque o instalador do shadcn trava pedindo respostas no terminal;
  - **Motion** para as animações, **Lucide** para os ícones, **cmdk** para a busca e **sonner** para os avisos.
  - **Tema:** fica em `src/index.css`, com as variáveis do shadcn.
  - **Camadas do CSS:** o CSS antigo é importado na camada `legado`, que fica abaixo dos utilitários do Tailwind (`@layer theme, base, legado, components, utilities`). Não importar CSS solto em `main.tsx`: CSS fora de camada passa por cima dos componentes novos.
  - **Layout novo:**
    - menu lateral com ícones, que recolhe e guarda a escolha no navegador;
    - destaque do item ativo animado;
    - menu do usuário com as iniciais;
    - busca rápida com **Ctrl+K**;
    - transição entre telas;
    - barra de navegação embaixo no celular.
  - **Efeitos ao passar o mouse** em cartões, linhas, botões e campos. Usar bastante.
  - **Migração aos poucos:** as telas passam do CSS antigo (`styles.css` + `hover.css`) para os componentes novos uma por vez. **Usuários** foi a primeira; desde 04/12/2026 o Workspace, o Login e o Construtor também estão no visual novo. No editor de formulário, as peças antigas (`campo`, `opcao`, `grupo-campos`…) ganharam a aparência nova por CSS, restrito a `.construtor` no fim do `styles.css`.
- **Visual neutro (03/12/2026).** O Hardo BPM é genérico e pode ser usado por qualquer empresa, então **não segue o visual de nenhuma marca**:
  - Nome: **"Hardo BPM"** (09/12/2026; antes "BPM2" e "Processos"), com o ícone da Hardo (`components/Marca.tsx`, `public/icone.svg`; os arquivos originais do logo ficam em `hardo-logo/`).
  - Estilo **claro e minimalista** (referência: Linear, Notion): fundo branco e cinza (zinc), **acento índigo** `#4f46e5`, fonte **Inter**, cantos arredondados por igual (`rounded-lg` e `rounded-xl`).
  - Filtros e seletores em "pílula" branca sobre trilho cinza.
- **Produto novo, não cópia de plataforma legada (03/12/2026).** O que mais se usa num BPM são **usuários, funções e processos**.
  - O novo BPM não reproduz o modelo nem a complexidade das plataformas legadas. A prioridade é a **simplicidade para quem usa no dia a dia** (ex.: as equipes das lojas).
  - **SLA com lembrete e escalonamento ao gestor fica fora:** não é usado.
  - Funcionalidades de plataformas legadas só entram se resolverem um problema real de quem usa.

- [ ] Escolher o processo real que será o piloto da fase 7.
- [ ] Definir com o jurídico por quanto tempo guardar pedidos e anexos (pode ficar para depois do MVP).
- [ ] Decidir o destino das cópias de procedures (`_BKP`, `_TESTE`, `_dev`, nomes de pessoas) e de prefixos quase iguais (ex.: `FINO5_` e `FIN05_`).

* [ ] Existe um banco de homologação (cópia de produção) ou é preciso criar?
* [ ] Qual servidor de e-mail (SMTP) o sistema deve usar para os avisos? (o envio já está pronto; falta só preencher as variáveis `BPM_SMTP_*`)
* [x] Onde ficará o repositório e a integração contínua? GitHub, com GitHub Actions.

## Como rodar em desenvolvimento

- **Backend** (`backend/`): `uv sync`, copiar `.env.example` para `.env` (em dev, `BPM_AMBIENTE=dev`) e `uv run uvicorn app.main:app --reload --port 8000`. Os dados de dev ficam em `backend/dados/hardo.db` (fora do git); apagar a pasta volta aos exemplos.
- **Frontend** (`frontend/`): `npm install` e `npm run dev` (porta 5173, com proxy de `/api`, `/auth` e `/health` para a API).
- **Verificações** (as mesmas da CI): `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app tests`, `uv run pytest` e `npm run build`.
- Com `BPM_AMBIENTE=dev`, a tela de login mostra um login simulado (só o login; o nome é deduzido dele), que fica desligado em homologação e produção. Os logins em `BPM_DEV_LOGIN_ADMINS` (padrão `admin`) entram como DEV. Fora de `dev`, a API não sobe sem `BPM_SESSION_SECRET` e sem algum login (senha ou OIDC).
- Dado novo a guardar: um atributo no `_PERSISTIR` do repositório (o armazém cuida do resto). Campo novo numa dataclass guardada precisa de valor padrão (registros antigos não o têm).
