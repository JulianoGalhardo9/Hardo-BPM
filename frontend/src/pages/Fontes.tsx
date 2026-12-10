import { Database, Globe, LoaderCircle, Pencil, Play, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  api, type Fonte, type FonteHttpEntrada, type Fontes as DadosFontes, type ObjetoDescoberto, type UsoFonte,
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
const ORIGEM: Record<Fonte["origem"], string> = { sql: "SQL Server", http: "API (HTTP)", exemplo: "Exemplo" };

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
    return (dados?.objetos ?? []).filter((o) => !t || `${o.nome} ${o.descricao}`.toLowerCase().includes(t));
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
        { valor: "sql", rotulo: <span className="inline-flex items-center gap-1.5"><Database className="size-4" /> SQL Server</span> },
        { valor: "http", rotulo: <span className="inline-flex items-center gap-1.5"><Globe className="size-4" /> APIs (HTTP)</span> },
      ]} />

      {aba === "liberadas" && (
        <>
          <div className="relative max-w-md">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input aria-label="Buscar fonte" placeholder="Buscar pelo nome" className="pl-9" value={busca} onChange={(e) => setBusca(e.target.value)} />
          </div>
          {!dados ? <Skeleton className="h-40" /> : visiveis.length === 0 ? (
            <Card className="p-8 text-center text-sm text-muted-foreground">Nenhuma fonte liberada ainda. Use as abas SQL Server ou APIs.</Card>
          ) : (
            <div className="flex flex-col gap-2">
              {visiveis.map((o) => (
                <Card key={o.nome} className={cn("flex flex-col gap-3 p-4 transition-colors hover:border-zinc-300 md:flex-row md:items-center", !o.habilitado && "opacity-60")}>
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-sm font-semibold break-all">{o.nome}</span>
                      <Badge variant="outline">{ORIGEM[o.origem]}</Badge>
                      <Badge variant="taffy">{rotuloUso(o.tipo)}</Badge>
                      {o.origem === "sql" && <Badge variant="outline">{o.objeto}</Badge>}
                      {!o.habilitado && <Badge variant="aviso">Desligada</Badge>}
                    </div>
                    {o.descricao && <p className="text-sm text-muted-foreground">{o.descricao}</p>}
                    <p className="text-xs text-muted-foreground">
                      Recebe: {o.parametros.length ? o.parametros.join(", ") : "nada"} · Devolve: {o.colunas.length ? o.colunas.join(", ") : "—"}
                      {o.em_uso.length > 0 && <> · Em uso: {o.em_uso.join(", ")}</>}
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
                      <Button size="sm" variant="outline" onClick={() => setTestando(o)}><Play /> Testar</Button>
                    )}
                    {o.origem === "sql" && (
                      <Button size="sm" variant="ghost" aria-label={`Atualizar ${o.nome} do banco`}
                        onClick={() => void agir(() => api.atualizarSql(o.nome), "Parâmetros e colunas relidos do banco.")}><RefreshCw /></Button>
                    )}
                    {o.origem === "http" && (
                      <Button size="sm" variant="ghost" aria-label={`Editar ${o.nome}`} onClick={() => setEditando({
                        nome: o.nome, tipo: o.tipo, descricao: o.descricao, metodo: o.metodo as FonteHttpEntrada["metodo"], url: o.url,
                        cabecalhos: o.cabecalhos, parametros: o.parametros, colunas: o.colunas, caminho_resposta: o.caminho_resposta,
                      })}><Pencil /></Button>
                    )}
                    {o.origem !== "exemplo" && (
                      <Button size="sm" variant="ghost" aria-label={`Remover ${o.nome}`} className="text-destructive"
                        onClick={() => window.confirm(`Remover ${o.nome}? Os processos não poderão mais usá-la.`) &&
                          void agir(() => api.removerFonte(o.nome), "Fonte removida.")}><Trash2 /></Button>
                    )}
                  </div>
                </Card>
              ))}
            </div>
          )}
        </>
      )}

      {aba === "sql" && dados && <AbaSql configurado={dados.sql_configurado} aoLiberar={carregar} />}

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

function AbaSql({ configurado, aoLiberar }: { configurado: boolean; aoLiberar: () => Promise<unknown> }) {
  const [objetos, setObjetos] = useState<ObjetoDescoberto[] | null>(null);
  const [lendo, setLendo] = useState(false);
  const [busca, setBusca] = useState("");
  const [liberando, setLiberando] = useState<ObjetoDescoberto | null>(null);

  if (!configurado) {
    return (
      <Card className="flex flex-col gap-2 p-6 text-sm">
        <p className="font-medium">A integração com o SQL Server não está ligada.</p>
        <p className="text-muted-foreground">
          Para usar procedures, views, tabelas e funções do banco da empresa, preencha a variável <code>BPM_INTEGRACAO_SQL</code> com a
          string de conexão ODBC e reinicie o sistema. Use um login de banco só com permissão de executar as procedures e ler o que for
          liberado: o Hardo BPM nunca altera procedures nem tabelas.
        </p>
      </Card>
    );
  }
  const ler = async () => {
    setLendo(true);
    try {
      setObjetos(await api.descobrirSql());
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setLendo(false);
    }
  };
  const t = busca.trim().toLowerCase();
  const visiveis = (objetos ?? []).filter((o) => !t || o.nome.toLowerCase().includes(t)).slice(0, 200);
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => void ler()} disabled={lendo}>{lendo ? <LoaderCircle className="animate-spin" /> : <RefreshCw />} Ler objetos do banco</Button>
        {objetos && (
          <div className="relative min-w-60 flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input aria-label="Buscar no banco" placeholder={`Buscar entre ${objetos.length} objetos`} className="pl-9" value={busca} onChange={(e) => setBusca(e.target.value)} />
          </div>
        )}
      </div>
      {visiveis.map((o) => (
        <Card key={o.nome} className="flex flex-wrap items-center gap-3 p-3">
          <span className="font-mono text-sm break-all">{o.nome}</span>
          <Badge variant="outline">{o.objeto}</Badge>
          <span className="flex-1 truncate text-xs text-muted-foreground">{o.parametros.join(", ")}</span>
          {o.liberado ? <Badge variant="sucesso">Liberado</Badge> : <Button size="sm" variant="outline" onClick={() => setLiberando(o)}><Plus /> Liberar</Button>}
        </Card>
      ))}
      {liberando && (
        <DialogoLiberar objeto={liberando} aoFechar={() => setLiberando(null)} aoLiberar={async (uso, descricao) => {
          await api.liberarSql(liberando.nome, uso, descricao);
          toast.success(`${liberando.nome} liberado.`);
          setObjetos((l) => l?.map((x) => (x.nome === liberando.nome ? { ...x, liberado: true } : x)) ?? null);
          setLiberando(null);
          await aoLiberar();
        }} />
      )}
    </div>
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
