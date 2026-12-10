import { AnimatePresence, motion } from "motion/react";
import { Check, Copy, KeyRound, Mail, Pencil, Plus, Search, Store, Trash2, UserMinus, UserPlus, Users } from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { api, type EventoUsuario, type Funcao, type Loja, type Perfil, type Usuario, type UsuarioAdmin } from "@/api";
import { Confirmacao } from "@/components/Confirmacao";
import { DialogoFuncao } from "@/components/DialogoFuncao";
import { toast } from "@/components/ui/avisos";
import { Avatar, Badge, Card, Input, Label, Skeleton } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { Segmentado, SelecaoMultipla } from "@/components/ui/escolhas";
import {
  Dialog,
  DialogContent,
  Dica,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Popover,
  PopoverContent,
  PopoverTrigger,
  SheetContent,
  TooltipProvider,
} from "@/components/ui/sobreposicoes";
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from "@/components/ui/comando";
import { cn } from "@/lib/utils";

const formatoData = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });
const quando = (iso: string | null) => (iso ? formatoData.format(new Date(iso)) : "Nunca entrou");

/** Acesso ao sistema (o que a pessoa pode fazer). As funções (papéis nos processos) ficam na outra aba. */
const ACESSO: Record<Perfil, string> = { usuario: "Usuário comum", gerente: "Usuário comum", admin: "Admin" };
/** "todos", "sem_funcao" ou o id de uma função. */
type Filtro = string;
const SEM_FUNCAO = "__sem_funcao";
type Aba = "pessoas" | "funcoes" | "subfuncoes";
type Cobertura = { marcas: string[]; lojas: string[] };

// ---------------- escolha de marcas e lojas ----------------

function EscolhaCobertura({ lojas, valor, aoMudar }: { lojas: Loja[]; valor: Cobertura; aoMudar: (c: Cobertura) => void }) {
  const marcas = [...new Set(lojas.map((l) => l.marca))];
  const cobertas = new Set(lojas.filter((l) => valor.marcas.includes(l.marca)).map((l) => l.id));
  const total = new Set([...cobertas, ...valor.lojas]).size;

  const alternarMarca = (m: string) => {
    const marcada = !valor.marcas.includes(m);
    const daMarca = new Set(lojas.filter((l) => l.marca === m).map((l) => l.id));
    aoMudar({
      marcas: marcada ? [...valor.marcas, m] : valor.marcas.filter((x) => x !== m),
      lojas: marcada ? valor.lojas.filter((x) => !daMarca.has(x)) : valor.lojas,
    });
  };

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <Label>Marcas inteiras</Label>
        <div className="grid gap-2">
          {marcas.map((m) => {
            const ativa = valor.marcas.includes(m);
            const qtd = lojas.filter((l) => l.marca === m).length;
            return (
              <button
                key={m}
                type="button"
                aria-pressed={ativa}
                onClick={() => alternarMarca(m)}
                className={cn(
                  "group flex items-center gap-3 border px-4 py-3 text-left transition-all duration-200 rounded-xl",
                  "hover:-translate-y-0.5 hover:shadow-[0_10px_24px_-14px_rgba(15,23,42,0.35)]",
                  ativa ? "border-primary bg-primary/5" : "border-border bg-card hover:border-primary",
                )}
              >
                <span className={cn("flex size-5 items-center justify-center border transition-colors rounded-[3px]", ativa ? "border-primary bg-primary text-white" : "border-input group-hover:border-primary")}>
                  {ativa && <Check className="size-3.5" strokeWidth={3} />}
                </span>
                <span className="flex-1 font-semibold text-lg">{m}</span>
                <span className="text-xs text-muted-foreground">{qtd} lojas</span>
              </button>
            );
          })}
        </div>
      </div>
      <div className="flex flex-col gap-2">
        <Label>Lojas avulsas</Label>
        <SelecaoMultipla
          placeholder="Adicionar lojas de outras marcas…"
          opcoes={lojas.filter((l) => !cobertas.has(l.id)).map((l) => ({ valor: l.id, rotulo: l.nome, grupo: l.marca }))}
          valores={valor.lojas}
          aoMudar={(v) => aoMudar({ ...valor, lojas: v })}
        />
      </div>
      <motion.p key={total} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="flex items-center gap-2 text-sm text-muted-foreground">
        <Store className="size-4" /> {total} loja{total === 1 ? "" : "s"} no total
      </motion.p>
    </div>
  );
}

// ---------------- células da tabela ----------------

/** Funções ou lojas já escolhidas: a célula inteira abre a edição. */
const CELULA_EDITAVEL =
  "-mx-1.5 -my-1 flex flex-wrap items-center gap-1.5 rounded-lg px-1.5 py-1 text-left transition-colors hover:bg-primary/5 hover:ring-1 hover:ring-primary/20";

/** Ainda vazio: botão discreto em pílula, que ganha cor ao passar o mouse. */
function BotaoAdicionar({ rotulo, aoClicar, aria }: { rotulo: string; aoClicar: () => void; aria: string }) {
  return (
    <button
      type="button"
      onClick={aoClicar}
      aria-label={aria}
      className="inline-flex h-7 items-center gap-1.5 whitespace-nowrap rounded-full border border-dashed border-zinc-300 bg-white px-3 text-xs font-medium text-muted-foreground transition-all hover:border-primary hover:bg-primary/5 hover:text-primary"
    >
      <span className="inline-flex size-4 items-center justify-center rounded-full bg-zinc-100 transition-colors">
        <Plus className="size-3" strokeWidth={2.5} />
      </span>
      {rotulo}
    </button>
  );
}

// ---------------- tela ----------------

/** O painel lateral edita só a parte clicada: as funções ou a subfunção (lojas). */
type Edicao = { usuario: UsuarioAdmin; parte: "funcoes" | "subfuncao"; funcoes: string[] } & Cobertura;

export default function Usuarios({ eu }: { eu: Usuario }) {
  const [usuarios, setUsuarios] = useState<UsuarioAdmin[] | null>(null);
  const [historico, setHistorico] = useState<EventoUsuario[]>([]);
  const [funcoes, setFuncoes] = useState<Funcao[]>([]);
  const [lojas, setLojas] = useState<Loja[]>([]);
  const [aba, setAba] = useState<Aba>("pessoas");
  const [busca, setBusca] = useState("");
  const [filtro, setFiltro] = useState<Filtro>("todos");
  const [novoAberto, setNovoAberto] = useState(false);
  const vazioNovo = { email: "", nome: "", senha: "", perfil: "usuario" as Perfil, funcoes: [] as string[], marcas: [] as string[], lojas: [] as string[] };
  const [novo, setNovo] = useState(vazioNovo);
  const [editando, setEditando] = useState<Edicao | null>(null);
  const [funcaoAberta, setFuncaoAberta] = useState<{ funcao: Funcao | null } | null>(null);
  const [removendo, setRemovendo] = useState<UsuarioAdmin | null>(null);
  const [apagandoUsuario, setApagandoUsuario] = useState<UsuarioAdmin | null>(null);
  const [apagandoFuncao, setApagandoFuncao] = useState<Funcao | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [lojaNova, setLojaNova] = useState(false);
  /** Espelhar: quem recebe e de quem copia. */
  const [espelho, setEspelho] = useState<{ alvo: UsuarioAdmin; de: string } | null>(null);
  /** Senha provisória: para quem é e a senha digitada. */
  const [senhaDe, setSenhaDe] = useState<{ alvo: UsuarioAdmin; senha: string } | null>(null);

  const nomeLoja = (id: string) => lojas.find((l) => l.id === id)?.nome ?? id;
  const nomeFuncao = (id: string) => funcoes.find((f) => f.id === id)?.nome ?? id;
  const nomePessoa = (login: string) => usuarios?.find((u) => u.login === login)?.nome ?? login;
  const opcoesFuncoes = funcoes.map((f) => ({ valor: f.id, rotulo: f.nome }));

  const carregar = useCallback(async () => {
    const [u, h, f] = await Promise.all([api.usuarios(), api.historicoUsuarios(), api.funcoes()]);
    setUsuarios(u);
    setHistorico(h);
    setFuncoes(f);
  }, []);

  const carregarLojas = useCallback(() => {
    api.lojas().then(setLojas).catch(() => undefined);
  }, []);

  useEffect(() => {
    carregarLojas();
    carregar().catch((e: Error) => toast.error(e.message));
  }, [carregar, carregarLojas]);

  const executar = async (acao: () => Promise<string>) => {
    setOcupado(true);
    try {
      toast.success(await acao());
      await carregar();
      return true;
    } catch (err) {
      toast.error((err as Error).message);
      return false;
    } finally {
      setOcupado(false);
    }
  };

  const cadastrar = async (e: FormEvent) => {
    e.preventDefault();
    const ok = await executar(async () => {
      const u = await api.cadastrarUsuario(novo.email.trim(), novo.perfil, novo.funcoes, novo.marcas, novo.lojas,
        { nome: novo.nome.trim(), senha: novo.senha });
      return `${u.login} cadastrado como ${ACESSO[u.perfil].toLowerCase()}.`;
    });
    if (ok) {
      setNovo(vazioNovo);
      setNovoAberto(false);
    }
  };

  const mudarAcesso = (u: UsuarioAdmin, perfil: Perfil) => {
    void executar(async () => {
      const r = await api.mudarPerfil(u.id, perfil);
      return `${r.nome} agora é ${ACESSO[r.perfil].toLowerCase()}.`;
    });
  };

  const abrirEdicao = (u: UsuarioAdmin, parte: Edicao["parte"]) =>
    setEditando({ usuario: u, parte, funcoes: u.funcoes, marcas: u.marcas, lojas: u.lojas });
  /** Alguma das funções tem subfunção (só então a pessoa recebe lojas). */
  const temSubfuncao = (ids: string[]) => ids.some((id) => funcoes.find((f) => f.id === id)?.tem_subfuncao);

  const salvarEdicao = async () => {
    if (!editando) return;
    const { usuario: u } = editando;
    const mesmo = (a: string[], b: string[]) => a.length === b.length && a.every((x) => b.includes(x));
    const ok = await executar(async () => {
      if (editando.parte === "funcoes") {
        if (!mesmo(u.funcoes, editando.funcoes)) await api.mudarFuncoesDaPessoa(u.id, editando.funcoes);
        return `Funções de ${u.nome} salvas.`;
      }
      if (!mesmo(u.marcas, editando.marcas) || !mesmo(u.lojas, editando.lojas)) {
        await api.mudarSubfuncao(u.id, editando.marcas, editando.lojas);
      }
      return `Subfunção de ${u.nome} salva.`;
    });
    if (ok) setEditando(null);
  };

  const espelhar = async () => {
    if (!espelho?.de) return;
    const origem = (usuarios ?? []).find((x) => String(x.id) === espelho.de);
    const ok = await executar(async () => {
      const r = await api.espelharUsuario(espelho.alvo.id, Number(espelho.de));
      return `${r.nome} agora tem as mesmas funções e lojas de ${origem?.nome ?? "outra pessoa"}.`;
    });
    if (ok) setEspelho(null);
  };

  /** Resumo das funções e lojas de alguém (para o espelhar). */
  const resumo = (u: UsuarioAdmin) => ({
    funcoes: u.funcoes.map(nomeFuncao).join(", ") || "Nenhuma",
    lojas: cobertura(u.marcas, u.lojas) || "Nenhuma",
  });

  const apagarUsuario = async () => {
    if (!apagandoUsuario) return;
    const alvo = apagandoUsuario;
    const ok = await executar(async () => {
      await api.apagarUsuario(alvo.id);
      return `${alvo.nome} apagado.`;
    });
    if (ok) setApagandoUsuario(null);
  };

  const remover = async () => {
    if (!removendo) return;
    const alvo = removendo;
    const ok = await executar(async () => {
      await api.removerUsuario(alvo.id);
      return `Acesso de ${alvo.nome} removido.`;
    });
    if (ok) setRemovendo(null);
  };

  const apagarFuncao = async () => {
    if (!apagandoFuncao) return;
    const alvo = apagandoFuncao;
    const ok = await executar(async () => {
      await api.apagarFuncao(alvo.id);
      return `Função “${alvo.nome}” apagada.`;
    });
    if (ok) setApagandoFuncao(null);
  };

  const passaNoFiltro = (u: UsuarioAdmin, f: Filtro) =>
    f === "todos" || (f === SEM_FUNCAO ? u.funcoes.length === 0 : u.funcoes.includes(f));
  const contagem = (f: Filtro) => (usuarios ?? []).filter((u) => passaNoFiltro(u, f)).length;
  const visiveis = useMemo(() => {
    const termo = busca.trim().toLowerCase();
    return (usuarios ?? []).filter(
      (u) => passaNoFiltro(u, filtro) && (!termo || `${u.nome} ${u.login} ${u.email ?? ""}`.toLowerCase().includes(termo)),
    );
  }, [usuarios, filtro, busca]);

  const cobertura = (marcas: string[], lojasAvulsas: string[]) =>
    [...marcas.map((m) => `${m} (todas)`), ...lojasAvulsas.map(nomeLoja)].join(", ");
  const textoEvento = (h: EventoUsuario) => {
    if (h.acao === "removeu") return "removeu o acesso de";
    if (h.acao === "apagou") return "apagou o usuário";
    if (h.acao === "definiu_senha") return "definiu uma senha provisória para";
    if (h.acao === "mudou_subfuncao") return `definiu a subfunção (${cobertura(h.marcas, h.lojas) || "nenhuma loja"}) de`;
    const cob = cobertura(h.marcas, h.lojas);
    return `${h.acao === "cadastrou" ? "cadastrou como" : "definiu como"} ${ACESSO[h.perfil].toLowerCase()}${cob ? ` (${cob})` : ""}`;
  };

  return (
    <TooltipProvider delayDuration={200}>
      <div className="flex flex-col gap-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-col gap-4">
            <h1 className="text-4xl">Usuários</h1>
            <Segmentado<Aba>
              rotulo="Seção"
              valor={aba}
              aoMudar={setAba}
              opcoes={[
                { valor: "pessoas", rotulo: "Pessoas", contagem: usuarios?.length },
                { valor: "funcoes", rotulo: "Funções", contagem: funcoes.length },
                { valor: "subfuncoes", rotulo: "Subfunções", contagem: lojas.length },
              ]}
            />
          </div>
          {aba === "pessoas" ? (
            <Button onClick={() => setNovoAberto(true)}>
              <UserPlus /> Adicionar usuário
            </Button>
          ) : aba === "funcoes" ? (
            <Button onClick={() => setFuncaoAberta({ funcao: null })}>
              <Plus /> Nova função
            </Button>
          ) : (
            <Button onClick={() => setLojaNova(true)}>
              <Plus /> Nova subfunção
            </Button>
          )}
        </div>

        {aba === "subfuncoes" && (
          <ListaSubfuncoes lojas={lojas} usuarios={usuarios ?? []} novaAberta={lojaNova}
            aoFecharNova={() => setLojaNova(false)} aoMudar={() => { carregarLojas(); void carregar(); }} />
        )}

        {aba === "funcoes" && (
          <ListaFuncoes funcoes={funcoes} usuarios={usuarios ?? []} nomePessoa={nomePessoa} aoMudar={carregar}
            aoEditar={(f) => setFuncaoAberta({ funcao: f })} aoApagar={setApagandoFuncao} />
        )}

        {aba === "pessoas" && (
          <>
            <Card className="gap-5 p-0">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-6 py-4">
                <Segmentado<Filtro>
                  rotulo="Filtrar por função"
                  valor={filtro}
                  aoMudar={setFiltro}
                  opcoes={[
                    { valor: "todos", rotulo: "Todos", contagem: contagem("todos") },
                    ...funcoes.map((f) => ({ valor: f.id, rotulo: f.nome, contagem: contagem(f.id) })),
                    { valor: SEM_FUNCAO, rotulo: "Sem função", contagem: contagem(SEM_FUNCAO) },
                  ]}
                />
                <div className="relative w-full sm:w-72">
                  <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
                  <Input aria-label="Buscar usuário" placeholder="Buscar por nome ou e-mail" className="pl-9" value={busca} onChange={(e) => setBusca(e.target.value)} />
                </div>
              </div>

              <div className="overflow-x-auto px-2 pb-2">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-[11px] tracking-wider text-muted-foreground uppercase">
                      <th scope="col" className="px-4 py-2 font-semibold">Usuário</th>
                      <th scope="col" className="px-4 py-2 font-semibold">Acesso</th>
                      <th scope="col" className="px-4 py-2 font-semibold">Funções</th>
                      <th scope="col" className="px-4 py-2 font-semibold">Subfunção</th>
                      <th scope="col" className="w-28 px-1 py-2"><span className="sr-only">Ações</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {usuarios === null &&
                      Array.from({ length: 4 }, (_, i) => (
                        <tr key={i}>
                          <td className="px-4 py-3"><div className="flex items-center gap-3"><Skeleton className="size-9" /><div className="flex flex-col gap-1.5"><Skeleton className="h-3.5 w-32" /><Skeleton className="h-3 w-44" /></div></div></td>
                          <td className="px-4 py-3"><Skeleton className="h-9 w-40" /></td>
                          <td className="px-4 py-3"><Skeleton className="h-5 w-24" /></td>
                          <td className="px-4 py-3"><Skeleton className="h-5 w-28" /></td>
                          <td />
                        </tr>
                      ))}
                    <AnimatePresence initial={false}>
                      {visiveis.map((u, i) => (
                        <motion.tr
                          key={u.id}
                          layout
                          initial={{ opacity: 0, y: 6 }}
                          animate={{ opacity: 1, y: 0, transition: { delay: Math.min(i * 0.03, 0.3) } }}
                          exit={{ opacity: 0, x: -12 }}
                          className="group border-t border-border/70 transition-colors hover:bg-secondary/50"
                        >
                          <td className="px-4 py-3">
                            <div className="flex items-center gap-3">
                              <Avatar nome={u.nome} className="transition-transform duration-200 group-hover:scale-105" />
                              <div className="min-w-0">
                                <div className="flex items-center gap-2 font-semibold">
                                  {u.nome}
                                  {u.login === eu.login && <Badge variant="outline">você</Badge>}
                                </div>
                                <div className="flex items-center gap-1 text-xs text-muted-foreground"><Mail className="size-3" />{u.email ?? u.login}</div>
                              </div>
                            </div>
                          </td>
                          <td className="px-4 py-3">
                            {u.admin_pelo_grupo ? (
                              <Dica texto="Admin pelo grupo do AD: só pode ser tirado no AD" lado="top">
                                <span><Badge variant="forte">Admin</Badge></span>
                              </Dica>
                            ) : (
                              <Select value={u.perfil_marcado === "admin" ? "admin" : "usuario"} onValueChange={(v) => mudarAcesso(u, v as Perfil)} disabled={ocupado}>
                                <SelectTrigger aria-label={`Acesso de ${u.nome}`} className="h-9 w-44 transition-colors hover:border-primary">
                                  <SelectValue />
                                </SelectTrigger>
                                <SelectContent>
                                  <SelectItem value="usuario">Usuário comum</SelectItem>
                                  <SelectItem value="admin">Admin</SelectItem>
                                </SelectContent>
                              </Select>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            {u.funcoes.length ? (
                              <button type="button" onClick={() => abrirEdicao(u, "funcoes")} aria-label={`Editar funções de ${u.nome}`} className={CELULA_EDITAVEL}>
                                {u.funcoes.map((f) => <Badge key={f}>{nomeFuncao(f)}</Badge>)}
                              </button>
                            ) : (
                              <BotaoAdicionar rotulo="Adicionar funções" aoClicar={() => abrirEdicao(u, "funcoes")} aria={`Adicionar funções de ${u.nome}`} />
                            )}
                          </td>
                          <td className="px-4 py-3">
                            {u.marcas.length || u.lojas.length ? (
                              <button type="button" onClick={() => abrirEdicao(u, "subfuncao")} aria-label={`Editar lojas de ${u.nome}`} className={CELULA_EDITAVEL}>
                                {u.marcas.map((m) => <Badge key={m} variant="forte">{m} · todas</Badge>)}
                                {u.lojas.length > 0 && (
                                  <Dica texto={u.lojas.map(nomeLoja).join(", ")} lado="top">
                                    <span><Badge>Lojas avulsas</Badge></span>
                                  </Dica>
                                )}
                              </button>
                            ) : temSubfuncao(u.funcoes) ? (
                              <BotaoAdicionar rotulo="Adicionar lojas" aoClicar={() => abrirEdicao(u, "subfuncao")} aria={`Adicionar lojas de ${u.nome}`} />
                            ) : (
                              <Dica texto="Nenhuma função desta pessoa tem subfunção" lado="top">
                                <span className="text-muted-foreground">—</span>
                              </Dica>
                            )}
                          </td>
                          <td className="px-1 py-3 text-right whitespace-nowrap">
                            {u.trocar_senha && <Badge variant="aviso" className="mr-1">Senha provisória</Badge>}
                            <Dica texto={u.tem_senha ? "Redefinir a senha" : "Definir uma senha"} lado="left">
                              <Button variant="ghost" size="icon" aria-label={`Definir senha de ${u.nome}`}
                                className="size-8 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100 hover:bg-primary/10 hover:text-primary"
                                onClick={() => setSenhaDe({ alvo: u, senha: "" })}>
                                <KeyRound />
                              </Button>
                            </Dica>
                            <Dica texto="Espelhar outro usuário" lado="left">
                              <Button variant="ghost" size="icon" aria-label={`Espelhar outro usuário em ${u.nome}`}
                                className="size-8 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100 hover:bg-primary/10 hover:text-primary"
                                onClick={() => setEspelho({ alvo: u, de: "" })}>
                                <Copy />
                              </Button>
                            </Dica>
                            {u.login !== eu.login && !u.admin_pelo_grupo && (
                              <Dica texto="Remover acesso" lado="left">
                                <Button variant="ghost" size="icon" aria-label={`Remover acesso de ${u.nome}`}
                                  className="size-8 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100 hover:bg-destructive/10 hover:text-destructive"
                                  onClick={() => setRemovendo(u)}>
                                  <UserMinus />
                                </Button>
                              </Dica>
                            )}
                            {u.login !== eu.login && !u.admin_pelo_grupo && (
                              <Dica texto="Apagar usuário" lado="left">
                                <Button variant="ghost" size="icon" aria-label={`Apagar ${u.nome}`}
                                  className="size-8 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100 hover:bg-destructive/10 hover:text-destructive"
                                  onClick={() => setApagandoUsuario(u)}>
                                  <Trash2 />
                                </Button>
                              </Dica>
                            )}
                          </td>
                        </motion.tr>
                      ))}
                    </AnimatePresence>
                    {usuarios !== null && visiveis.length === 0 && (
                      <tr><td colSpan={5} className="px-4 py-10 text-center text-muted-foreground">Ninguém encontrado.</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </Card>

            <Card>
              <h2 className="text-2xl">Histórico</h2>
              {historico.length === 0 ? (
                <p className="py-6 text-center text-sm text-muted-foreground">Nenhuma mudança de acesso ainda.</p>
              ) : (
                <ol className="flex flex-col">
                  <AnimatePresence initial={false}>
                    {historico.map((h) => (
                      <motion.li
                        key={`${h.em}-${h.alvo}-${h.acao}`}
                        initial={{ opacity: 0, x: -8 }}
                        animate={{ opacity: 1, x: 0 }}
                        className="flex flex-wrap items-baseline gap-x-4 gap-y-1 border-t border-border/70 px-2 py-3 text-sm transition-colors first:border-t-0 hover:bg-secondary/40"
                      >
                        <span className="w-32 shrink-0 text-xs text-muted-foreground">{quando(h.em)}</span>
                        <span><strong>{h.por}</strong> {textoEvento(h)}: <strong>{h.alvo}</strong></span>
                      </motion.li>
                    ))}
                  </AnimatePresence>
                </ol>
              )}
            </Card>
          </>
        )}
      </div>

      {/* ---------- senha provisória ---------- */}
      <Dialog open={senhaDe !== null} onOpenChange={(a) => !a && setSenhaDe(null)}>
        {senhaDe && (
          <DialogContent titulo={`Senha de ${senhaDe.alvo.nome}`}
            descricao="Senha provisória: a pessoa entra com ela e escolhe uma senha sua no primeiro acesso.">
            <form className="flex flex-col gap-4" onSubmit={(e) => {
              e.preventDefault();
              void executar(async () => {
                await api.definirSenhaProvisoria(senhaDe.alvo.id, senhaDe.senha);
                setSenhaDe(null);
                return `Senha provisória definida para ${senhaDe.alvo.nome}. Passe a senha para a pessoa.`;
              });
            }}>
              <div className="flex flex-col gap-2">
                <Label htmlFor="senha-provisoria">Senha provisória</Label>
                <Input id="senha-provisoria" required autoFocus autoComplete="off" value={senhaDe.senha}
                  onChange={(e) => setSenhaDe({ ...senhaDe, senha: e.target.value })} />
                <p className="text-xs text-muted-foreground">Pelo menos 8 caracteres, com letras e números.</p>
              </div>
              <div className="flex justify-end gap-2">
                <Button type="button" variant="ghost" onClick={() => setSenhaDe(null)}>Cancelar</Button>
                <Button type="submit" disabled={ocupado}><KeyRound /> Definir senha</Button>
              </div>
            </form>
          </DialogContent>
        )}
      </Dialog>

      {/* ---------- adicionar usuário ---------- */}
      <Dialog open={novoAberto} onOpenChange={setNovoAberto}>
        <DialogContent titulo="Adicionar usuário" className="max-h-[90vh] max-w-xl overflow-y-auto">
          <form onSubmit={cadastrar} className="flex flex-col gap-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="flex flex-col gap-2">
                <Label htmlFor="novo-email">E-mail</Label>
                <Input id="novo-email" type="email" required autoFocus placeholder="nome@empresa.com.br"
                  value={novo.email} onChange={(e) => setNovo({ ...novo, email: e.target.value })} />
              </div>
              <div className="flex flex-col gap-2">
                <Label htmlFor="novo-nome">Nome (opcional)</Label>
                <Input id="novo-nome" maxLength={200} value={novo.nome} onChange={(e) => setNovo({ ...novo, nome: e.target.value })} />
              </div>
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="novo-senha">Senha provisória (opcional)</Label>
              <Input id="novo-senha" type="text" autoComplete="off" value={novo.senha} aria-describedby="novo-senha-ajuda"
                onChange={(e) => setNovo({ ...novo, senha: e.target.value })} />
              <p id="novo-senha-ajuda" className="text-xs text-muted-foreground">
                A pessoa entra com ela e escolhe uma senha sua no primeiro acesso. Deixe vazio se ela entra pelo login da empresa.
              </p>
            </div>
            <div className="flex flex-col gap-2">
              <Label>Acesso</Label>
              <Segmentado<Perfil>
                rotulo="Acesso"
                valor={novo.perfil}
                aoMudar={(p) => setNovo({ ...novo, perfil: p })}
                opcoes={[
                  { valor: "usuario", rotulo: "Usuário comum" },
                  { valor: "admin", rotulo: "Admin" },
                ]}
              />
            </div>
            <div className="flex flex-col gap-2">
              <Label>Copiar de outro usuário <span className="font-normal text-muted-foreground">(opcional)</span></Label>
              <Select value="" onValueChange={(v) => {
                const o = (usuarios ?? []).find((x) => String(x.id) === v);
                if (o) {
                  setNovo({ ...novo, funcoes: o.funcoes, marcas: o.marcas, lojas: o.lojas });
                  toast.success(`Funções e lojas de ${o.nome} copiadas. Confira antes de adicionar.`);
                }
              }}>
                <SelectTrigger aria-label="Copiar de outro usuário"><SelectValue placeholder="Trazer as funções e lojas de…" /></SelectTrigger>
                <SelectContent>
                  {(usuarios ?? []).map((x) => <SelectItem key={x.id} value={String(x.id)}>{x.nome}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div className="flex flex-col gap-2">
              <Label>Funções</Label>
              <SelecaoMultipla placeholder="Escolher funções…" vazio="Nenhuma função cadastrada."
                opcoes={opcoesFuncoes} valores={novo.funcoes} aoMudar={(v) => setNovo({ ...novo, funcoes: v })} />
            </div>
            {temSubfuncao(novo.funcoes) && (
              <div className="flex flex-col gap-3 rounded-xl border border-border p-4">
                <span className="text-sm font-semibold">Subfunção <span className="font-normal text-muted-foreground">(lojas a que a pessoa tem acesso)</span></span>
                <EscolhaCobertura lojas={lojas} valor={novo} aoMudar={(c) => setNovo({ ...novo, ...c })} />
              </div>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="ghost" onClick={() => setNovoAberto(false)}>Cancelar</Button>
              <Button type="submit" disabled={ocupado}>Adicionar</Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      {/* ---------- espelhar outro usuário ---------- */}
      <Dialog open={espelho !== null} onOpenChange={(v) => !v && setEspelho(null)}>
        {espelho && (() => {
          const origem = (usuarios ?? []).find((x) => String(x.id) === espelho.de);
          const antes = resumo(espelho.alvo);
          const depois = origem ? resumo(origem) : null;
          return (
            <DialogContent titulo={`Espelhar outro usuário em ${espelho.alvo.nome}`} className="max-w-xl">
              <div className="flex flex-col gap-5">
                <div className="flex flex-col gap-2">
                  <Label>Copiar de</Label>
                  <Select value={espelho.de} onValueChange={(v) => setEspelho({ ...espelho, de: v })}>
                    <SelectTrigger aria-label="Copiar de"><SelectValue placeholder="Escolher a pessoa…" /></SelectTrigger>
                    <SelectContent>
                      {(usuarios ?? []).filter((x) => x.id !== espelho.alvo.id).map((x) => (
                        <SelectItem key={x.id} value={String(x.id)}>{x.nome}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  {[{ titulo: "Hoje", dados: antes, apagado: true }, { titulo: "Depois de espelhar", dados: depois, apagado: false }].map((c) => (
                    <div key={c.titulo} className={cn("flex flex-col gap-2 rounded-xl border p-3 text-sm",
                      c.apagado ? "border-border bg-muted/40" : "border-primary/30 bg-primary/5")}>
                      <span className="text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">{c.titulo}</span>
                      {c.dados ? (
                        <>
                          <span><span className="text-muted-foreground">Funções:</span> {c.dados.funcoes}</span>
                          <span><span className="text-muted-foreground">Lojas:</span> {c.dados.lojas}</span>
                        </>
                      ) : <span className="text-muted-foreground">Escolha a pessoa.</span>}
                    </div>
                  ))}
                </div>
                <p className="text-xs text-muted-foreground">O acesso (Usuário comum ou Admin) continua o mesmo.</p>
                <div className="flex justify-end gap-2">
                  <Button type="button" variant="ghost" onClick={() => setEspelho(null)}>Cancelar</Button>
                  <Button disabled={ocupado || !espelho.de} onClick={() => void espelhar()}><Copy /> Espelhar</Button>
                </div>
              </div>
            </DialogContent>
          );
        })()}
      </Dialog>

      {/* ---------- funções e subfunção da pessoa (painel lateral) ---------- */}
      <Dialog open={editando !== null} onOpenChange={(v) => !v && setEditando(null)}>
        {editando && (
          <SheetContent titulo={`${editando.parte === "funcoes" ? "Funções" : "Subfunção"} de ${editando.usuario.nome}`}>
            {editando.parte === "funcoes" ? (
              <div className="flex flex-col gap-2">
                <Label>Funções</Label>
                <SelecaoMultipla placeholder="Escolher funções…" vazio="Nenhuma função cadastrada."
                  opcoes={opcoesFuncoes} valores={editando.funcoes} aoMudar={(v) => setEditando({ ...editando, funcoes: v })} />
              </div>
            ) : (
              <div className="flex flex-col gap-3">
                <span className="text-sm font-semibold">Lojas <span className="font-normal text-muted-foreground">(a que a pessoa tem acesso)</span></span>
                <EscolhaCobertura lojas={lojas} valor={editando} aoMudar={(c) => setEditando({ ...editando, ...c })} />
              </div>
            )}
            <div className="mt-auto flex justify-end gap-2 border-t border-border pt-4">
              <Button variant="ghost" onClick={() => setEditando(null)}>Cancelar</Button>
              <Button variant="forte" disabled={ocupado} onClick={salvarEdicao}>Salvar</Button>
            </div>
          </SheetContent>
        )}
      </Dialog>

      {/* ---------- função: criar / editar ---------- */}
      <DialogoFuncao
        aberto={funcaoAberta !== null}
        funcao={funcaoAberta?.funcao}
        usuarios={usuarios ?? []}
        aoFechar={() => setFuncaoAberta(null)}
        aoSalvar={() => {
          setFuncaoAberta(null);
          void carregar();
        }}
      />

      {/* ---------- confirmações ---------- */}
      <Confirmacao
        aberto={removendo !== null}
        titulo={`Remover o acesso de ${removendo?.nome ?? ""}?`}
        texto="A pessoa não entra mais no sistema e sai de todas as funções. Os pedidos dela continuam no histórico. Para devolver o acesso, é só adicioná-la de novo."
        botao="Remover acesso"
        ocupado={ocupado}
        aoConfirmar={remover}
        aoFechar={() => setRemovendo(null)}
      />
      <Confirmacao
        aberto={apagandoUsuario !== null}
        titulo={`Apagar ${apagandoUsuario?.nome ?? ""}?`}
        texto="A pessoa some da lista e sai de todas as funções e lojas. Só dá para apagar quem não aparece em nenhum pedido; nesse caso, use Remover acesso. Se ela entrar de novo pelo login da empresa, volta como usuário novo, sem funções. Para impedir a entrada, use Remover acesso."
        botao="Apagar usuário"
        ocupado={ocupado}
        aoConfirmar={apagarUsuario}
        aoFechar={() => setApagandoUsuario(null)}
      />
      <Confirmacao
        aberto={apagandoFuncao !== null}
        titulo={`Apagar a função “${apagandoFuncao?.nome ?? ""}”?`}
        texto="As pessoas continuam no sistema; só a função deixa de existir. Funções em uso num processo não podem ser apagadas."
        botao="Apagar função"
        ocupado={ocupado}
        aoConfirmar={apagarFuncao}
        aoFechar={() => setApagandoFuncao(null)}
      />
    </TooltipProvider>
  );
}


// ---------------- funções ----------------

function ListaFuncoes({ funcoes, usuarios, nomePessoa, aoMudar, aoEditar, aoApagar }: {
  funcoes: Funcao[];
  usuarios: UsuarioAdmin[];
  nomePessoa: (login: string) => string;
  /** Recarrega as funções depois de salvar. */
  aoMudar: () => Promise<void>;
  aoEditar: (f: Funcao) => void;
  aoApagar: (f: Funcao) => void;
}) {
  // as pessoas só aparecem ao abrir a função (são muitas para ficar no cartão);
  // no painel, tirar e adicionar mexem num rascunho, gravado só no "Salvar"
  const [abertaId, setAbertaId] = useState<string | null>(null);
  const [membros, setMembros] = useState<string[]>([]);
  const [busca, setBusca] = useState("");
  const [adicionando, setAdicionando] = useState(false);
  const [salvando, setSalvando] = useState(false);
  const [tirar, setTirar] = useState<{ login: string; nome: string } | null>(null);
  const [confirmarSalvar, setConfirmarSalvar] = useState(false);
  const aberta = funcoes.find((f) => f.id === abertaId) ?? null;
  const entram = aberta ? membros.filter((m) => !aberta.membros.includes(m)).map(nomePessoa) : [];
  const saem = aberta ? aberta.membros.filter((m) => !membros.includes(m)).map(nomePessoa) : [];
  const termo = busca.trim().toLowerCase();
  const pessoas = membros
    .map((m) => ({ login: m, nome: nomePessoa(m) }))
    .sort((x, y) => x.nome.localeCompare(y.nome, "pt-BR"))
    .filter((x) => !termo || `${x.nome} ${x.login}`.toLowerCase().includes(termo));
  const foraDaFuncao = usuarios
    .filter((u) => !membros.includes(u.login))
    .sort((x, y) => x.nome.localeCompare(y.nome, "pt-BR"));
  const mudou = aberta !== null && (membros.length !== aberta.membros.length || membros.some((m) => !aberta.membros.includes(m)));
  const abrir = (f: Funcao) => { setBusca(""); setMembros(f.membros); setAbertaId(f.id); };

  const salvar = async () => {
    if (!aberta) return;
    setSalvando(true);
    try {
      await api.alterarFuncao(aberta.id, aberta.nome, membros, aberta.tem_subfuncao);
      await aoMudar();
      toast.success(`Pessoas de ${aberta.nome} salvas.`);
      setConfirmarSalvar(false);
      setAbertaId(null);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSalvando(false);
    }
  };

  if (!funcoes.length) {
    return (
      <Card className="items-center py-14 text-center text-sm text-muted-foreground">
        <Users className="size-8 text-muted-foreground/60" />
        Nenhuma função ainda.
      </Card>
    );
  }
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <AnimatePresence initial={false}>
          {funcoes.map((f, i) => (
            <motion.div key={f.id} layout initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0, transition: { delay: Math.min(i * 0.04, 0.3) } }} exit={{ opacity: 0, scale: 0.97 }}>
              <Card role="button" tabIndex={0} aria-label={`Ver as pessoas de ${f.nome}`}
                onClick={() => abrir(f)}
                onKeyDown={(e) => { if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); abrir(f); } }}
                className="group relative h-full cursor-pointer gap-3 transition-all duration-200 hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-[0_12px_28px_-16px_rgba(79,70,229,0.45)] focus-visible:outline-2 focus-visible:outline-primary">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="min-w-0 truncate text-lg font-semibold">{f.nome}</h3>
                  <div className="flex gap-1 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100" onClick={(e) => e.stopPropagation()}>
                    <Button variant="ghost" size="icon" aria-label={`Editar ${f.nome}`} onClick={() => aoEditar(f)}><Pencil /></Button>
                    <Button variant="ghost" size="icon" aria-label={`Apagar ${f.nome}`}
                      className="hover:bg-destructive/10 hover:text-destructive" onClick={() => aoApagar(f)}><Trash2 /></Button>
                  </div>
                </div>
                <div className="mt-auto flex items-center justify-between gap-2 text-xs text-muted-foreground">
                  <span className="flex min-w-0 flex-wrap items-center gap-2">
                    <span className="flex items-center gap-1.5 whitespace-nowrap"><Users className="size-3.5" />{f.membros.length} pessoa{f.membros.length === 1 ? "" : "s"}</span>
                    {f.tem_subfuncao && <Badge variant="outline" className="gap-1"><Store className="size-3" />Com subfunção</Badge>}
                  </span>
                </div>
              </Card>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      <Dialog open={aberta !== null} onOpenChange={(v) => !v && setAbertaId(null)}>
        {aberta && (
          <SheetContent titulo={
            <span className="flex min-w-0 items-center gap-2.5">
              <span className="inline-flex shrink-0 items-center gap-1 rounded-md bg-primary/10 px-2 py-1 text-[11px] font-semibold tracking-wider text-primary uppercase">
                <Users className="size-3.5" /> Função
              </span>
              <span className="truncate">{aberta.nome}</span>
            </span>
          }>
            <div className="flex items-center justify-between gap-2">
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                {membros.length} pessoa{membros.length === 1 ? "" : "s"}
                {aberta.tem_subfuncao && <Badge variant="outline" className="gap-1"><Store className="size-3" />Com subfunção</Badge>}
              </p>
              <Popover open={adicionando} onOpenChange={setAdicionando}>
                <PopoverTrigger asChild>
                  <Button variant="outline" size="sm"><UserPlus /> Adicionar pessoa</Button>
                </PopoverTrigger>
                <PopoverContent align="end" className="w-72 p-0">
                  <Command>
                    <CommandInput placeholder="Buscar pessoa…" />
                    <CommandList>
                      <CommandEmpty>Todo mundo já está nesta função.</CommandEmpty>
                      {foraDaFuncao.map((u) => (
                        <CommandItem key={u.login} value={`${u.nome} ${u.login}`}
                          onSelect={() => { setMembros((m) => [...m, u.login]); setAdicionando(false); }}>
                          <Avatar nome={u.nome} className="size-6 text-[10px]" />
                          <span className="min-w-0 flex-1 truncate">{u.nome}</span>
                        </CommandItem>
                      ))}
                    </CommandList>
                  </Command>
                </PopoverContent>
              </Popover>
            </div>
            {membros.length > 6 && (
              <div className="relative">
                <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input aria-label="Buscar pessoa" placeholder="Buscar pessoa" className="pl-9" value={busca} onChange={(e) => setBusca(e.target.value)} />
              </div>
            )}
            {membros.length === 0 ? (
              <p className="rounded-lg border border-dashed border-border py-8 text-center text-sm text-muted-foreground">Ninguém nesta função.</p>
            ) : (
              <ul className="-mx-2 flex min-h-0 flex-1 flex-col overflow-y-auto">
                <AnimatePresence initial={false}>
                  {pessoas.map((x) => (
                    <motion.li key={x.login} layout initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, x: 16 }}
                      className="flex items-center gap-3 rounded-lg px-2 py-2 text-sm transition-colors hover:bg-muted">
                      <Avatar nome={x.nome} className="size-8 text-xs" />
                      <div className="min-w-0 flex-1">
                        <div className="truncate font-medium">{x.nome}</div>
                        <div className="truncate text-xs text-muted-foreground">{x.login}</div>
                      </div>
                      <Button variant="ghost" size="icon" aria-label={`Tirar ${x.nome} de ${aberta.nome}`}
                        onClick={() => setTirar(x)}
                        className="text-muted-foreground hover:bg-destructive/10 hover:text-destructive">
                        <UserMinus />
                      </Button>
                    </motion.li>
                  ))}
                </AnimatePresence>
                {pessoas.length === 0 && <li className="py-6 text-center text-sm text-muted-foreground">Ninguém encontrado.</li>}
              </ul>
            )}
            <div className="mt-auto flex justify-end gap-2 border-t border-border pt-4">
              <Button variant="ghost" onClick={() => setAbertaId(null)}>Cancelar</Button>
              <Button disabled={salvando} onClick={() => (mudou ? setConfirmarSalvar(true) : setAbertaId(null))}>Salvar</Button>
            </div>
            <Confirmacao
              aberto={tirar !== null}
              titulo={`Tirar ${tirar?.nome ?? ""} de ${aberta.nome}?`}
              texto="A pessoa sai só desta função; continua no sistema e nas outras funções. A mudança só vale depois de Salvar."
              botao="Tirar da função"
              aoConfirmar={() => { if (tirar) setMembros((m) => m.filter((l) => l !== tirar.login)); setTirar(null); }}
              aoFechar={() => setTirar(null)}
            />
            <Confirmacao
              aberto={confirmarSalvar}
              titulo={`Salvar as alterações em ${aberta.nome}?`}
              texto={[
                entram.length ? `Entram: ${entram.join(", ")}.` : "",
                saem.length ? `Saem: ${saem.join(", ")}.` : "",
              ].filter(Boolean).join(" ")}
              botao="Salvar"
              perigo={false}
              ocupado={salvando}
              aoConfirmar={() => void salvar()}
              aoFechar={() => setConfirmarSalvar(false)}
            />
          </SheetContent>
        )}
      </Dialog>
    </>
  );
}

// ---------------- subfunções (lojas por marca) ----------------

function ListaSubfuncoes({ lojas, usuarios, novaAberta, aoFecharNova, aoMudar }: {
  lojas: Loja[];
  usuarios: UsuarioAdmin[];
  novaAberta: boolean;
  aoFecharNova: () => void;
  aoMudar: () => void;
}) {
  const [nova, setNova] = useState({ nome: "", marca: "" });
  /** Loja em edição (null = cadastrando uma nova pelo botão do topo). */
  const [editando, setEditando] = useState<Loja | null>(null);
  const [apagando, setApagando] = useState<Loja | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const marcas = [...new Set(lojas.map((l) => l.marca))];
  /** Quantas pessoas têm acesso à loja (pela marca inteira ou avulsa). */
  const pessoas = (l: Loja) => usuarios.filter((u) => u.marcas.includes(l.marca) || u.lojas.includes(l.id)).length;

  const abrirEdicao = (l: Loja) => { setNova({ nome: l.nome, marca: l.marca }); setEditando(l); };
  const fecharFormulario = () => { setNova({ nome: "", marca: "" }); setEditando(null); aoFecharNova(); };

  const criar = async (e: FormEvent) => {
    e.preventDefault();
    setOcupado(true);
    try {
      const l = editando
        ? await api.editarLoja(editando.id, nova.nome.trim(), nova.marca)
        : await api.criarLoja(nova.nome.trim(), nova.marca);
      toast.success(editando ? `Loja ${l.nome} salva.` : `Loja ${l.nome} adicionada em ${l.marca}.`);
      fecharFormulario();
      aoMudar();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setOcupado(false);
    }
  };

  const apagar = async () => {
    if (!apagando) return;
    setOcupado(true);
    try {
      await api.apagarLoja(apagando.id);
      toast.success(`Loja ${apagando.nome} apagada.`);
      setApagando(null);
      aoMudar();
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setOcupado(false);
    }
  };

  return (
    <>
      <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
        {marcas.map((m, i) => {
          const daMarca = lojas.filter((l) => l.marca === m);
          return (
            <motion.div key={m} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0, transition: { delay: Math.min(i * 0.05, 0.3) } }}>
              <Card className="h-full gap-3">
                <div className="flex items-baseline justify-between gap-2">
                  <h3 className="text-lg font-semibold">{m}</h3>
                  <span className="text-xs text-muted-foreground">{daMarca.length} loja{daMarca.length === 1 ? "" : "s"}</span>
                </div>
                <ul className="flex flex-col">
                  {daMarca.map((l) => {
                    const n = pessoas(l);
                    return (
                      <li key={l.id} className="group flex items-center gap-3 border-t border-border/70 py-2 text-sm first:border-t-0">
                        <span className="min-w-0 flex-1">
                          <span className="block truncate">{l.nome}</span>
                          {l.origem === "bpm" && <span className="block text-xs text-primary">Criada no BPM</span>}
                        </span>
                        <span className="shrink-0 text-xs text-muted-foreground">{n ? `${n} pessoa${n === 1 ? "" : "s"}` : ""}</span>
                        <span className="flex shrink-0 gap-0.5 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
                          <Button variant="ghost" size="icon" aria-label={`Editar ${l.nome}`}
                            className="size-7 text-muted-foreground hover:bg-primary/10 hover:text-primary"
                            onClick={() => abrirEdicao(l)}>
                            <Pencil />
                          </Button>
                          <Button variant="ghost" size="icon" aria-label={`Apagar ${l.nome}`}
                            className="size-7 text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                            onClick={() => setApagando(l)}>
                            <Trash2 />
                          </Button>
                        </span>
                      </li>
                    );
                  })}
                </ul>
              </Card>
            </motion.div>
          );
        })}
      </div>

      <Dialog open={novaAberta || editando !== null} onOpenChange={(v) => !v && fecharFormulario()}>
        <DialogContent titulo={editando ? "Editar subfunção" : "Nova subfunção"} className="max-w-lg">
          <form onSubmit={criar} className="flex flex-col gap-5">
            <div className="flex flex-col gap-2">
              <Label htmlFor="loja-nome">Nome da loja</Label>
              <Input id="loja-nome" required autoFocus maxLength={80} placeholder="Ex.: Alfa Centro"
                value={nova.nome} onChange={(e) => setNova({ ...nova, nome: e.target.value })} />
            </div>
            <div className="flex flex-col gap-2">
              <Label>Marca</Label>
              <div className="flex flex-wrap gap-2">
                {marcas.map((m) => (
                  <button key={m} type="button" aria-pressed={nova.marca === m} onClick={() => setNova({ ...nova, marca: m })}
                    className={cn("h-9 rounded-full border px-4 text-sm font-medium transition-colors",
                      nova.marca === m ? "border-primary bg-primary/5 text-primary" : "border-border bg-card hover:border-primary/50")}>
                    {m}
                  </button>
                ))}
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="ghost" onClick={fecharFormulario}>Cancelar</Button>
              <Button type="submit" disabled={ocupado || !nova.marca}>{editando ? "Salvar" : "Adicionar loja"}</Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Confirmacao
        aberto={apagando !== null}
        titulo={`Apagar a loja ${apagando?.nome ?? ""}?`}
        texto="Ela sai da lista e das subfunções de quem tem a marca inteira. Só dá para apagar se ninguém tiver a loja escolhida como avulsa. Nada muda no sistema da empresa."
        botao="Apagar loja"
        ocupado={ocupado}
        aoConfirmar={apagar}
        aoFechar={() => setApagando(null)}
      />
    </>
  );
}
