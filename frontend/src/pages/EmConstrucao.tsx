export default function EmConstrucao({ titulo, fase }: { titulo: string; fase: number }) {
  return (
    <section className="cartao">
      <h1>{titulo}</h1>
      <p className="legenda" style={{ margin: 0 }}>Esta tela chega na Fase {fase}.</p>
    </section>
  );
}
