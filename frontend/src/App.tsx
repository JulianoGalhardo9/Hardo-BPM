import { lazy, useCallback, useEffect, useState } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { api, NaoAutenticado, type Usuario } from "./api";
import Layout from "./components/Layout";
import { Avisos } from "./components/ui/avisos";
import Acompanhar from "./pages/Acompanhar";
import Preencher, { limparRascunhos } from "./pages/Preencher";
import Processos from "./pages/Processos";
import Login from "./pages/Login";
import MinhasTarefas from "./pages/MinhasTarefas";
import PedidoDetalhe from "./pages/PedidoDetalhe";
import TrocarSenha from "./pages/TrocarSenha";

// Administração só é baixada por quem a abre (leva o bpmn-js, que é grande)
const ConstrutorEditor = lazy(() => import("./pages/ConstrutorEditor"));
const ConstrutorLista = lazy(() => import("./pages/ConstrutorLista"));
const Emails = lazy(() => import("./pages/Emails"));
const LogAcessos = lazy(() => import("./pages/LogAcessos"));
const Protocolos = lazy(() => import("./pages/Protocolos"));
const ProtocoloSuporte = lazy(() => import("./pages/ProtocoloSuporte"));
const Usuarios = lazy(() => import("./pages/Usuarios"));
const Fontes = lazy(() => import("./pages/Fontes"));

export default function App() {
  const [usuario, setUsuario] = useState<Usuario | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    setCarregando(true);
    setErro(null);
    try {
      setUsuario(await api.me());
    } catch (e) {
      setUsuario(null);
      if (!(e instanceof NaoAutenticado)) setErro("Não foi possível falar com o servidor.");
    } finally {
      setCarregando(false);
    }
  }, []);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const sair = async () => {
    await api.logout();
    limparRascunhos();
    setUsuario(null);
  };

  if (carregando) return null;
  if (!usuario) return <Login erroInicial={erro} aoEntrar={setUsuario} />;
  // senha provisória (definida por um admin): troca antes de usar o sistema
  if (usuario.trocar_senha) {
    return (
      <>
        <Avisos />
        <TrocarSenha usuario={usuario} obrigatoria aoTrocar={setUsuario} aoSair={() => void sair()} />
      </>
    );
  }

  return (
    <>
    <Avisos />
    <Routes>
      <Route element={<Layout usuario={usuario} aoSair={sair} />}>
        <Route index element={<Navigate to="/processos" replace />} />
        <Route path="processos" element={<Processos usuario={usuario} />} />
        <Route path="processos/:codigo" element={<Preencher login={usuario.login} />} />
        <Route path="tarefas" element={<MinhasTarefas />} />
        <Route path="tarefas/:protocolo" element={<PedidoDetalhe modo="tarefa" />} />
        <Route path="acompanhar" element={<Acompanhar />} />
        <Route path="pedidos/:protocolo" element={<PedidoDetalhe />} />
        <Route path="conta/senha" element={<TrocarSenha usuario={usuario} aoTrocar={setUsuario} />} />
        {usuario.eh_dev && (
          <>
            <Route path="admin" element={<Navigate to="/admin/protocolos" replace />} />
            <Route path="admin/usuarios" element={<Usuarios eu={usuario} />} />
            <Route path="admin/acessos" element={<LogAcessos />} />
            <Route path="admin/emails" element={<Emails />} />
            <Route path="admin/protocolos" element={<Protocolos />} />
            <Route path="admin/protocolos/:protocolo" element={<ProtocoloSuporte />} />
            <Route path="admin/construtor" element={<ConstrutorLista />} />
            <Route path="admin/construtor/:codigo" element={<ConstrutorEditor />} />
            <Route path="admin/catalogo" element={<Fontes />} />
          </>
        )}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
    </>
  );
}
