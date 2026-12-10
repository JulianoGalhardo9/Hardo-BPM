import { AnimatePresence, motion } from "motion/react";
import {
  Activity,
  Briefcase,
  ChevronsLeft,
  ClipboardList,
  Mail,
  FileSearch,
  Database,
  LayoutGrid,
  ListChecks,
  KeyRound,
  LogOut,
  MonitorCheck,
  Search,
  Settings,
  Settings2,
  Users,
  Workflow,
  Wrench,
} from "lucide-react";
import { Suspense, useEffect, useState } from "react";
import { Link, NavLink, useLocation, useNavigate, useOutlet } from "react-router-dom";
import { api, type Usuario } from "@/api";
import { BuscaRapida, type ItemNavegacao } from "@/components/BuscaRapida";
import { FaixaAmbiente, trocarModo, useAmbiente } from "@/components/FaixaAmbiente";
import { SinoAvisos } from "@/components/SinoAvisos";
import { Marca } from "@/components/Marca";
import {
  Dica,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  TooltipProvider,
} from "@/components/ui/sobreposicoes";
import { cn } from "@/lib/utils";

type Item = ItemNavegacao & { contagem?: number; fim?: boolean };


function lerRecolhido() {
  try {
    return localStorage.getItem("bpm.menu-recolhido") === "1";
  } catch {
    return false;
  }
}

function ItemMenu({ item, recolhido }: { item: Item; recolhido: boolean }) {
  const link = (
    <NavLink
      to={item.para}
      end={item.fim}
      className={({ isActive }) =>
        cn(
          "group relative flex h-10 items-center gap-3 rounded-lg px-3 text-sm transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40",
          isActive ? "font-semibold text-secondary-foreground" : "text-foreground/70 hover:bg-muted hover:text-foreground",
          recolhido && "justify-center px-0",
        )
      }
    >
      {({ isActive }) => (
        <>
          {isActive && (
            <motion.span
              layoutId="menu-ativo"
              className="absolute inset-0 rounded-lg bg-secondary"
              transition={{ type: "spring", stiffness: 500, damping: 40 }}
            />
          )}
          <item.icone className="relative size-[18px] shrink-0" strokeWidth={1.75} />
          {!recolhido && <span className="relative flex-1 truncate">{item.rotulo}</span>}
          {!!item.contagem && (
            <motion.span
              initial={{ scale: 0 }}
              animate={{ scale: 1 }}
              className={cn(
                "relative flex min-w-5 items-center justify-center bg-destructive px-1.5 text-[11px] font-semibold text-white rounded-md",
                recolhido && "absolute top-1 right-2 h-4 min-w-4 px-1 text-[10px]",
              )}
            >
              {item.contagem}
            </motion.span>
          )}
        </>
      )}
    </NavLink>
  );
  return recolhido ? <Dica texto={item.rotulo}>{link}</Dica> : link;
}

export default function Layout({ usuario, aoSair }: { usuario: Usuario; aoSair: () => void }) {
  const local = useLocation();
  const saida = useOutlet();
  const [tarefas, setTarefas] = useState(0);
  const [recolhido, setRecolhido] = useState(lerRecolhido);
  const [busca, setBusca] = useState(false);

  useEffect(() => {
    const atualizar = () => api.minhasTarefas().then((t) => setTarefas(t.filter((x) => !x.pegada_por || x.pegada_por_mim).length)).catch(() => undefined);
    atualizar();
    window.addEventListener("bpm:tarefas-mudaram", atualizar);
    return () => window.removeEventListener("bpm:tarefas-mudaram", atualizar);
  }, [local.pathname]);

  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setBusca((v) => !v);
      }
    };
    window.addEventListener("keydown", tecla);
    return () => window.removeEventListener("keydown", tecla);
  }, []);

  const alternarMenu = () =>
    setRecolhido((v) => {
      try {
        localStorage.setItem("bpm.menu-recolhido", v ? "0" : "1");
      } catch {
        /* sem armazenamento: só nesta sessão */
      }
      return !v;
    });

  // modo produção do protótipo: a tela fica como a de quem usa, sem a Administração
  const ambiente = useAmbiente();
  const verAdmin = usuario.eh_dev && !(ambiente?.ambiente === "prod" && ambiente.podeTrocar);
  const naAdmin = verAdmin && local.pathname.startsWith("/admin");
  const navegar = useNavigate();
  useEffect(() => {
    if (ambiente && !verAdmin && local.pathname.startsWith("/admin")) navegar("/processos", { replace: true });
  }, [ambiente, verAdmin, local.pathname, navegar]);
  const workspace: Item[] = [
    { rotulo: "Processos", para: "/processos", icone: LayoutGrid },
    { rotulo: "Pendências", para: "/tarefas", icone: ListChecks, contagem: tarefas },
    { rotulo: "Acompanhar", para: "/acompanhar", icone: Activity },
  ];
  const admin: Item[] = [
    { rotulo: "Protocolos", para: "/admin/protocolos", icone: FileSearch },
    { rotulo: "Usuários", para: "/admin/usuarios", icone: Users },
    { rotulo: "Construtor", para: "/admin/construtor", icone: Workflow },
    { rotulo: "Fontes de dados", para: "/admin/catalogo", icone: Database },
    { rotulo: "E-mails", para: "/admin/emails", icone: Mail },
    { rotulo: "Log de acessos", para: "/admin/acessos", icone: ClipboardList },
  ];
  const itens = naAdmin ? admin : workspace;
  const telas: ItemNavegacao[] = verAdmin ? [...workspace, ...admin] : workspace;

  // engrenagem: trocar o modo (só admin, só em desenvolvimento) e sair
  const emProducao = ambiente?.ambiente === "prod";
  const menuUsuario = (compacto: boolean) => (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          className={cn(
            "group flex h-11 w-full items-center gap-3 rounded-lg px-3 text-left text-sm font-medium text-muted-foreground transition-colors outline-none hover:bg-muted hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/40",
            compacto && "justify-center px-0",
          )}
          aria-label={`Configurações · ${usuario.nome}`}
          title={compacto ? usuario.nome : undefined}
        >
          {/* gira num span (não no svg) e fica girada com o menu aberto: o Radix tira o hover
              da página enquanto o menu está aberto, e a engrenagem voltava e girava de novo */}
          <span className="inline-flex shrink-0 transition-transform duration-500 ease-out will-change-transform group-hover:rotate-180 group-data-[state=open]:rotate-180 motion-reduce:transition-none">
            <Settings className="size-5" />
          </span>
          {!compacto && (
            <span className="flex min-w-0 flex-col leading-tight">
              <span>Configurações</span>
              <span className="truncate text-xs font-normal text-muted-foreground/80">{usuario.nome}</span>
            </span>
          )}
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent side={compacto ? "bottom" : "top"} align={compacto ? "end" : "start"} className="w-64">
        {usuario.eh_dev && ambiente?.podeTrocar && (
          <>
            <DropdownMenuItem onSelect={() => void trocarModo(emProducao ? "dev" : "prod")}>
              {emProducao ? <><Wrench /> Homologação/Admin</> : <><MonitorCheck /> Produção</>}
            </DropdownMenuItem>
            <DropdownMenuSeparator />
          </>
        )}
        {usuario.tem_senha && (
          <DropdownMenuItem onSelect={() => navegar("/conta/senha")}>
            <KeyRound /> Trocar senha
          </DropdownMenuItem>
        )}
        <DropdownMenuItem onSelect={aoSair}>
          <LogOut /> Sair
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );

  return (
    <TooltipProvider delayDuration={200}>
      <FaixaAmbiente trocavel={usuario.eh_dev} />
      <div className="flex min-h-[calc(100vh-var(--faixa,0px))] bg-background">
        {/* ---------- menu lateral (computador) ---------- */}
        <motion.aside
          initial={false}
          animate={{ width: recolhido ? 76 : 256 }}
          transition={{ type: "spring", stiffness: 400, damping: 40 }}
          className="sticky top-[var(--faixa,0px)] hidden h-[calc(100vh-var(--faixa,0px))] shrink-0 flex-col overflow-hidden border-r border-border bg-card md:flex"
        >
          <div className={cn("flex h-16 items-center justify-between px-5 pr-3", recolhido && "justify-center px-0")}>
            <Link to={naAdmin ? "/admin" : "/processos"} aria-label="Ir para a tela inicial">
              <Marca compacta={recolhido} />
            </Link>
            {!recolhido && <SinoAvisos lado="bottom" />}
          </div>
          {recolhido && <div className="mb-2 flex justify-center"><SinoAvisos lado="right" /></div>}

          {verAdmin && !recolhido && (
            <div className="mx-4 mb-4 grid grid-cols-2 bg-muted p-1 rounded-xl">
              {[
                { rotulo: "Workspace", para: "/processos", ativo: !naAdmin },
                { rotulo: "Administração", para: "/admin", ativo: naAdmin },
              ].map((e) => (
                <Link key={e.para} to={e.para} aria-current={e.ativo ? "page" : undefined}
                  className={cn("relative py-1.5 text-center text-[13px] font-medium transition-colors", e.ativo ? "text-foreground" : "text-muted-foreground hover:text-foreground")}>
                  {e.ativo && (
                    <motion.span layoutId="espaco-ativo" className="absolute inset-0 bg-card shadow-sm ring-1 ring-black/5 rounded-lg"
                      transition={{ type: "spring", stiffness: 500, damping: 40 }} />
                  )}
                  <span className="relative">{e.rotulo}</span>
                </Link>
              ))}
            </div>
          )}



          <nav aria-label="Menu principal" className="flex flex-1 flex-col gap-0.5 px-3">
            {itens.map((i) => <ItemMenu key={i.para} item={i} recolhido={recolhido} />)}
            {verAdmin && recolhido && (
              <ItemMenu recolhido item={naAdmin
                ? { rotulo: "Ir para o Workspace", para: "/processos", icone: Briefcase }
                : { rotulo: "Ir para a Administração", para: "/admin", icone: Settings2 }} />
            )}
          </nav>

          <div className="flex flex-col gap-1 border-t border-border p-3">
            {menuUsuario(recolhido)}
            <button
              type="button"
              onClick={alternarMenu}
              className={cn("flex h-11 items-center gap-3 rounded-lg px-3 text-sm font-medium text-muted-foreground transition-all hover:bg-muted hover:text-foreground", recolhido && "justify-center px-0")}
              aria-label={recolhido ? "Expandir menu" : "Recolher menu"}
            >
              <ChevronsLeft className={cn("size-5 transition-transform duration-300", recolhido && "rotate-180")} />
              {!recolhido && "Recolher"}
            </button>
          </div>
        </motion.aside>

        <div className="flex min-w-0 flex-1 flex-col">
          {/* ---------- topo (celular) ---------- */}
          <header className="sticky top-[var(--faixa,0px)] z-30 flex h-14 items-center justify-between border-b border-border bg-card/95 px-4 backdrop-blur md:hidden">
            <Link to="/processos" aria-label="Ir para a tela inicial"><Marca /></Link>
            <div className="flex items-center gap-1">
              <SinoAvisos />
              <button type="button" className="p-2" aria-label="Busca rápida" onClick={() => setBusca(true)}>
                <Search className="size-5" />
              </button>
              <div>{menuUsuario(true)}</div>
            </div>
          </header>

          <main className="flex-1 px-4 py-6 pb-24 md:px-10 md:py-10 md:pb-10">
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={`${local.pathname}-${ambiente?.ambiente ?? ""}`} // trocar o modo recarrega a tela
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -6 }}
                transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
                className="conteudo-interno mx-auto"
              >
                <Suspense fallback={null}>{saida}</Suspense>
              </motion.div>
            </AnimatePresence>
          </main>

          {/* ---------- navegação embaixo (celular) ---------- */}
          <nav aria-label="Navegação" className="fixed inset-x-0 bottom-0 z-30 grid border-t border-border bg-card/95 backdrop-blur md:hidden"
            style={{ gridTemplateColumns: `repeat(${Math.min(itens.length, 4)}, minmax(0, 1fr))` }}>
            {itens.slice(0, 4).map((i) => (
              <NavLink key={i.para} to={i.para} end={i.fim}
                className={({ isActive }) => cn("relative flex flex-col items-center gap-1 py-2.5 text-[11px]", isActive ? "font-semibold text-foreground" : "text-muted-foreground")}>
                {({ isActive }) => (
                  <>
                    {isActive && <motion.span layoutId="nav-baixo" className="absolute inset-x-6 top-0 h-0.5 bg-primary" />}
                    <i.icone className="size-5" strokeWidth={1.75} />
                    {i.rotulo}
                    {!!i.contagem && <span className="absolute top-1.5 right-[28%] min-w-4 bg-destructive px-1 text-[10px] text-white rounded-md">{i.contagem}</span>}
                  </>
                )}
              </NavLink>
            ))}
          </nav>
        </div>
      </div>
      <BuscaRapida aberta={busca} aoMudar={setBusca} telas={telas} />
    </TooltipProvider>
  );
}

