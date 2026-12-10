export class NaoAutenticado extends Error {}

async function requisicao<T>(caminho: string, init?: RequestInit): Promise<T> {
  const r = await fetch(caminho, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (r.status === 401) throw new NaoAutenticado();
  if (!r.ok) {
    const corpo = await r.json().catch(() => ({}));
    if (corpo.detail?.campos) throw new ErrosDeCampo(corpo.detail.campos);
    if (corpo.detail?.mensagem) throw new ErroComLocal(corpo.detail.mensagem, corpo.detail.onde ?? null, corpo.detail.item ?? null);
    const detalhe = Array.isArray(corpo.detail) ? "Confira os dados informados." : corpo.detail;
    throw new Error(detalhe ?? `Erro ${r.status}`);
  }
  return r.json() as Promise<T>;
}

/** Arquivo anexado: o pedido guarda só isto; o arquivo fica na API (id = null: anexo antigo, só o nome). */
export interface AnexoPedido {
  id: string | null;
  nome: string;
  tamanho: number;
  tipo?: string;
}

/** Endereço para abrir o arquivo de um anexo. */
export const enderecoAnexo = (id: string) => `/api/anexos/${encodeURIComponent(id)}`;

/** Envia o arquivo para a API (corpo = o arquivo) e devolve o que o pedido guarda. */
export async function enviarAnexo(arquivo: File): Promise<AnexoPedido> {
  const r = await fetch(`/api/anexos?nome=${encodeURIComponent(arquivo.name)}`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": arquivo.type || "application/octet-stream" },
    body: arquivo,
  });
  if (r.status === 401) throw new NaoAutenticado();
  if (!r.ok) {
    const corpo = await r.json().catch(() => ({}));
    throw new Error(typeof corpo.detail === "string" ? corpo.detail : `Não deu para enviar ${arquivo.name}.`);
  }
  return r.json() as Promise<AnexoPedido>;
}

/** Requisição sem resposta (204), com a mesma tradução de erros. */
async function semCorpo(caminho: string, method: string): Promise<void> {
  const r = await fetch(caminho, { method, credentials: "same-origin" });
  if (r.status === 401) throw new NaoAutenticado();
  if (!r.ok) {
    const corpo = await r.json().catch(() => ({}));
    throw new Error(typeof corpo.detail === "string" ? corpo.detail : `Erro ${r.status}`);
  }
}

export interface Usuario {
  id: number;
  login: string;
  nome: string;
  email: string | null;
  grupos: string[];
  eh_dev: boolean;
  perfil: "usuario" | "gerente" | "admin";
  lojas: string[];
  /** Entra com senha do sistema (pode trocá-la). */
  tem_senha?: boolean;
  /** Senha provisória: a tela pede uma nova antes de seguir. */
  trocar_senha?: boolean;
}

export type Ambiente = "dev" | "hml" | "prod";

export interface ConfigLogin {
  /** Login com e-mail e senha do próprio sistema. */
  senha: boolean;
  /** Login corporativo (OIDC) configurado, com o texto do botão. */
  oidc: boolean;
  oidc_nome: string;
  dev_login: boolean;
  /** Instalação nova, sem nenhum admin: a tela cria o primeiro. */
  precisa_instalar: boolean;
  ambiente: Ambiente;
  /** Só em desenvolvimento: o admin pode ver o sistema como em produção. */
  pode_trocar_modo?: boolean;
}

export type UsoFonte = "lista" | "consulta" | "acao" | "responsavel";

/** Algo que os processos podem ler ou executar (Administração › Fontes de dados). */
export interface Fonte {
  nome: string;
  origem: "sql" | "http" | "exemplo";
  tipo: UsoFonte;
  objeto: string;
  descricao: string;
  parametros: string[];
  colunas: string[];
  habilitado: boolean;
  em_uso: string[];
  /** Banco: de qual conexão ("" = a principal, da variável BPM_INTEGRACAO_SQL). */
  conexao: string;
  metodo: string;
  url: string;
  cabecalhos: Record<string, string>;
  caminho_resposta: string;
  atualizado_por: string | null;
}

export type TipoBanco = "postgresql" | "mysql" | "mssql" | "oracle" | "sqlite";

/** Um banco de dados da empresa (a senha nunca volta da API: vem mascarada). */
export interface ConexaoBanco {
  nome: string;
  tipo: TipoBanco;
  tipo_nome: string;
  servidor: string;
  porta: number | null;
  banco: string;
  usuario: string;
  senha: string;
  opcoes: Record<string, string>;
  principal: boolean;
  objetos: number;
}

export interface Fontes {
  conexoes: ConexaoBanco[];
  tipos_banco: { id: TipoBanco; nome: string; porta: number | null }[];
  objetos: Fonte[];
}

export interface ObjetoDescoberto {
  nome: string;
  objeto: string;
  parametros: string[];
  colunas: string[];
  liberado: boolean;
}

export interface FonteHttpEntrada {
  nome: string;
  tipo: UsoFonte;
  descricao: string;
  metodo: "GET" | "POST" | "PUT";
  url: string;
  cabecalhos: Record<string, string>;
  parametros: string[];
  colunas: string[];
  caminho_resposta: string;
}

/** O que a importação de um processo vai fazer (nada é gravado ainda). */
export interface PreviaImportacao {
  codigo: string;
  nome: string;
  area: string;
  ambiente_origem: string;
  versao_origem: number;
  exportado_em: string;
  exportado_por: string;
  novo: boolean;
  versao_no_ar: number | null;
  versao_rascunho: number;
  substitui_rascunho: boolean;
  funcoes_faltando: string[];
  objetos_faltando: string[];
  tabelas_exportacao: string[];
  problemas: ProblemaVerificacao[];
}

export interface AreaAdmin {
  id: string;
  titulo: string;
  descricao: string;
  fase: number;
  disponivel: boolean;
}

export interface UsuarioAdmin {
  id: number;
  login: string;
  nome: string;
  email: string | null;
  perfil: Perfil;
  perfil_marcado: Perfil;
  admin_pelo_grupo: boolean;
  marcas: string[];
  lojas: string[];
  total_lojas: number;
  funcoes: string[];
  cadastrado_por: string | null;
  criado_em: string;
  ultimo_login_em: string | null;
  tem_senha?: boolean;
  trocar_senha?: boolean;
}

/** Acesso ao sistema. "gerente" só aparece em registros antigos do histórico. */
export type Perfil = "usuario" | "admin" | "gerente";

export interface AcessoLog {
  em: string;
  login: string;
  nome: string;
  resultado: "entrou" | "saiu" | "barrado";
  origem: string;
  ip: string | null;
}

export interface EmailEnviado {
  id: number;
  em: string;
  para: { nome: string; email: string | null }[];
  assunto: string;
  texto: string;
  protocolo: string | null;
  link: string | null;
  situacao: "simulado" | "enviando" | "enviado" | "erro" | "sem_destinatario";
  erro: string | null;
  desviado_para: string | null;
}

export interface EmailsAdmin {
  config: { smtp: boolean; servidor: string | null; remetente: string; desvio: string | null };
  emails: EmailEnviado[];
}

export interface EventoUsuario {
  em: string;
  por: string;
  alvo: string;
  acao: "cadastrou" | "mudou_perfil" | "mudou_subfuncao" | "definiu_senha" | "removeu" | "apagou";
  perfil: Perfil;
  marcas: string[];
  lojas: string[];
}

export interface Funcao {
  id: string;
  nome: string;
  membros: string[];
  /** Quem tem a função também tem subfunção (as lojas em que atua). */
  tem_subfuncao: boolean;
  criada_por: string | null;
  criada_em: string;
}

export interface VersaoProcesso {
  versao: number;
  rotulo: string;
  publicada_em: string | null;
  publicada_por: string | null;
  atual: boolean;
  pedidos: number;
  pedidos_em_andamento: number;
}

export interface Loja {
  id: string;
  nome: string;
  marca: string;
  origem?: "sistema" | "bpm";
  criada_por?: string | null;
}

export interface ProcessoResumo {
  codigo: string;
  nome: string;
  area: string;
  descricao: string;
  /** Só para admins: número da versão em homologação (em teste), quando há uma. */
  homologacao?: string | null;
  /** Número da versão que está no ar (produção); null se nunca foi publicado. */
  producao?: string | null;
}

export type TipoCampo =
  | "texto" | "texto_longo" | "numero" | "data" | "escolha_unica" | "escolha_multipla"
  | "lista" | "anexo" | "tabela" | "informativo" | "consulta";

export type Condicao =
  | { campo: string; op: string; valor?: unknown }
  | { e: Condicao[] }
  | { ou: Condicao[] }
  | { nao: Condicao };

/** De onde o "Objeto de banco de dados" lê (só leitura). */
export type TipoObjeto = "proc" | "view" | "tabela" | "funcao";
/** Como o objeto aparece no formulário (o botão é o tipo "consulta"). */
export type Exibicao = "lista" | "texto" | "numero";

export interface FonteLista {
  objeto?: TipoObjeto;
  /** Nome do objeto: procedure, view, tabela ou função. */
  procedure: string;
  /** Coluna que vai para o próprio componente (vazia na lista de procedure = id e rotulo). */
  coluna?: string | null;
  exibicao?: Exibicao;
  /** IN: parâmetro → campo cujo valor é enviado. */
  parametros: Record<string, string>;
  /** OUT: coluna devolvida → campo que ela preenche. */
  preenche: Record<string, string>;
  /** View e tabela: só as linhas em que a coluna bate com um componente (campo) ou valor fixo. */
  filtros?: { coluna: string; op?: "=" | "!=" | "contem"; campo?: string | null; valor?: string | null }[];
}

export interface Campo {
  id: string;
  tipo: TipoCampo;
  rotulo: string;
  ajuda: string | null;
  obrigatorio: boolean;
  somenteLeitura: boolean;
  padrao: unknown;
  opcoes: { valor: string; rotulo: string }[];
  lista: FonteLista | null;
  mostrarQuando: Condicao | null;
  /** Valor que depende de outra resposta (ex.: Cor = verde → 120 reais); vale a primeira regra que bater. */
  valoresPorCondicao?: { se: Condicao; valor: unknown }[];
  largura: number;
  texto: string | null;
  colunas: Campo[];
  /** Texto curto com formato: 0 = número, A = letra, * = os dois (ex.: CPF "000.000.000-00"). */
  mascara?: string | null;
  /** Data: limites em dias a partir de hoje (0 = hoje, 1 = amanhã, 30 = daqui a 30 dias). */
  dataMin?: number | null;
  dataMax?: number | null;
}

export interface Passo {
  titulo: string;
  secoes: { titulo: string | null; campos: Campo[] }[];
}

export type TipoEtapa =
  | "inicio" | "aprovacao" | "tarefa" | "regra" | "automacao" | "aviso" | "subprocesso" | "fim";

/** O que a etapa faz com um campo: esconde, mostra só para ver, deixa preencher ou exige. */
export type AcessoCampo = "oculto" | "leitura" | "editavel" | "obrigatorio";

export interface Etapa {
  id: string;
  tipo: TipoEtapa;
  titulo: string;
  responsavel: Responsavel | null;
  prazoDiasUteis: number | null;
  procedure: string | null;
  parametros: Record<string, string>;
  se: Condicao | null;
  entao: string | null;
  senao: string | null;
  posicao: { x: number; y: number } | null;
  /** Campos por etapa: no início, o que não está aqui segue o formulário; nas atividades, fica só para ver. */
  campos?: Record<string, AcessoCampo>;
  /** Vencido o prazo, o pedido segue para esta etapa (a tarefa sai de quem estava). */
  aoVencer?: string | null;
  /** Aprovação: reprovar vai para esta etapa em vez de encerrar o pedido. */
  aoReprovar?: string | null;
  /** Iniciar processo: código do processo aberto (os campos vão em `parametros`: campo de lá → dado daqui). */
  processoDestino?: string | null;
}

export type TipoResponsavel = "funcao" | "solicitante" | "gerente_loja" | "usuarios" | "procedure" | "grupo";

export interface Responsavel {
  descricao: string;
  tipo?: TipoResponsavel | null;
  procedure?: string | null;
  parametros?: Record<string, string>;
  grupo?: string | null;
  usuarios?: string[];
  campoLoja?: string | null;
  funcao?: string | null;
}

export interface Raia {
  id: string;
  nome: string;
  responsavel: Responsavel | null;
}

export interface Processo extends ProcessoResumo {
  versao: number;
  palavrasBusca: string[];
  formulario: { passos: Passo[] };
  etapas: Etapa[];
  transicoes: [string, string][];
  bpmn: string | null;
  raias: Raia[];
  exportacao: Exportacao;
  /** Função que pode cancelar qualquer pedido (o cancelamento forçado). */
  funcaoCancelar?: string | null;
  /** Os inícios que a pessoa pode usar (só na tela de preencher). */
  inicios?: { id: string; titulo: string; quem: string | null }[];
}

/** Destino de uma tabela: chave = id do campo ou dado do sistema ($protocolo, $linha…). */
export interface TabelaExportacao {
  tabela: string;
  colunas: Record<string, string>;
}

export interface Exportacao {
  habilitada: boolean;
  estrategia: "insert_update" | "multiplos_inserts";
  transacao: TabelaExportacao;
  formulario: TabelaExportacao;
  itens: Record<string, TabelaExportacao>;
}

export interface RespostaConsulta {
  encontrado: boolean;
  valores: Record<string, unknown>;
}

export interface ProblemaVerificacao {
  onde: "formulario" | "etapas" | "exportacao" | "geral";
  item: string | null;
  mensagem: string;
}

export interface RascunhoConstrutor {
  processo: Processo;
  problemas: ProblemaVerificacao[];
  /** Há alterações ainda não publicadas em homologação. */
  tem_rascunho?: boolean;
  versao_publicada: number | null;
  /** Números que a pessoa vê (5, 5.1…): o da versão no ar e o que o rascunho vai ganhar. */
  rotulo_publicada: string | null;
  rotulo_rascunho: string;
}

export interface ProcessoNoConstrutor {
  codigo: string;
  nome: string;
  area: string;
  versao_publicada: number | null;
  rotulo_publicada: string | null;
  publicado_em: string | null;
  publicado_por: string | null;
  tem_rascunho: boolean;
  rotulo_homologacao?: string | null;
  aguardando_aprovacao?: boolean;
}

export interface EmailSimulado {
  para: string[];
  assunto: string;
  texto: string;
  em: string;
}

export interface EnvioProducao {
  versao: number;
  rotulo: string;
  pedido_por: string;
  pedido_em: string;
  mudancas: string[];
  status: "aguardando" | "aprovado" | "recusado" | "cancelado";
  decidido_por: string | null;
  decidido_em: string | null;
  motivo: string;
  emails: EmailSimulado[];
}

/** Homologação e envio para produção (2 admins: quem pede + 1). */
export interface PublicacaoProcesso {
  homologacao: number | null;
  rotulo_homologacao: string | null;
  homologado_em: string | null;
  homologado_por: string | null;
  testes: number;
  mudancas: string[];
  envio: EnvioProducao | null;
  envios: EnvioProducao[];
  nomes: Record<string, string>;
  voce: string;
}

export interface ProcedureCatalogo {
  nome: string;
  tipo: "lista" | "consulta" | "acao" | "responsavel";
  descricao: string;
  parametros: string[];
  colunas?: string[];
  objeto?: TipoObjeto;
}

export interface OpcaoLista {
  valor: string;
  rotulo: string;
  extras: Record<string, unknown>;
}

export interface SolicitacaoCriada {
  protocolo: string;
}

export type StatusPedido = "em_andamento" | "concluida" | "reprovada" | "erro_automacao" | "cancelada";

export interface Aviso {
  id: number;
  tipo: "tarefa" | "cancelado";
  titulo: string;
  texto: string;
  protocolo: string;
  em: string;
  lido: boolean;
}

export interface TarefaResumo {
  /** Pedido de teste da versão em homologação. */
  teste?: boolean;
  id: number;
  titulo: string;
  protocolo: string;
  processo: string;
  nome_processo: string;
  solicitante: string;
  criada_em: string;
  prazo: string | null;
  atrasada: boolean;
  vence_hoje: boolean;
  versao: number;
  /** Cai para várias pessoas da função: alguém precisa pegar para si antes de decidir. */
  compartilhada: boolean;
  pegada_por: string | null;
  pegada_por_mim: boolean;
  pegada_em: string | null;
}

/** A tarefa aberta do pedido, como a pessoa a vê. */
export interface TarefaAberta {
  id: number;
  titulo: string;
  tipo: string;
  versao: number;
  compartilhada: boolean;
  pegada_por: string | null;
  pegada_por_mim: boolean;
  pegada_em: string | null;
  /** Campos que a pessoa preenche nesta etapa (vazio = só decidir) e os dados do pedido. */
  formulario?: { passos: Passo[] } | null;
  valores?: Record<string, unknown>;
  prazo?: string | null;
}

export interface PedidoResumo {
  teste?: boolean;
  protocolo: string;
  processo: string;
  nome_processo: string;
  status: StatusPedido;
  situacao: string;
  criada_em: string;
  etapas_total: number;
  etapas_feitas: number;
}

export interface EtapaLinha {
  id: string;
  titulo: string;
  tipo: string;
  estado: "feito" | "atual" | "pendente" | "cancelado" | "erro";
  responsavel: string | null;
  prazo: string | null;
  concluida_por: string | null;
  concluida_em: string | null;
}

export interface EventoPedido {
  em: string;
  tipo: string;
  titulo: string;
  detalhe: string | null;
  usuario: string | null;
}

export interface Pedido {
  teste?: boolean;
  protocolo: string;
  processo: string;
  nome_processo: string;
  status: StatusPedido;
  situacao: string;
  solicitante: string;
  criada_em: string;
  concluida_em: string | null;
  etapas: EtapaLinha[];
  eventos: EventoPedido[];
  dados: { titulo: string; campos: { rotulo: string; valor: string; linhas: Record<string, string>[] | null; anexos: AnexoPedido[] | null }[] }[];
  minha_tarefa: TarefaAberta | null;
  pode_cancelar: boolean;
  /** Admin: a tarefa está pegada por outra pessoa e pode ser liberada para a função. */
  liberar: TarefaAberta | null;
}

// ---------- protocolos (suporte dos admins) ----------

export type FiltroProtocolo = "todos" | "abertos" | "atencao" | "encerrados";

export interface ProtocoloResumo {
  protocolo: string;
  processo: string;
  nome_processo: string;
  versao: number;
  solicitante: string;
  status: StatusPedido;
  situacao: string;
  etapa_atual: string | null;
  com_quem: string | null;
  prazo: string | null;
  atrasado: boolean;
  criada_em: string;
  atualizado_em: string;
  alertas: number;
  /** Aberto na versão em homologação. */
  teste?: boolean;
}

export interface AlertaSuporte {
  nivel: "erro" | "atencao" | "info";
  titulo: string;
  detalhe: string | null;
}

export interface Suporte {
  pedido: Pedido;
  versao: number;
  rotulo_versao: string;
  versao_atual: number | null;
  solicitante_login: string;
  atualizado_em: string;
  atual: {
    titulo: string;
    tipo: string;
    responsaveis: { login: string; nome: string; ativo: boolean }[];
    responsavel_descricao: string | null;
    desde: string;
    prazo: string | null;
    atrasado: boolean;
    dias_parado: number;
  } | null;
  alertas: AlertaSuporte[];
  campos: {
    passo: string;
    id: string;
    rotulo: string;
    tipo: string;
    obrigatorio: boolean;
    visivel: boolean;
    valor: string;
    bruto: string | null;
    erro: string | null;
  }[];
  tarefas: {
    id: number;
    titulo: string;
    status: string;
    responsaveis: string[];
    responsavel_descricao: string;
    criada_em: string;
    prazo: string | null;
    decisao: string | null;
    observacao: string | null;
    concluida_por: string | null;
    concluida_em: string | null;
  }[];
  execucoes: {
    em: string;
    etapa: string;
    procedure: string;
    parametros: Record<string, string>;
    sucesso: boolean;
    resultado: string | null;
    erro: string | null;
    duracao_ms: number;
  }[];
  bpmn: string;
  estados: Record<string, string>;
  caminho: [string, string][] | null;
}

/** Erro 422 da API com mensagens por campo. */
/** Erro que diz onde está o problema, para a tela levar a pessoa até lá. */
export class ErroComLocal extends Error {
  constructor(mensagem: string, public onde: string | null, public item: string | null) {
    super(mensagem);
  }
}

export class ErrosDeCampo extends Error {
  constructor(public campos: Record<string, string>) {
    super("Confira os campos destacados.");
  }
}

export const api = {
  me: () => requisicao<Usuario>("/api/me"),
  configLogin: () => requisicao<ConfigLogin>("/auth/config"),
  trocarModo: (modo: "dev" | "prod") =>
    requisicao<{ modo: string }>("/api/admin/modo", { method: "PUT", body: JSON.stringify({ modo }) }),
  devLogin: (login: string) =>
    requisicao<Usuario>("/auth/dev-login", {
      method: "POST",
      body: JSON.stringify({ login }),
    }),
  logout: () => requisicao<{ ok: boolean }>("/auth/logout", { method: "POST" }),
  loginSenha: async (usuario: string, senha: string) => {
    try {
      return await requisicao<Usuario>("/auth/login", { method: "POST", body: JSON.stringify({ usuario, senha }) });
    } catch (e) {
      if (e instanceof NaoAutenticado) throw new Error("Usuário ou senha incorretos.");
      throw e;
    }
  },
  instalar: (codigo: string, nome: string, email: string, senha: string) =>
    requisicao<Usuario>("/auth/instalacao", { method: "POST", body: JSON.stringify({ codigo, nome, email, senha }) }),
  trocarSenha: (atual: string, nova: string) =>
    requisicao<Usuario>("/auth/senha", { method: "POST", body: JSON.stringify({ atual, nova }) }),
  definirSenhaProvisoria: (id: number, senha: string) =>
    requisicao<UsuarioAdmin>(`/api/admin/usuarios/${id}/senha`, { method: "POST", body: JSON.stringify({ senha }) }),
  fontes: () => requisicao<Fontes>("/api/admin/fontes"),
  descobrirSql: (conexao: string) =>
    requisicao<ObjetoDescoberto[]>(`/api/admin/fontes/sql/descobrir?conexao=${encodeURIComponent(conexao)}`),
  liberarSql: (conexao: string, nome: string, tipo: UsoFonte, descricao: string) =>
    requisicao<Fonte>("/api/admin/fontes/sql", { method: "POST", body: JSON.stringify({ conexao, nome, tipo, descricao }) }),
  gravarConexao: (c: Omit<ConexaoBanco, "tipo_nome" | "principal" | "objetos">) =>
    requisicao<ConexaoBanco>("/api/admin/fontes/conexoes", { method: "PUT", body: JSON.stringify(c) }),
  testarConexao: (conexao: string) =>
    requisicao<{ resultado: string }>(`/api/admin/fontes/conexoes/testar?conexao=${encodeURIComponent(conexao)}`, { method: "POST" }),
  removerConexao: async (nome: string) => {
    const r = await fetch(`/api/admin/fontes/conexoes/${encodeURIComponent(nome)}`, { method: "DELETE", credentials: "same-origin" });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `Erro ${r.status}`);
  },
  atualizarSql: (nome: string) =>
    requisicao<Fonte>(`/api/admin/fontes/sql/${encodeURIComponent(nome)}/atualizar`, { method: "POST" }),
  gravarHttp: (dados: FonteHttpEntrada) =>
    requisicao<Fonte>("/api/admin/fontes/http", { method: "PUT", body: JSON.stringify(dados) }),
  mudarFonte: (nome: string, dados: { habilitado?: boolean; tipo?: UsoFonte; descricao?: string }) =>
    requisicao<Fonte>(`/api/admin/fontes/${encodeURIComponent(nome)}`, { method: "PATCH", body: JSON.stringify(dados) }),
  removerFonte: async (nome: string) => {
    const r = await fetch(`/api/admin/fontes/${encodeURIComponent(nome)}`, { method: "DELETE", credentials: "same-origin" });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `Erro ${r.status}`);
  },
  testarFonte: (nome: string, parametros: Record<string, string>) =>
    requisicao<{ linhas: Record<string, unknown>[]; total: number }>(
      `/api/admin/fontes/${encodeURIComponent(nome)}/testar`,
      { method: "POST", body: JSON.stringify({ parametros }) },
    ),
  processos: (q = "") =>
    requisicao<ProcessoResumo[]>(`/api/processos?q=${encodeURIComponent(q)}`),
  processo: (codigo: string, inicio?: string) =>
    requisicao<Processo>(
      `/api/processos/${encodeURIComponent(codigo)}` + (inicio ? `?inicio=${encodeURIComponent(inicio)}` : ""),
    ),
  consulta: (codigo: string, campo: string, valores: Record<string, string>) =>
    requisicao<RespostaConsulta>(
      `/api/processos/${encodeURIComponent(codigo)}/campos/${campo}/consulta?` + new URLSearchParams(valores).toString(),
    ),
  opcoes: (codigo: string, campo: string, valores: Record<string, string>, coluna?: string) =>
    requisicao<OpcaoLista[]>(
      `/api/processos/${encodeURIComponent(codigo)}/campos/${campo}/opcoes?` +
        new URLSearchParams(coluna ? { ...valores, coluna } : valores).toString(),
    ),
  enviar: (codigo: string, respostas: Record<string, unknown>, inicio?: string) =>
    requisicao<SolicitacaoCriada>(`/api/processos/${encodeURIComponent(codigo)}/solicitacoes`, {
      method: "POST",
      body: JSON.stringify({ respostas, inicio: inicio ?? null }),
    }),
  minhasTarefas: () => requisicao<TarefaResumo[]>("/api/tarefas/minhas"),
  decidir: (tarefa: number, decisao: string, observacao: string, versao: number, dados: Record<string, unknown> = {}) =>
    requisicao<Pedido>(`/api/tarefas/${tarefa}/decisao`, {
      method: "POST",
      body: JSON.stringify({ decisao, observacao, versao, dados }),
    }),
  pegarTarefa: (tarefa: number, versao: number) =>
    requisicao<Pedido>(`/api/tarefas/${tarefa}/pegar`, { method: "POST", body: JSON.stringify({ versao }) }),
  devolverTarefa: (tarefa: number, versao: number) =>
    requisicao<Pedido>(`/api/tarefas/${tarefa}/devolver`, { method: "POST", body: JSON.stringify({ versao }) }),
  meusPedidos: () => requisicao<PedidoResumo[]>("/api/pedidos/meus"),
  pedido: (protocolo: string) => requisicao<Pedido>(`/api/pedidos/${encodeURIComponent(protocolo)}`),
  cancelarPedido: (protocolo: string, motivo: string) =>
    requisicao<Pedido>(`/api/pedidos/${encodeURIComponent(protocolo)}/cancelar`, {
      method: "POST",
      body: JSON.stringify({ motivo }),
    }),
  avisos: () => requisicao<{ nao_lidos: number; avisos: Aviso[] }>("/api/avisos"),
  marcarAvisosLidos: () => semCorpo("/api/avisos/lidos", "POST"),
  limparAvisos: () => semCorpo("/api/avisos", "DELETE"),
  comentar: (protocolo: string, texto: string) =>
    requisicao<Pedido>(`/api/pedidos/${encodeURIComponent(protocolo)}/comentarios`, {
      method: "POST",
      body: JSON.stringify({ texto }),
    }),
  adminAreas: () => requisicao<AreaAdmin[]>("/api/admin/areas"),
  construtorProcessos: () => requisicao<ProcessoNoConstrutor[]>("/api/admin/construtor/processos"),
  criarProcesso: (codigo: string, nome: string, area: string) =>
    requisicao<RascunhoConstrutor>("/api/admin/construtor/processos", {
      method: "POST",
      body: JSON.stringify({ codigo, nome, area }),
    }),
  rascunho: (codigo: string) =>
    requisicao<RascunhoConstrutor>(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/rascunho`),
  salvarRascunho: (p: Processo) =>
    requisicao<RascunhoConstrutor>(`/api/admin/construtor/processos/${encodeURIComponent(p.codigo)}/rascunho`, {
      method: "PUT",
      body: JSON.stringify(p),
    }),
  descartarRascunho: async (codigo: string) => {
    const r = await fetch(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/rascunho`, {
      method: "DELETE",
      credentials: "same-origin",
    });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `Erro ${r.status}`);
  },
  publicarEmHomologacao: (codigo: string) =>
    requisicao<RascunhoConstrutor>(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/homologacao`, {
      method: "POST",
    }),
  publicacao: (codigo: string) =>
    requisicao<PublicacaoProcesso>(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/publicacao`),
  pedirProducao: (codigo: string) =>
    requisicao<PublicacaoProcesso>(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/producao`, {
      method: "POST",
    }),
  aprovarProducao: (codigo: string) =>
    requisicao<PublicacaoProcesso>(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/producao/aprovar`, {
      method: "POST",
    }),
  recusarProducao: (codigo: string, motivo: string) =>
    requisicao<PublicacaoProcesso>(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/producao/recusar`, {
      method: "POST",
      body: JSON.stringify({ motivo }),
    }),
  cancelarProducao: (codigo: string) =>
    requisicao<PublicacaoProcesso>(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/producao`, {
      method: "DELETE",
    }),
  consultaPrevia: (codigo: string, campo: Campo, valores: Record<string, string>) =>
    requisicao<RespostaConsulta>(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/rascunho/consulta`, {
      method: "POST",
      body: JSON.stringify({ campo, valores }),
    }),
  previaExportacao: (processo: Processo) =>
    requisicao<{ tabela: string; sql: string }[]>(
      `/api/admin/construtor/processos/${encodeURIComponent(processo.codigo)}/rascunho/exportacao/previa`,
      { method: "POST", body: JSON.stringify(processo) },
    ),
  opcoesPrevia: (codigo: string, campo: Campo, valores: Record<string, string>) =>
    requisicao<OpcaoLista[]>(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/rascunho/opcoes`, {
      method: "POST",
      body: JSON.stringify({ campo, valores }),
    }),
  catalogo: () => requisicao<ProcedureCatalogo[]>("/api/admin/catalogo"),
  usuarios: () => requisicao<UsuarioAdmin[]>("/api/admin/usuarios"),
  historicoUsuarios: () => requisicao<EventoUsuario[]>("/api/admin/usuarios/historico"),
  cadastrarUsuario: (
    email: string, perfil: Perfil, funcoes: string[], marcas: string[], lojas: string[],
    extra: { nome?: string; senha?: string } = {},
  ) =>
    requisicao<UsuarioAdmin>("/api/admin/usuarios", {
      method: "POST",
      body: JSON.stringify({ email, perfil, funcoes, marcas, lojas, nome: extra.nome || null, senha: extra.senha || null }),
    }),
  mudarPerfil: (id: number, perfil: Perfil) =>
    requisicao<UsuarioAdmin>(`/api/admin/usuarios/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ perfil }),
    }),
  /** Apaga de vez (só quem não aparece em pedidos; os outros só têm o acesso removido). */
  apagarUsuario: (id: number) => semCorpo(`/api/admin/usuarios/${id}/apagar`, "POST"),
  /** A pessoa `id` fica com as mesmas funções e subfunção de `de` (o acesso não é copiado). */
  espelharUsuario: (id: number, de: number) =>
    requisicao<UsuarioAdmin>(`/api/admin/usuarios/${id}/espelhar`, { method: "POST", body: JSON.stringify({ de }) }),
  mudarSubfuncao: (id: number, marcas: string[], lojas: string[]) =>
    requisicao<UsuarioAdmin>(`/api/admin/usuarios/${id}/subfuncao`, {
      method: "PUT",
      body: JSON.stringify({ marcas, lojas }),
    }),
  mudarFuncoesDaPessoa: (id: number, funcoes: string[]) =>
    requisicao<UsuarioAdmin>(`/api/admin/usuarios/${id}/funcoes`, {
      method: "PUT",
      body: JSON.stringify({ funcoes }),
    }),
  logAcessos: () => requisicao<AcessoLog[]>("/api/admin/acessos"),
  emails: () => requisicao<EmailsAdmin>("/api/admin/emails"),
  protocolos: (busca: string, filtro: FiltroProtocolo) =>
    requisicao<ProtocoloResumo[]>(`/api/admin/protocolos?${new URLSearchParams({ busca, filtro })}`),
  suporte: (protocolo: string) => requisicao<Suporte>(`/api/admin/protocolos/${encodeURIComponent(protocolo)}`),
  vencerPrazo: (protocolo: string) =>
    requisicao<Suporte>(`/api/admin/protocolos/${encodeURIComponent(protocolo)}/vencer-prazo`, { method: "POST" }),
  lojas: () => requisicao<Loja[]>("/api/admin/lojas"),
  removerUsuario: (id: number) => semCorpo(`/api/admin/usuarios/${id}`, "DELETE"),
  funcoes: () => requisicao<Funcao[]>("/api/admin/funcoes"),
  criarFuncao: (nome: string, membros: string[], tem_subfuncao: boolean) =>
    requisicao<Funcao>("/api/admin/funcoes", { method: "POST", body: JSON.stringify({ nome, membros, tem_subfuncao }) }),
  alterarFuncao: (id: string, nome: string, membros: string[], tem_subfuncao: boolean) =>
    requisicao<Funcao>(`/api/admin/funcoes/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify({ nome, membros, tem_subfuncao }),
    }),
  apagarFuncao: (id: string) => semCorpo(`/api/admin/funcoes/${encodeURIComponent(id)}`, "DELETE"),
  criarLoja: (nome: string, marca: string) =>
    requisicao<Loja>("/api/admin/lojas", { method: "POST", body: JSON.stringify({ nome, marca }) }),
  editarLoja: (codigo: string, nome: string, marca: string) =>
    requisicao<Loja>(`/api/admin/lojas/${encodeURIComponent(codigo)}`, { method: "PUT", body: JSON.stringify({ nome, marca }) }),
  apagarLoja: (codigo: string) => semCorpo(`/api/admin/lojas/${encodeURIComponent(codigo)}`, "DELETE"),
  versoes: (codigo: string) =>
    requisicao<VersaoProcesso[]>(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/versoes`),
  versao: (codigo: string, versao: number) =>
    requisicao<Processo>(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/versoes/${versao}`),
  restaurarVersao: (codigo: string, versao: number) =>
    requisicao<RascunhoConstrutor>(
      `/api/admin/construtor/processos/${encodeURIComponent(codigo)}/versoes/${versao}/restaurar`,
      { method: "POST" },
    ),
  apagarVersao: (codigo: string, versao: number) =>
    semCorpo(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}/versoes/${versao}`, "DELETE"),
  apagarProcesso: (codigo: string) =>
    semCorpo(`/api/admin/construtor/processos/${encodeURIComponent(codigo)}`, "DELETE"),
  /** Endereço do arquivo da versão (o navegador baixa com o cookie da sessão). */
  urlExportar: (codigo: string, versao?: number) =>
    `/api/admin/construtor/processos/${encodeURIComponent(codigo)}/exportar${versao ? `?versao=${versao}` : ""}`,
  previaImportacao: (pacote: unknown) =>
    requisicao<PreviaImportacao>("/api/admin/construtor/importar/previa", {
      method: "POST",
      body: JSON.stringify(pacote),
    }),
  importarProcesso: (pacote: unknown) =>
    requisicao<RascunhoConstrutor>("/api/admin/construtor/importar", {
      method: "POST",
      body: JSON.stringify(pacote),
    }),
};
