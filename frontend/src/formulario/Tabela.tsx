import { useEffect, useState } from "react";
import { api, enderecoAnexo, enviarAnexo, type AnexoPedido, type Campo, type OpcaoLista } from "../api";
import type { Respostas } from "./condicoes";
import type { BuscarOpcoes } from "./CampoFormulario";

type Linha = Record<string, string>;

interface Props {
  codigo: string;
  campo: Campo;
  respostas: Respostas;
  descricao?: string;
  buscarOpcoes?: BuscarOpcoes;
  aoMudar: (valor: Linha[]) => void;
}

/** Tabela de itens (linhas repetidas). Colunas de lista buscam as opções pela API. */
export function Tabela({ codigo, campo, respostas, descricao, buscarOpcoes, aoMudar }: Props) {
  const linhas = (Array.isArray(respostas[campo.id]) ? respostas[campo.id] : []) as Linha[];
  const [opcoes, setOpcoes] = useState<Record<string, OpcaoLista[]>>({});

  const colunasLista = campo.colunas.filter((c) => c.tipo === "lista" && c.lista);
  const deps = Object.fromEntries(
    colunasLista.flatMap((c) =>
      Object.values(c.lista!.parametros).map((idCampo) => [idCampo, String(respostas[idCampo] ?? "")]),
    ),
  );
  const chave = JSON.stringify(deps);

  useEffect(() => {
    let vivo = true;
    Promise.all(
      colunasLista.map((c) =>
        (buscarOpcoes ? buscarOpcoes(c, deps) : api.opcoes(codigo, campo.id, deps, c.id)).then(
          (o) => [c.id, o] as const,
        ),
      ),
    ).then((pares) => vivo && setOpcoes(Object.fromEntries(pares)));
    return () => {
      vivo = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [codigo, campo.id, chave]);

  const mudar = (i: number, coluna: string, valor: string) =>
    aoMudar(linhas.map((l, n) => (n === i ? { ...l, [coluna]: valor } : l)));
  const novaLinha = () => aoMudar([...linhas, {}]);
  const remover = (i: number) => aoMudar(linhas.filter((_, n) => n !== i));

  return (
    <div className="tabela-campo" aria-describedby={descricao}>
      <div className="tabela-rolagem">
        <table className="tabela tabela-editavel">
          <thead>
            <tr>
              <th scope="col">#</th>
              {campo.colunas.map((c) => (
                <th key={c.id} scope="col">
                  {c.rotulo}
                  {c.obrigatorio && <span className="obrigatorio" aria-hidden="true"> *</span>}
                </th>
              ))}
              <th scope="col"><span className="visualmente-oculto">Ações</span></th>
            </tr>
          </thead>
          <tbody>
            {linhas.length === 0 && (
              <tr>
                <td colSpan={campo.colunas.length + 2} className="legenda">Nenhuma linha ainda.</td>
              </tr>
            )}
            {linhas.map((linha, i) => (
              <tr key={i}>
                <td className="legenda">{i + 1}</td>
                {campo.colunas.map((c) => {
                  const rotulo = `${c.rotulo}, linha ${i + 1}`;
                  return (
                    <td key={c.id}>
                      {c.tipo === "lista" ? (
                        <select aria-label={rotulo} value={linha[c.id] ?? ""}
                          onChange={(e) => mudar(i, c.id, e.target.value)}>
                          <option value="">Selecione</option>
                          {(opcoes[c.id] ?? []).map((o) => (
                            <option key={o.valor} value={o.valor}>{o.rotulo}</option>
                          ))}
                        </select>
                      ) : (
                        <input aria-label={rotulo} value={linha[c.id] ?? ""}
                          onChange={(e) => mudar(i, c.id, e.target.value)} />
                      )}
                    </td>
                  );
                })}
                <td>
                  <button type="button" className="botao-link" onClick={() => remover(i)}
                    aria-label={`Remover linha ${i + 1}`}>
                    Remover
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <button type="button" className="botao botao-secundario botao-pequeno" onClick={novaLinha}
        style={{ alignSelf: "flex-start" }}>
        + Adicionar linha
      </button>
    </div>
  );
}

function tamanhoLegivel(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** Anexos: cada arquivo vai para a API ao ser escolhido; o pedido guarda id, nome, tamanho e tipo. */
export function Anexos({ id, valor, descricao, aoMudar }: {
  id: string;
  valor: unknown;
  descricao?: string;
  aoMudar: (v: AnexoPedido[]) => void;
}) {
  const arquivos = (Array.isArray(valor) ? valor : []) as AnexoPedido[];
  const [enviando, setEnviando] = useState(0);
  const [erro, setErro] = useState<string | null>(null);

  const escolher = async (lista: File[]) => {
    setErro(null);
    setEnviando(lista.length);
    const enviados: AnexoPedido[] = [];
    for (const f of lista) {
      try {
        enviados.push(await enviarAnexo(f));
      } catch (e) {
        setErro((e as Error).message);
      }
      setEnviando((n) => n - 1);
    }
    if (enviados.length) aoMudar([...arquivos, ...enviados].slice(0, 10));
  };

  return (
    <div className="anexos">
      <label className="botao botao-secundario botao-pequeno seletor-arquivo">
        {enviando ? `Enviando ${enviando} arquivo${enviando === 1 ? "" : "s"}…` : "Escolher arquivos"}
        <input id={id} type="file" multiple accept="image/*,application/pdf" aria-describedby={descricao}
          disabled={enviando > 0}
          onChange={(e) => {
            const lista = Array.from(e.target.files ?? []);
            e.target.value = "";
            void escolher(lista);
          }} />
      </label>
      {erro && <p className="erro-campo" role="alert">{erro}</p>}
      {arquivos.length > 0 && (
        <ul className="lista-anexos">
          {arquivos.map((a, i) => (
            <li key={`${a.id ?? a.nome}-${i}`}>
              {a.id ? (
                <a href={enderecoAnexo(a.id)} target="_blank" rel="noopener noreferrer">{a.nome}</a>
              ) : <span>{a.nome}</span>}
              <span className="legenda">{tamanhoLegivel(a.tamanho)}</span>
              <button type="button" className="botao-link" aria-label={`Remover ${a.nome}`}
                onClick={() => aoMudar(arquivos.filter((_, n) => n !== i))}>
                Remover
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
