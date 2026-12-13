import { Database, Globe, LoaderCircle, Pencil, Play, PlugZap, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  api, type ConexaoBanco, type Fonte, type FonteHttpEntrada, type Fontes as DadosFontes, type ObjetoDescoberto,
  type TipoBanco, type UsoFonte,
} from "@/api";
import { Badge, Card, Checkbox, Input, Label, Skeleton, Textarea } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { Segmentado } from "@/components/ui/escolhas";
import { toast } from "@/components/ui/avisos";
import {
  Dialog, DialogContent, Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/sobreposicoes";
import { cn } from "@/lib/utils";

const USOS: { valor: UsoFonte; rotulo: string; ajuda: string }[] = [
  { valor: "lista", rotulo: "Lista", ajuda: "Opções de um campo do formulário" },
  { valor: "consulta", rotulo: "Consulta", ajuda: "Botão do formulário que busca dados" },
  { valor: "acao", rotulo: "Ação", ajuda: "Etapa de automação do fluxo (grava dados)" },
  { valor: "responsavel", rotulo: "Responsável", ajuda: "Devolve os logins de quem faz a etapa" },
];
const rotuloUso = (u: string) => USOS.find((x) => x.valor === u)?.rotulo ?? u;
const ORIGEM: Record<Fonte["origem"], string> = { sql: "Banco de dados", http: "API (HTTP)", exemplo: "Exemplo" };

type Aba = "liberadas" | "sql" | "http";

/** Administração › Fontes de dados: o que os processos podem ler e executar. */
export default function Fontes() {
  const [dados, setDados] = useState<DadosFontes | null>(null);
  const [aba, setAba] = useState<Aba>("liberadas");
  const [busca, setBusca] = useState("");
  const [testando, setTestando] = useState<Fonte | null>(null);
  const [editando, setEditando] = useState<FonteHttpEntrada | null>(null);

  const carregar = () => api.fontes().then(setDados).catch((e: Error) => toast.error(e.message));
  useEffect(() => { void carregar(); }, []);

  const agir = async (acao: () => Promise<unknown>, ok: string) => {
    try {
      await acao();
      toast.success(ok);
      await carregar();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const visiveis = useMemo(() => {
    const t = busca.trim().toLowerCase();
    const nomes = dados?.processos ?? {};
    return (dados?.objetos ?? []).filter((o) => !t ||
      `${o.nome} ${o.descricao} ${o.em_uso.map((c) => `${c} ${nomes[c] ?? ""}`).join(" ")}`.toLowerCase().includes(t));
  }, [dados, busca]);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="text-4xl">Fontes de dados</h1>
        <p className="text-sm text-muted-foreground">
          O que os processos podem ler (listas e consultas do formulário) e executar (automações e responsáveis).
          Só o que está liberado aqui pode ser usado.
        </p>
      </div>

      <Segmentado<Aba> rotulo="Fontes" valor={aba} aoMudar={setAba} opcoes={[
        { valor: "liberadas", rotulo: "Liberadas", contagem: dados?.objetos.length },
        { valor: "sql", rotulo: <span className="inline-flex items-center gap-1.5"><Database className="size-4" /> Bancos de dados</span> },
        { valor: "http", rotulo: <span className="inline-flex items-center gap-1.5"><Globe className="size-4" /> APIs (HTTP)</span> },
      ]} />

      {aba === "liberadas" && (
        <>
          <div className="relative max-w-md">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input aria-label="Buscar fonte" placeholder="Buscar pelo nome ou pelo processo" className="pl-9" value={busca} onChange={(e) => setBusca(e.target.value)} />
          </div>
          {!dados ? <Skeleton className="h-40" /> : visiveis.length === 0 ? (
            <Card className="p-8 text-center text-sm text-muted-foreground">
              {busca.trim() ? "Nenhuma fonte com esse nome." : "Nenhuma fonte liberada ainda. Use as abas Bancos de dados ou APIs."}
            </Card>
          ) : (
            <div className="flex flex-col gap-4">
              {porProcesso(visiveis, dados.processos).map((g) => (
                <Card key={g.codigo ?? ""} className="flex flex-col gap-4 p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    {g.codigo ? <Badge variant="taffy" className="font-mono">{g.codigo}</Badge> : <Badge variant="outline">Sem processo</Badge>}
                    <span className="font-semibold">{g.codigo ? g.nome : "Liberadas, mas nenhum processo usa"}</span>
                    <span className="text-xs text-muted-foreground">· {g.total} fonte(s)</span>
                  </div>
                  {g.tipos.map(([tipo, objetos]) => (
                    <section key={tipo} className="flex flex-col gap-1.5">
                      <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">{tipo} ({objetos.length})</h3>
                      {objetos.map((o) => (
                        <LinhaFonte key={o.nome} fonte={o} outros={o.em_uso.filter((c) => c !== g.codigo)}
                          aoTestar={() => setTestando(o)} aoEditar={() => setEditando({
                            nome: o.nome, tipo: o.tipo, descricao: o.descricao, metodo: o.metodo as FonteHttpEntrada["metodo"], url: o.url,
                            cabecalhos: o.cabecalhos, parametros: o.parametros, colunas: o.colunas, caminho_resposta: o.caminho_resposta,
                          })} agir={agir} />
                      ))}
                    </section>
                  ))}
                </Card>
              ))}
            </div>
          )}
        </>
      )}

      {aba === "sql" && dados && <AbaBancos dados={dados} aoMudar={carregar} />}

      {aba === "http" && (
        <Card className="flex flex-col gap-4 p-6">
          <p className="text-sm text-muted-foreground">
            Chame a API de outro sistema (ERP, RH, CRM…). Os parâmetros vão sem o @ no corpo JSON (POST e PUT) ou na URL (GET).
            A resposta precisa ser JSON: uma lista de objetos, um objeto ou, com "Onde está a lista", a lista que está dentro dele.
            Toda chamada de automação leva o cabeçalho <code>Idempotency-Key</code>, para o outro sistema ignorar repetições.
          </p>
          <div>
            <Button onClick={() => setEditando({ nome: "", tipo: "lista", descricao: "", metodo: "POST", url: "https://", cabecalhos: {}, parametros: [], colunas: [], caminho_resposta: "" })}>
              <Plus /> Nova API
            </Button>
          </div>
        </Card>
      )}

      {testando && <DialogoTeste fonte={testando} aoFechar={() => setTestando(null)} />}
      {editando && (
        <DialogoHttp inicial={editando} aoFechar={() => setEditando(null)}
          aoSalvar={async (d) => { await api.gravarHttp(d); toast.success("API gravada."); setEditando(null); await carregar(); setAba("liberadas"); }} />
      )}
    </div>
  );
}

const TIPOS_OBJETO: [string, (o: Fonte) => boolean][] = [
  ["Procedures", (o) => o.origem !== "http" && o.objeto === "proc"],
  ["Funções", (o) => o.origem !== "http" && o.objeto === "funcao"],
  ["Views", (o) => o.origem !== "http" && o.objeto === "view"],
  ["Tabelas", (o) => o.origem !== "http" && o.objeto === "tabela"],
  ["APIs (HTTP)", (o) => o.origem === "http"],
];

interface GrupoProcesso { codigo: string | null; nome: string; total: number; tipos: [string, Fonte[]][] }

/** Um bloco por processo (e um no fim para as que nenhum processo usa), separado por tipo de objeto. */
function porProcesso(objetos: Fonte[], processos: Record<string, string>): GrupoProcesso[] {
  const codigos = [...new Set(objetos.flatMap((o) => o.em_uso))].sort();
  const grupos = [...codigos, null].map((codigo) => {
    const deles = objetos.filter((o) => (codigo ? o.em_uso.includes(codigo) : o.em_uso.length === 0));
    const tipos = TIPOS_OBJETO.map(([rotulo, e]) => [rotulo, deles.filter(e)] as [string, Fonte[]]);
    const outros = deles.filter((o) => !TIPOS_OBJETO.some(([, e]) => e(o)));
    if (outros.length) tipos.push(["Outros", outros]);
    return { codigo, nome: codigo ? processos[codigo] ?? codigo : "", total: deles.length, tipos: tipos.filter(([, l]) => l.length) };
  });
  return grupos.filter((g) => g.total > 0);
}

function LinhaFonte({ fonte: o, outros, aoTestar, aoEditar, agir }: {
  fonte: Fonte; outros: string[]; aoTestar: () => void; aoEditar: () => void;
  agir: (acao: () => Promise<unknown>, ok: string) => Promise<void>;
}) {
  return (
    <div className={cn("flex flex-col gap-2 rounded-lg border px-3 py-2.5 transition-colors hover:border-zinc-300 hover:bg-muted/40 md:flex-row md:items-center", !o.habilitado && "opacity-60")}>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-sm font-semibold break-all">{o.nome}</span>
          <Badge variant="outline">{ORIGEM[o.origem]}</Badge>
          <Badge variant="taffy">{rotuloUso(o.tipo)}</Badge>
          {o.origem === "sql" && o.conexao && <Badge variant="outline">{o.conexao}</Badge>}
          {!o.habilitado && <Badge variant="aviso">Desligada</Badge>}
        </div>
        {o.descricao && <p className="text-sm text-muted-foreground">{o.descricao}</p>}
        <p className="text-xs text-muted-foreground">
          Recebe: {o.parametros.length ? o.parametros.join(", ") : "nada"} · Devolve: {o.colunas.length ? o.colunas.join(", ") : "—"}
          {outros.length > 0 && <> · Também em: {outros.join(", ")}</>}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        {o.origem !== "exemplo" && (
          <label className="mr-2 inline-flex items-center gap-2 text-sm">
            <Checkbox checked={o.habilitado} onCheckedChange={(v) =>
              void agir(() => api.mudarFonte(o.nome, { habilitado: v === true }), v ? "Fonte ligada." : "Fonte desligada.")} />
            Ligada
          </label>
        )}
        {o.tipo !== "acao" && o.habilitado && (
          <Button size="sm" variant="outline" onClick={aoTestar}><Play /> Testar</Button>
        )}
        {o.origem === "sql" && (
          <Button size="sm" variant="ghost" aria-label={`Atualizar ${o.nome} do banco`}
            onClick={() => void agir(() => api.atualizarSql(o.nome), "Parâmetros e colunas relidos do banco.")}><RefreshCw /></Button>
        )}
        {o.origem === "http" && (
          <Button size="sm" variant="ghost" aria-label={`Editar ${o.nome}`} onClick={aoEditar}><Pencil /></Button>
        )}
        {o.origem !== "exemplo" && (
          <Button size="sm" variant="ghost" aria-label={`Remover ${o.nome}`} className="text-destructive"
            onClick={() => window.confirm(`Remover ${o.nome}? Os processos não poderão mais usá-la.`) &&
              void agir(() => api.removerFonte(o.nome), "Fonte removida.")}><Trash2 /></Button>
        )}
      </div>
    </div>
  );
}

function AbaBancos({ dados, aoMudar }: { dados: DadosFontes; aoMudar: () => Promise<unknown> }) {
  const [editando, setEditando] = useState<ConexaoBanco | null>(null);
  const [aberta, setAberta] = useState<string | null>(dados.conexoes[0]?.nome ?? null);
  const nova = (): ConexaoBanco => ({
    nome: "", tipo: "postgresql", tipo_nome: "", servidor: "", porta: null, banco: "", usuario: "", senha: "",
    opcoes: {}, principal: false, objetos: 0,
  });
  const testar = async (c: ConexaoBanco) => {
    try {
      toast.success((await api.testarConexao(c.nome)).resultado);
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const remover = async (c: ConexaoBanco) => {
    if (!window.confirm(`Remover a conexão ${c.nome}?`)) return;
    try {
      await api.removerConexao(c.nome);
      toast.success("Conexão removida.");
      await aoMudar();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <div className="flex flex-col gap-4">
      <Card className="flex flex-col gap-3 p-5 text-sm">
        <p className="text-muted-foreground">
          Ligue o Hardo BPM aos bancos de dados da empresa: <strong>PostgreSQL, MySQL/MariaDB, SQL Server, Oracle ou SQLite</strong>.
          Depois de conectar, leia os objetos do banco e libere só o que os processos podem usar. Use um usuário de banco com
          permissão só de leitura e de executar as procedures liberadas: o Hardo BPM nunca altera tabelas nem procedures.
        </p>
        <div><Button onClick={() => setEditando(nova())}><Plus /> Nova conexão</Button></div>
      </Card>
      {dados.conexoes.length === 0 && (
        <Card className="p-8 text-center text-sm text-muted-foreground">Nenhum banco conectado ainda.</Card>
      )}
      {dados.conexoes.map((c) => (
        <Card key={c.nome || "principal"} className="flex flex-col gap-3 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <Database className="size-4 text-muted-foreground" />
            <span className="font-semibold">{c.principal ? "Principal (configurada no servidor)" : c.nome}</span>
            <Badge variant="outline">{c.tipo_nome}</Badge>
            {!c.principal && <span className="text-xs text-muted-foreground">{c.tipo === "sqlite" ? c.banco : `${c.servidor}${c.porta ? `:${c.porta}` : ""} / ${c.banco}`}</span>}
            <span className="text-xs text-muted-foreground">· {c.objetos} objeto(s) liberado(s)</span>
            <span className="ml-auto flex flex-wrap gap-1.5">
              <Button size="sm" variant="outline" onClick={() => void testar(c)}><PlugZap /> Testar conexão</Button>
              <Button size="sm" variant={aberta === c.nome ? "default" : "outline"} onClick={() => setAberta(aberta === c.nome ? null : c.nome)}>
                <Search /> Objetos do banco
              </Button>
              {!c.principal && (
                <>
                  <Button size="sm" variant="ghost" aria-label={`Editar ${c.nome}`} onClick={() => setEditando(c)}><Pencil /></Button>
                  <Button size="sm" variant="ghost" aria-label={`Remover ${c.nome}`} className="text-destructive" onClick={() => void remover(c)}><Trash2 /></Button>
                </>
              )}
            </span>
          </div>
          {aberta === c.nome && <ObjetosDoBanco conexao={c.nome} aoLiberar={aoMudar} />}
        </Card>
      ))}
      {editando && (
        <DialogoConexao inicial={editando} tipos={dados.tipos_banco} aoFechar={() => setEditando(null)}
          aoSalvar={async (c) => { await api.gravarConexao(c); toast.success("Conexão gravada."); setEditando(null); setAberta(c.nome); await aoMudar(); }} />
      )}
    </div>
  );
}

function ObjetosDoBanco({ conexao, aoLiberar }: { conexao: string; aoLiberar: () => Promise<unknown> }) {
  const [objetos, setObjetos] = useState<ObjetoDescoberto[] | null>(null);
  const [lendo, setLendo] = useState(false);
  const [busca, setBusca] = useState("");
  const [liberando, setLiberando] = useState<ObjetoDescoberto | null>(null);
  const ler = async () => {
    setLendo(true);
    try {
      setObjetos(await api.descobrirSql(conexao));
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setLendo(false);
    }
  };
  useEffect(() => { void ler(); }, [conexao]); // eslint-disable-line react-hooks/exhaustive-deps
  const t = busca.trim().toLowerCase();
  const visiveis = (objetos ?? []).filter((o) => !t || o.nome.toLowerCase().includes(t)).slice(0, 200);
  return (
    <div className="flex flex-col gap-2 border-t pt-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="ghost" onClick={() => void ler()} disabled={lendo}>
          {lendo ? <LoaderCircle className="animate-spin" /> : <RefreshCw />} Ler de novo
        </Button>
        {objetos && (
          <div className="relative min-w-60 flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input aria-label="Buscar no banco" placeholder={`Buscar entre ${objetos.length} objetos`} className="pl-9" value={busca} onChange={(e) => setBusca(e.target.value)} />
          </div>
        )}
      </div>
      {objetos?.length === 0 && <p className="text-sm text-muted-foreground">O banco não tem objetos que o usuário da conexão consiga ver.</p>}
      {visiveis.map((o) => (
        <div key={o.nome} className="flex flex-wrap items-center gap-3 rounded-lg border px-3 py-2 transition-colors hover:bg-muted/40">
          <span className="font-mono text-sm break-all">{o.nome}</span>
          <Badge variant="outline">{o.objeto}</Badge>
          <span className="flex-1 truncate text-xs text-muted-foreground">
            {o.parametros.length ? `recebe ${o.parametros.join(", ")}` : o.colunas.slice(0, 6).join(", ")}
          </span>
          {o.liberado ? <Badge variant="sucesso">Liberado</Badge> : <Button size="sm" variant="outline" onClick={() => setLiberando(o)}><Plus /> Liberar</Button>}
        </div>
      ))}
      {liberando && (
        <DialogoLiberar objeto={liberando} aoFechar={() => setLiberando(null)} aoLiberar={async (uso, descricao) => {
          await api.liberarSql(conexao, liberando.nome, uso, descricao);
          toast.success(`${liberando.nome} liberado.`);
          setObjetos((l) => l?.map((x) => (x.nome === liberando.nome ? { ...x, liberado: true } : x)) ?? null);
          setLiberando(null);
          await aoLiberar();
        }} />
      )}
    </div>
  );
}

function DialogoConexao({ inicial, tipos, aoFechar, aoSalvar }: {
  inicial: ConexaoBanco; tipos: DadosFontes["tipos_banco"]; aoFechar: () => void;
  aoSalvar: (c: Omit<ConexaoBanco, "tipo_nome" | "principal" | "objetos">) => Promise<void>;
}) {
  const nova = !inicial.nome;
  const [c, setC] = useState(inicial);
  const [opcoes, setOpcoes] = useState(Object.entries(inicial.opcoes).map(([k, v]) => `${k}=${v}`).join("\n"));
  const [salvando, setSalvando] = useState(false);
  const mudar = (parte: Partial<ConexaoBanco>) => setC((x) => ({ ...x, ...parte }));
  const sqlite = c.tipo === "sqlite";
  const portaPadrao = tipos.find((t) => t.id === c.tipo)?.porta;
  const enviar = async (e: FormEvent) => {
    e.preventDefault();
    setSalvando(true);
    const extra: Record<string, string> = {};
    for (const linha of opcoes.split("\n")) {
      const i = linha.indexOf("=");
      if (i > 0) extra[linha.slice(0, i).trim()] = linha.slice(i + 1).trim();
    }
    try {
      await aoSalvar({ nome: c.nome, tipo: c.tipo, servidor: c.servidor, porta: c.porta, banco: c.banco, usuario: c.usuario, senha: c.senha, opcoes: extra });
    } catch (err) {
      toast.error((err as Error).message);
      setSalvando(false);
    }
  };
  return (
    <Dialog open onOpenChange={(a) => !a && aoFechar()}>
      <DialogContent titulo={nova ? "Nova conexão de banco" : `Editar ${inicial.nome}`} className="max-w-xl">
        <form onSubmit={enviar} className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="con-nome">Nome da conexão</Label>
              <Input id="con-nome" required disabled={!nova} placeholder="ex.: erp" value={c.nome}
                onChange={(e) => mudar({ nome: e.target.value.toLowerCase() })} aria-describedby="con-nome-ajuda" />
              <p id="con-nome-ajuda" className="text-xs text-muted-foreground">Curto, minúsculo: vira o começo do nome dos objetos (erp.clientes).</p>
            </div>
            <div className="flex flex-col gap-1.5">
              <Label>Tipo de banco</Label>
              <Select value={c.tipo} onValueChange={(v) => mudar({ tipo: v as TipoBanco })}>
                <SelectTrigger aria-label="Tipo de banco"><SelectValue /></SelectTrigger>
                <SelectContent>{tipos.map((t) => <SelectItem key={t.id} value={t.id}>{t.nome}</SelectItem>)}</SelectContent>
              </Select>
            </div>
          </div>
          {sqlite ? (
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="con-arquivo">Caminho do arquivo no servidor</Label>
              <Input id="con-arquivo" required placeholder="/dados/empresa.db" value={c.banco} onChange={(e) => mudar({ banco: e.target.value })} />
            </div>
          ) : (
            <>
              <div className="grid gap-4 sm:grid-cols-[1fr_110px]">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="con-servidor">Servidor</Label>
                  <Input id="con-servidor" required placeholder="db.empresa.local" value={c.servidor} onChange={(e) => mudar({ servidor: e.target.value })} />
                </div>
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="con-porta">Porta</Label>
                  <Input id="con-porta" type="number" min={1} max={65535} placeholder={portaPadrao ? String(portaPadrao) : ""}
                    value={c.porta ?? ""} onChange={(e) => mudar({ porta: e.target.value ? Number(e.target.value) : null })} />
                </div>
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="con-banco">{c.tipo === "oracle" ? "Serviço (service name)" : "Nome do banco"}</Label>
                <Input id="con-banco" required value={c.banco} onChange={(e) => mudar({ banco: e.target.value })} />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="con-usuario">Usuário</Label>
                  <Input id="con-usuario" autoComplete="off" value={c.usuario} onChange={(e) => mudar({ usuario: e.target.value })} />
                </div>
                <div className="flex flex-col gap-1.5">
                  <Label htmlFor="con-senha">Senha</Label>
                  <Input id="con-senha" type="password" autoComplete="new-password" value={c.senha} onChange={(e) => mudar({ senha: e.target.value })} />
                </div>
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="con-opcoes">Opções extras (opcional, uma por linha)</Label>
                <Textarea id="con-opcoes" rows={2} placeholder={c.tipo === "mssql" ? "TrustServerCertificate=yes" : "sslmode=require"}
                  value={opcoes} onChange={(e) => setOpcoes(e.target.value)} />
              </div>
            </>
          )}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={aoFechar}>Cancelar</Button>
            <Button type="submit" disabled={salvando}>{salvando && <LoaderCircle className="animate-spin" />} Salvar</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function SeletorUso({ valor, aoMudar, apenasLeitura }: { valor: UsoFonte; aoMudar: (u: UsoFonte) => void; apenasLeitura?: boolean }) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label>Para que serve</Label>
      <Select value={valor} onValueChange={(v) => aoMudar(v as UsoFonte)}>
        <SelectTrigger aria-label="Para que serve"><SelectValue /></SelectTrigger>
        <SelectContent>
          {USOS.filter((u) => !apenasLeitura || u.valor !== "acao").map((u) => (
            <SelectItem key={u.valor} value={u.valor}>{u.rotulo} · {u.ajuda}</SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

function DialogoLiberar({ objeto, aoFechar, aoLiberar }: {
  objeto: ObjetoDescoberto; aoFechar: () => void; aoLiberar: (uso: UsoFonte, descricao: string) => Promise<void>;
}) {
  const [uso, setUso] = useState<UsoFonte>(objeto.objeto === "proc" ? "acao" : "lista");
  const [descricao, setDescricao] = useState("");
  const [salvando, setSalvando] = useState(false);
  const enviar = async (e: FormEvent) => {
    e.preventDefault();
    setSalvando(true);
    try { await aoLiberar(uso, descricao); } catch (err) { toast.error((err as Error).message); setSalvando(false); }
  };
  return (
    <Dialog open onOpenChange={(a) => !a && aoFechar()}>
      <DialogContent titulo={`Liberar ${objeto.nome}`} descricao="Os parâmetros e as colunas vêm do próprio banco.">
        <form onSubmit={enviar} className="flex flex-col gap-4">
          <SeletorUso valor={uso} aoMudar={setUso} apenasLeitura={objeto.objeto !== "proc"} />
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="fonte-desc">Descrição (opcional)</Label>
            <Input id="fonte-desc" value={descricao} maxLength={300} onChange={(e) => setDescricao(e.target.value)} />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={aoFechar}>Cancelar</Button>
            <Button type="submit" disabled={salvando}>{salvando && <LoaderCircle className="animate-spin" />} Liberar</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

const lista = (texto: string) => texto.split(",").map((x) => x.trim()).filter(Boolean);

function DialogoHttp({ inicial, aoFechar, aoSalvar }: {
  inicial: FonteHttpEntrada; aoFechar: () => void; aoSalvar: (d: FonteHttpEntrada) => Promise<void>;
}) {
  const novo = !inicial.nome;
  const [d, setD] = useState(inicial);
  const [parametros, setParametros] = useState(inicial.parametros.join(", "));
  const [colunas, setColunas] = useState(inicial.colunas.join(", "));
  const [cabecalhos, setCabecalhos] = useState(Object.entries(inicial.cabecalhos).map(([k, v]) => `${k}: ${v}`).join("\n"));
  const [salvando, setSalvando] = useState(false);
  const mudar = (parte: Partial<FonteHttpEntrada>) => setD((x) => ({ ...x, ...parte }));

  const enviar = async (e: FormEvent) => {
    e.preventDefault();
    setSalvando(true);
    const cab: Record<string, string> = {};
    for (const linha of cabecalhos.split("\n")) {
      const i = linha.indexOf(":");
      if (i > 0) cab[linha.slice(0, i).trim()] = linha.slice(i + 1).trim();
    }
    try {
      await aoSalvar({ ...d, parametros: lista(parametros), colunas: lista(colunas), cabecalhos: cab });
    } catch (err) {
      toast.error((err as Error).message);
      setSalvando(false);
    }
  };
  return (
    <Dialog open onOpenChange={(a) => !a && aoFechar()}>
      <DialogContent titulo={novo ? "Nova API" : `Editar ${inicial.nome}`} className="max-w-xl">
        <form onSubmit={enviar} className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="http-nome">Nome</Label>
              <Input id="http-nome" required disabled={!novo} placeholder="ex.: erp.colaboradores" value={d.nome} onChange={(e) => mudar({ nome: e.target.value })} />
            </div>
            <SeletorUso valor={d.tipo} aoMudar={(tipo) => mudar({ tipo })} />
          </div>
          <div className="grid gap-4 sm:grid-cols-[120px_1fr]">
            <div className="flex flex-col gap-1.5">
              <Label>Método</Label>
              <Select value={d.metodo} onValueChange={(v) => mudar({ metodo: v as FonteHttpEntrada["metodo"] })}>
                <SelectTrigger aria-label="Método"><SelectValue /></SelectTrigger>
                <SelectContent>{["GET", "POST", "PUT"].map((m) => <SelectItem key={m} value={m}>{m}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="http-url">URL</Label>
              <Input id="http-url" required type="url" value={d.url} onChange={(e) => mudar({ url: e.target.value })} />
            </div>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="http-cab">Cabeçalhos (um por linha, "Nome: valor")</Label>
            <Textarea id="http-cab" rows={2} placeholder="Authorization: Bearer ..." value={cabecalhos} onChange={(e) => setCabecalhos(e.target.value)} />
            <p className="text-xs text-muted-foreground">Os valores ficam guardados no sistema e aparecem mascarados; deixe a máscara para manter o valor.</p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="http-params">Parâmetros (separados por vírgula)</Label>
              <Input id="http-params" placeholder="filial, cpf" value={parametros} onChange={(e) => setParametros(e.target.value)} />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="http-cols">Colunas da resposta</Label>
              <Input id="http-cols" placeholder="id, rotulo" value={colunas} onChange={(e) => setColunas(e.target.value)} />
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="http-caminho">Onde está a lista (opcional)</Label>
              <Input id="http-caminho" placeholder="ex.: dados.itens" value={d.caminho_resposta} onChange={(e) => mudar({ caminho_resposta: e.target.value })} />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="http-desc">Descrição (opcional)</Label>
              <Input id="http-desc" value={d.descricao} onChange={(e) => mudar({ descricao: e.target.value })} />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={aoFechar}>Cancelar</Button>
            <Button type="submit" disabled={salvando}>{salvando && <LoaderCircle className="animate-spin" />} Salvar</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function DialogoTeste({ fonte, aoFechar }: { fonte: Fonte; aoFechar: () => void }) {
  const [valores, setValores] = useState<Record<string, string>>({});
  const [resultado, setResultado] = useState<{ linhas: Record<string, unknown>[]; total: number } | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [rodando, setRodando] = useState(false);
  const rodar = async (e: FormEvent) => {
    e.preventDefault();
    setRodando(true);
    setErro(null);
    try {
      setResultado(await api.testarFonte(fonte.nome, valores));
    } catch (err) {
      setErro((err as Error).message);
      setResultado(null);
    } finally {
      setRodando(false);
    }
  };
  const colunas = resultado?.linhas.length ? Object.keys(resultado.linhas[0]) : [];
  return (
    <Dialog open onOpenChange={(a) => !a && aoFechar()}>
      <DialogContent titulo={`Testar ${fonte.nome}`} descricao="Roda de verdade e mostra as primeiras linhas." className="max-w-2xl">
        <form onSubmit={rodar} className="flex flex-col gap-4">
          {fonte.parametros.map((p) => (
            <div key={p} className="flex flex-col gap-1.5">
              <Label htmlFor={`teste-${p}`} className="font-mono">{p}</Label>
              <Input id={`teste-${p}`} value={valores[p] ?? ""} onChange={(e) => setValores((v) => ({ ...v, [p]: e.target.value }))} />
            </div>
          ))}
          <div><Button type="submit" disabled={rodando}>{rodando ? <LoaderCircle className="animate-spin" /> : <Play />} Rodar</Button></div>
        </form>
        {erro && <p role="alert" className="mt-4 rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2.5 text-sm text-destructive">{erro}</p>}
        {resultado && (
          <div className="mt-4 flex flex-col gap-2">
            <p className="text-sm text-muted-foreground">{resultado.total} linha(s){resultado.total > 20 && ", mostrando 20"}.</p>
            {colunas.length > 0 && (
              <div className="max-h-72 overflow-auto rounded-lg border">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-muted"><tr>{colunas.map((c) => <th key={c} className="px-2 py-1.5 font-semibold">{c}</th>)}</tr></thead>
                  <tbody>
                    {resultado.linhas.map((l, i) => (
                      <tr key={i} className="border-t">{colunas.map((c) => <td key={c} className="px-2 py-1.5">{String(l[c] ?? "")}</td>)}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
