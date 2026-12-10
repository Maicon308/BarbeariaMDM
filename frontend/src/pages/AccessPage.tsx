import { ArrowLeft, ArrowRight, Scissors, Store, UserRound } from "lucide-react";
import { Link } from "react-router-dom";
import "../access.css";

const accessOptions = [
  {
    icon: UserRound,
    eyebrow: "PARA QUEM AGENDA",
    title: "Sou cliente",
    description: "Acesse seus horários, histórico e cartão fidelidade.",
    action: "Entrar na área do cliente",
    to: "/cliente/login",
    tone: "client",
  },
  {
    icon: Scissors,
    eyebrow: "PARA PROFISSIONAIS",
    title: "Sou barbeiro",
    description: "Encontre uma cadeira disponível ou acompanhe suas solicitações.",
    action: "Acessar espaço do barbeiro",
    to: "/barbeiros",
    tone: "barber",
  },
  {
    icon: Store,
    eyebrow: "PARA GESTORES",
    title: "Sou dono ou equipe",
    description: "Abra a agenda da barbearia, organize a equipe e acompanhe o caixa.",
    action: "Entrar no painel",
    to: "/painel/login",
    tone: "owner",
  },
];

export default function AccessPage() {
  return (
    <main className="access-screen">
      <header className="access-header">
        <Link to="/" className="access-brand">
          <span><Scissors size={19} /></span>
          <strong>BARBEARIA MDM<small>GESTÃO PARA BARBEARIAS</small></strong>
        </Link>
        <Link to="/" className="access-back"><ArrowLeft size={15} /> Voltar ao site</Link>
      </header>

      <section className="access-content">
        <div className="access-heading">
          <p className="eyebrow">ACESSO AO SISTEMA</p>
          <h1>Como você quer<br /><em>continuar?</em></h1>
          <p>Escolha seu perfil para abrir a área certa.</p>
        </div>

        <div className="access-options">
          {accessOptions.map(({ icon: Icon, eyebrow, title, description, action, to, tone }) => (
            <article className={`access-option ${tone}`} key={tone}>
              <span className="access-option-icon"><Icon size={21} /></span>
              <p className="access-option-eyebrow">{eyebrow}</p>
              <h2>{title}</h2>
              <p className="access-option-description">{description}</p>
              <Link to={to}>{action}<ArrowRight size={16} /></Link>
            </article>
          ))}
        </div>

        <p className="access-signup">Ainda não tem barbearia cadastrada? <Link to="/cadastrar-barbearia">Comece seu teste grátis</Link></p>
      </section>
    </main>
  );
}
