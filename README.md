<div align="center">

<img src="hardo-logo/hardo-lockup-light-bg.png" alt="Hardo" width="420" />

# Hardo BPM

**Organize os pedidos da sua empresa num só lugar: quem pede, quem aprova e em que pé está cada solicitação.**

[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)
![Código aberto](https://img.shields.io/badge/c%C3%B3digo-aberto-FF5A1F)
![Fase](https://img.shields.io/badge/fase-prot%C3%B3tipo-121417)

</div>

---

## O que é

O **Hardo BPM** é um sistema gratuito e de código aberto para criar e acompanhar os processos do dia a dia de uma empresa, como pedidos de acesso, reembolsos, desligamentos e aprovações.

- **Quem cria os processos** desenha cada um numa tela visual, arrastando as etapas, sem precisar programar.
- **Quem usa** escolhe o processo, preenche um formulário simples e acompanha tudo até o fim.
- **Quem aprova** recebe as tarefas num só lugar, com prazo e aviso.

## Por que usar

- 🧩 **Fácil de montar:** cada processo é desenhado na tela, com formulário e etapas.
- ✅ **Toda tarefa tem dono e prazo:** ninguém fica sem saber com quem está o pedido.
- 🔔 **Avisos automáticos** no sistema e por e-mail quando algo muda.
- 🕓 **Histórico completo** de cada pedido: quem fez o quê e quando.
- 📱 **Funciona no computador e no celular.**
- 🔓 **Código aberto:** use, adapte e compartilhe à vontade.

## Experimente

O projeto vem com três processos de exemplo, com pessoas e dados fictícios, para você testar na hora:

| Processo | Para que serve |
| --- | --- |
| **TI.01** · Solicitação de acesso a sistemas | Pedir acesso a sistemas para um novo colaborador |
| **FIN.01** · Reembolso de despesas | Pedir reembolso de despesas, com aprovação do gestor |
| **RH.01** · Desligamento de colaborador | Informar um desligamento, do aviso à rescisão |

## Como baixar

**Sem usar programas:** no topo desta página, clique no botão verde **Code** e depois em **Download ZIP**. Descompacte o arquivo numa pasta do seu computador.

**Com o Git:** clique em **Code**, copie o endereço e rode `git clone` seguido do endereço copiado.

## Como abrir no seu computador

Você vai precisar instalar uma vez:

- [Python 3.12](https://www.python.org/downloads/) e o [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [Node.js](https://nodejs.org/) (a versão LTS)

Depois, abra **dois terminais** na pasta do projeto.

**No primeiro**, ligue o sistema:

```bash
cd backend
uv sync
uv run uvicorn app.main:app --port 8000
```

**No segundo**, ligue as telas:

```bash
cd frontend
npm install
npm run dev
```

Pronto! Abra **http://localhost:5173** no navegador.

## Como entrar

Na tela de entrada, digite um dos nomes abaixo (não precisa de senha):

| Nome | O que você vê |
| --- | --- |
| `admin` | Tudo, inclusive a área de criar processos |
| `ana.ribeiro` | Uma pessoa que abre pedidos |
| `bruno.costa` | Um gestor que aprova reembolsos |

> [!NOTE]
> Este é um **protótipo**: os dados são fictícios e ficam só no seu computador. Para voltar ao começo, apague o arquivo `backend/dados/prototipo.pkl`.

## Quer ajudar?

Toda ajuda é bem-vinda: ideias, correções e melhorias.

1. Faça uma cópia do projeto (botão **Fork**).
2. Faça a sua mudança.
3. Envie de volta com um **Pull Request**.

Ao contribuir, use apenas dados fictícios: nada de nomes reais, senhas ou informações de empresas.

## Licença

O Hardo BPM é distribuído sob a [licença MIT](LICENSE): você pode usar, copiar, modificar e distribuir livremente, inclusive para uso comercial.

---

<div align="center">
<img src="hardo-logo/hardo-icon.svg" alt="" width="40" />
<br />
<sub>Feito pela <b>Hardo</b> · código aberto</sub>
</div>
