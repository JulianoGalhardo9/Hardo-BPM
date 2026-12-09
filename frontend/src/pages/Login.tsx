import { motion, useMotionTemplate, useMotionValue, useReducedMotion, useSpring, useTransform, type MotionValue } from "motion/react";
import { ArrowRight, Check, CircleAlert, GitBranch, KeyRound, LoaderCircle, Play, Users, Zap } from "lucide-react";
import { useEffect, useState, type FormEvent, type MouseEvent, type ReactNode } from "react";
import { api, type ConfigLogin, type Usuario } from "../api";
import { FaixaAmbiente } from "../components/FaixaAmbiente";
import { Marca } from "../components/Marca";
import { Input, Label } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface Props {
  erroInicial: string | null;
  aoEntrar: (u: Usuario) => void;
}

const SUAVE = [0.22, 1, 0.36, 1] as const;
const MOLA = { stiffness: 120, damping: 20, mass: 0.4 };

/** Peça do fundo: se desloca com o mouse (quanto maior a profundidade, mais anda) e levanta ao passar o mouse. */
function Flutuante({ mx, my, profundidade, atraso, className, children }: {
  mx: MotionValue<number>; my: MotionValue<number>; profundidade: number; atraso: number; className: string; children: ReactNode;
}) {
  const x = useTransform(mx, (v) => v * profundidade * 60);
  const y = useTransform(my, (v) => v * profundidade * 60);
  return (
    <motion.div style={{ x, y }} className={cn("absolute hidden lg:block", className)}>
      <motion.div
        initial={{ opacity: 0, scale: 0.9, y: 12 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ delay: atraso, duration: 0.6, ease: SUAVE }}
        whileHover={{ y: -6, scale: 1.05 }}
        className="cursor-default rounded-xl border border-zinc-200/80 bg-white/85 shadow-lg shadow-zinc-900/[0.06] backdrop-blur transition-[box-shadow,border-color] duration-300 hover:border-indigo-300 hover:shadow-xl hover:shadow-indigo-500/15"
      >
        {children}
      </motion.div>
    </motion.div>
  );
}

export default function Login({ erroInicial, aoEntrar }: Props) {
  const [config, setConfig] = useState<ConfigLogin | null>(null);
  const [erro, setErro] = useState<string | null>(erroInicial);
  const [login, setLogin] = useState("");
  const [entrando, setEntrando] = useState(false);
  const parado = useReducedMotion();

  // posição do mouse na tela (-0.5 a 0.5) e em pixels, para a luz que acompanha o cursor
  const mxBruto = useMotionValue(0);
  const myBruto = useMotionValue(0);
  const mx = useSpring(mxBruto, MOLA);
  const my = useSpring(myBruto, MOLA);
  const px = useMotionValue(-1000);
  const py = useMotionValue(-1000);
  const luz = useMotionTemplate`radial-gradient(520px circle at ${px}px ${py}px, rgb(99 102 241 / 0.13), transparent 70%)`;

  // inclinação do cartão
  const rx = useSpring(useMotionValue(0), MOLA);
  const ry = useSpring(useMotionValue(0), MOLA);

  useEffect(() => {
    api.configLogin().then(setConfig).catch(() => setErro("Servidor indisponível."));
  }, []);

  const mover = (e: MouseEvent) => {
    px.set(e.clientX);
    py.set(e.clientY);
    if (parado) return;
    mxBruto.set(e.clientX / window.innerWidth - 0.5);
    myBruto.set(e.clientY / window.innerHeight - 0.5);
  };
  const inclinar = (e: MouseEvent<HTMLDivElement>) => {
    if (parado) return;
    const r = e.currentTarget.getBoundingClientRect();
    ry.set(((e.clientX - r.left) / r.width - 0.5) * 8);
    rx.set(-((e.clientY - r.top) / r.height - 0.5) * 8);
  };
  const soltar = () => { rx.set(0); ry.set(0); };

  const entrarDev = async (e: FormEvent) => {
    e.preventDefault();
    setEntrando(true);
    try {
      aoEntrar(await api.devLogin(login));
    } catch (err) {
      setErro((err as Error).message);
      setEntrando(false);
    }
  };

  // modo produção (no protótipo): o login fica como será de verdade, sem a cara de teste
  const producao = config?.ambiente === "prod";

  return (
    <>
    <FaixaAmbiente />
    <main onMouseMove={mover}
      className="relative flex min-h-[calc(100dvh-var(--faixa,0px))] items-center justify-center overflow-hidden bg-zinc-50 px-4 py-12 [perspective:1200px]">
      {/* fundo: grade, luz que segue o mouse e o fluxo ligando as peças */}
      <div aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,rgb(0_0_0/0.04)_1px,transparent_1px),linear-gradient(to_bottom,rgb(0_0_0/0.04)_1px,transparent_1px)] bg-[size:56px_56px] [mask-image:radial-gradient(ellipse_at_center,black_20%,transparent_80%)]" />
      <motion.div aria-hidden="true" style={{ background: luz }} className="pointer-events-none absolute inset-0" />
      <svg aria-hidden="true" className="pointer-events-none absolute inset-0 hidden size-full lg:block" viewBox="0 0 1440 900" preserveAspectRatio="none">
        {[
          "M 230 210 C 420 180, 520 330, 640 380",
          "M 800 380 C 930 300, 1060 200, 1210 190",
          "M 640 540 C 480 600, 360 690, 240 700",
          "M 800 540 C 960 620, 1080 700, 1200 690",
        ].map((d, i) => (
          <motion.path key={d} d={d} fill="none" stroke="rgb(99 102 241 / 0.35)" strokeWidth="1.5" strokeDasharray="6 8"
            initial={{ pathLength: 0, opacity: 0 }} animate={{ pathLength: 1, opacity: 1, strokeDashoffset: [0, -56] }}
            transition={{ pathLength: { delay: 0.4 + i * 0.15, duration: 1.2, ease: SUAVE }, opacity: { delay: 0.4 + i * 0.15 },
              strokeDashoffset: { duration: 3, repeat: Infinity, ease: "linear" } }} />
        ))}
      </svg>

      {/* peças do processo, em volta do cartão */}
      <Flutuante mx={mx} my={my} profundidade={0.9} atraso={0.2} className="top-[17%] left-[9%] -rotate-3">
        <div className="flex items-center gap-2.5 px-3.5 py-2.5">
          <span className="flex size-7 items-center justify-center rounded-full bg-emerald-500 text-white"><Play className="size-3.5 fill-current" /></span>
          <span className="text-sm font-medium text-zinc-700">Pedido enviado</span>
        </div>
      </Flutuante>
      <Flutuante mx={mx} my={my} profundidade={-0.6} atraso={0.3} className="top-[15%] right-[10%] rotate-2">
        <div className="flex flex-col gap-1.5 px-4 py-3">
          <span className="flex items-center gap-2">
            <span className="rounded-md bg-indigo-50 px-1.5 py-0.5 text-[11px] font-bold text-indigo-600">FIN.01</span>
            <span className="font-mono text-xs text-zinc-500">#510042</span>
          </span>
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-700">
            <span className="relative flex size-2"><span className="absolute inset-0 animate-ping rounded-full bg-indigo-400" /><span className="relative size-2 rounded-full bg-indigo-500" /></span>
            Em andamento
          </span>
        </div>
      </Flutuante>
      <Flutuante mx={mx} my={my} profundidade={1.3} atraso={0.4} className="top-[44%] left-[16%] rotate-6">
        <div className="flex size-14 items-center justify-center">
          <GitBranch className="size-6 text-amber-500" />
        </div>
      </Flutuante>
      <Flutuante mx={mx} my={my} profundidade={-1.1} atraso={0.45} className="top-[46%] right-[15%] -rotate-6">
        <div className="flex items-center gap-2.5 px-3.5 py-2.5">
          <span className="flex size-7 items-center justify-center rounded-lg bg-indigo-600 text-white"><Check className="size-4" strokeWidth={3} /></span>
          <span className="flex flex-col leading-tight">
            <span className="text-sm font-medium text-zinc-800">Aprovado</span>
            <span className="text-[11px] text-zinc-500">há 2 min</span>
          </span>
        </div>
      </Flutuante>
      <Flutuante mx={mx} my={my} profundidade={0.7} atraso={0.55} className="bottom-[16%] left-[11%] rotate-2">
        <div className="flex items-center gap-2.5 px-3.5 py-2.5">
          <span className="flex size-7 items-center justify-center rounded-lg bg-violet-100 text-violet-600"><Zap className="size-4" /></span>
          <span className="text-sm font-medium text-zinc-700">Automação concluída</span>
        </div>
      </Flutuante>
      <Flutuante mx={mx} my={my} profundidade={-0.8} atraso={0.6} className="right-[11%] bottom-[17%] -rotate-2">
        <div className="flex items-center gap-3 px-3.5 py-2.5">
          <span className="flex -space-x-2">
            {["bg-indigo-500", "bg-sky-500", "bg-emerald-500"].map((c, i) => (
              <span key={c} className={cn("flex size-7 items-center justify-center rounded-full text-[10px] font-semibold text-white ring-2 ring-white", c)}>
                {["AR", "BC", "JS"][i]}
              </span>
            ))}
          </span>
          <span className="inline-flex items-center gap-1.5 text-sm font-medium text-zinc-700"><Users className="size-4 text-zinc-400" /> Gerência</span>
        </div>
      </Flutuante>

      {/* ---------- cartão do login ---------- */}
      <motion.section
        onMouseMove={inclinar}
        onMouseLeave={soltar}
        style={{ rotateX: rx, rotateY: ry, transformStyle: "preserve-3d" }}
        initial={{ opacity: 0, y: 20, scale: 0.97 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.55, ease: SUAVE }}
        className="group/cartao relative w-full max-w-[400px]"
      >
        {/* borda com brilho que aparece ao passar o mouse */}
        <div aria-hidden="true"
          className="absolute -inset-px rounded-[20px] bg-gradient-to-br from-indigo-400/0 via-indigo-400/0 to-violet-400/0 opacity-0 blur-[2px] transition-all duration-500 group-hover/cartao:from-indigo-400/60 group-hover/cartao:to-violet-400/50 group-hover/cartao:opacity-100" />
        <div className="relative flex flex-col gap-6 rounded-[20px] border border-zinc-200 bg-white/95 p-8 shadow-2xl shadow-zinc-900/10 backdrop-blur-xl transition-shadow duration-500 group-hover/cartao:shadow-indigo-500/10">
          <div className="flex flex-col items-center gap-4 text-center">
            <motion.span whileHover={{ rotate: -8, scale: 1.08 }} transition={{ type: "spring", stiffness: 400, damping: 15 }}>
              <Marca compacta className="[&>img]:size-11 [&>img]:rounded-xl" />
            </motion.span>
            <div className="flex flex-col gap-1">
              <h1 className="text-2xl font-semibold tracking-tight text-zinc-900">Acesse o Hardo BPM</h1>
              <p className="text-sm text-muted-foreground">Use a sua conta da empresa.</p>
            </div>
          </div>

          {erro && (
            <motion.p role="alert" initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }}
              className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2.5 text-sm text-destructive">
              <CircleAlert className="mt-0.5 size-4 shrink-0" /> {erro}
            </motion.p>
          )}

          {config?.okta && (
            <Button asChild size="lg" className="group h-12 w-full overflow-hidden">
              <a href="/auth/login" className="relative">
                <span aria-hidden="true" className="absolute inset-y-0 -left-1/2 w-1/3 -skew-x-12 bg-white/25 transition-transform duration-700 group-hover:translate-x-[450%]" />
                <KeyRound /> Entrar com Okta
                <ArrowRight className="transition-transform group-hover:translate-x-1" />
              </a>
            </Button>
          )}
          {config && !config.okta && !producao && (
            <p className="rounded-lg bg-zinc-100 px-3 py-2.5 text-center text-sm text-muted-foreground">O login pelo Okta ainda não foi configurado.</p>
          )}
          {!config && !erro && (
            <div className="flex justify-center py-2 text-muted-foreground"><LoaderCircle className="size-5 animate-spin" /></div>
          )}

          {config?.dev_login && (
            <form onSubmit={entrarDev} className="flex flex-col gap-4">
              {!producao && (
                <div className="flex items-center gap-3 text-xs font-medium text-muted-foreground">
                  <span className="h-px flex-1 bg-border" />
                  Login de desenvolvimento
                  <span className="h-px flex-1 bg-border" />
                </div>
              )}
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="login-dev">{producao ? "Usuário" : "Login"}</Label>
                <Input id="login-dev" required autoFocus autoComplete="username" placeholder={producao ? "seu.usuario" : "ex.: ana.ribeiro"}
                  value={login} onChange={(e) => setLogin(e.target.value)} />
              </div>
              <Button type="submit" size="lg" variant={config.okta ? "outline" : "default"} className="group relative h-12 w-full overflow-hidden" disabled={entrando}>
                {!config.okta && (
                  <span aria-hidden="true" className="absolute inset-y-0 -left-1/2 w-1/3 -skew-x-12 bg-white/25 transition-transform duration-700 group-hover:translate-x-[450%]" />
                )}
                {entrando && <LoaderCircle className="animate-spin" />}
                Entrar
                {!entrando && <ArrowRight className="transition-transform group-hover:translate-x-1" />}
              </Button>
            </form>
          )}
        </div>
      </motion.section>
    </main>
    </>
  );
}
