/* Formato (máscara) do texto curto: 0 = número, A = letra, * = letra ou número; o resto aparece
   como está. O valor é gravado como aparece na tela (com a pontuação). */

export const FORMATOS: { rotulo: string; mascara: string }[] = [
  { rotulo: "CPF", mascara: "000.000.000-00" },
  { rotulo: "CNPJ", mascara: "00.000.000/0000-00" },
  { rotulo: "Celular", mascara: "(00) 00000-0000" },
];

const ehCoringa = (c: string) => c === "0" || c === "A" || c === "*";

function aceita(coringa: string, c: string): boolean {
  if (coringa === "0") return /\d/.test(c);
  if (coringa === "A") return /[A-Za-zÀ-ÿ]/.test(c);
  return /[A-Za-zÀ-ÿ0-9]/.test(c);
}

/** Encaixa o que foi digitado no formato, pondo a pontuação sozinha. */
export function aplicarMascara(digitado: string, mascara: string): string {
  const letras = [...digitado].filter((c) => /[A-Za-zÀ-ÿ0-9]/.test(c));
  let saida = "";
  let i = 0;
  for (const m of mascara) {
    if (i >= letras.length) break;
    if (ehCoringa(m)) {
      // pula o que não cabe nesta posição (ex.: letra onde vai número)
      while (i < letras.length && !aceita(m, letras[i])) i++;
      if (i >= letras.length) break;
      saida += m === "A" || m === "*" ? letras[i].toUpperCase() : letras[i];
      i++;
    } else {
      saida += m;
    }
  }
  return saida;
}

export function confere(valor: string, mascara: string): boolean {
  if (valor.length !== mascara.length) return false;
  return [...mascara].every((m, i) => (ehCoringa(m) ? aceita(m, valor[i]) : valor[i] === m));
}

export const soNumeros = (mascara: string) => ![...mascara].some((c) => c === "A" || c === "*");
