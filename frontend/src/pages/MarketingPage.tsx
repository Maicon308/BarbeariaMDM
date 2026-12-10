import { useEffect, useState } from "react";
import type { MouseEvent } from "react";
import { ArrowRight, CalendarDays, Check, Clock3, DollarSign, Menu, Scissors, ShieldCheck, TrendingUp, Users, WalletCards, X } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { publicApi } from "../services/api";
import { planBillingPeriod } from "../services/planPricing";
import "../marketing.css";

type Plan = {
  id: number;
  code: string;
  name: string;
  duration_days: number;
  price: string;
  barber_limit?: number | null;
  is_trial: boolean;
  is_active: boolean;
};

const planFeatures: Record<string, string[]> = {
  starter: ["Agendamento online por link", "Cadastro de serviços e preços", "Agenda e caixa", "Área do cliente e fidelidade"],
  pro: ["Tudo do Starter", "Até 5 barbeiros com acesso individual", "Agenda da equipe em um só lugar", "Clientes e programa de fidelidade"],
  master: ["Tudo do Pro", "Acessos individuais para a equipe", "Agenda e caixa da barbearia"],
};

function money(value: string | number) {
  return Number(value).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function teamSize(plan: Plan) {
  if (plan.code === "starter" || plan.barber_limit === 1) return "1 barbeiro / cadeira";
  if (plan.code === "pro" || plan.barber_limit === 5) return `Até ${plan.barber_limit || 5} barbeiros / cadeiras`;
  if (plan.code === "master" || plan.barber_limit === null) return "Barbeiros ilimitados";
  return `${plan.duration_days} dias de acesso`;
}

function scrollToSection(sectionId: string) {
  const section = document.getElementById(sectionId);
  if (!section) return;
  const headerHeight = document.querySelector<HTMLElement>(".marketing-header")?.getBoundingClientRect().height || 0;
  const top = Math.max(0, section.getBoundingClientRect().top + window.scrollY - headerHeight - 16);
  const behavior = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
  window.scrollTo({ top, behavior });
}

export default function MarketingPage() {
  const location = useLocation();
  const [plans, setPlans] = useState<Plan[]>([]);
  const [plansLoading, setPlansLoading] = useState(true);
  const [plansError, setPlansError] = useState(false);
  const [refreshPlans, setRefreshPlans] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const sectionId = location.pathname === "/planos" ? "planos" : location.pathname === "/funcionalidades" ? "funcionalidades" : "";
    if (!sectionId) return;
    const frame = window.requestAnimationFrame(() => scrollToSection(sectionId));
    return () => window.cancelAnimationFrame(frame);
  }, [location.pathname]);

  useEffect(() => {
    const controller = new AbortController();
    setPlansLoading(true);
    setPlansError(false);
    publicApi.get<{ plans: Plan[] }>("/public/plans/", { signal: controller.signal })
      .then(({ data }) => setPlans(data.plans.filter((plan) => plan.is_active)))
      .catch(() => { if (!controller.signal.aborted) setPlansError(true); })
      .finally(() => { if (!controller.signal.aborted) setPlansLoading(false); });
    return () => controller.abort();
  }, [refreshPlans]);

  useEffect(() => {
    const refreshWhenVisible = () => {
      if (document.visibilityState === "visible") setRefreshPlans((value) => value + 1);
    };
    window.addEventListener("focus", refreshWhenVisible);
    document.addEventListener("visibilitychange", refreshWhenVisible);
    return () => {
      window.removeEventListener("focus", refreshWhenVisible);
      document.removeEventListener("visibilitychange", refreshWhenVisible);
    };
  }, []);

  const paidPlans = plans.filter((plan) => !plan.is_trial);
  const trialLink = "/cadastrar-barbearia";

  function closeMenu() { setMenuOpen(false); }
  function followSectionLink(event: MouseEvent<HTMLAnchorElement>, sectionId: string) {
    event.preventDefault();
    window.history.pushState(null, "", `#${sectionId}`);
    scrollToSection(sectionId);
  }

  return (
    <main className="marketing-site">
      <header className="marketing-header">
        <div className="marketing-header-inner">
          <a className="marketing-brand" href="#inicio" onClick={(event) => followSectionLink(event, "inicio")} aria-label="Barbearia MDM, início">
            <span className="marketing-brand-mark"><Scissors size={20} /></span>
            <span><strong>BARBEARIA MDM</strong><small>GESTÃO PARA BARBEARIAS</small></span>
          </a>
          <nav className="marketing-nav" aria-label="Navegação principal">
            <a href="#funcionalidades" onClick={(event) => followSectionLink(event, "funcionalidades")}>Funcionalidades</a>
            <a href="#planos" onClick={(event) => followSectionLink(event, "planos")}>Planos</a>
            <a href="#sobre" onClick={(event) => followSectionLink(event, "sobre")}>Sobre o sistema</a>
            <Link to="/barbeiros">Espaço do barbeiro</Link>
          </nav>
          <div className="marketing-header-actions">
            <Link className="marketing-login" to="/acessar">Acessar</Link>
            <Link className="marketing-header-cta" to={trialLink}>Testar grátis</Link>
          </div>
          <button className="marketing-menu-button" type="button" aria-label={menuOpen ? "Fechar menu" : "Abrir menu"} aria-expanded={menuOpen} onClick={() => setMenuOpen((open) => !open)}>
            {menuOpen ? <X size={21} /> : <Menu size={21} />}
          </button>
        </div>
        {menuOpen && <nav className="marketing-mobile-nav" aria-label="Navegação móvel">
          <a href="#funcionalidades" onClick={(event) => { closeMenu(); followSectionLink(event, "funcionalidades"); }}>Funcionalidades</a>
          <a href="#planos" onClick={(event) => { closeMenu(); followSectionLink(event, "planos"); }}>Planos</a>
          <a href="#sobre" onClick={(event) => { closeMenu(); followSectionLink(event, "sobre"); }}>Sobre o sistema</a>
          <Link to="/acessar" onClick={closeMenu}>Acessar como cliente, barbeiro ou dono</Link>
          <Link to="/barbeiros" onClick={closeMenu}>Espaço do barbeiro</Link>
          <Link to={trialLink} onClick={closeMenu}>Testar grátis</Link>
        </nav>}
      </header>

      <section className="marketing-hero" id="inicio">
        <div className="marketing-hero-copy">
          <p className="marketing-eyebrow"><span /> SISTEMA DE GESTÃO PARA BARBEARIAS</p>
          <h1>Transforme sua barbearia em uma máquina de <em>lucro e organização.</em></h1>
          <p className="marketing-hero-description">Agendamento online, equipe e caixa organizados em um só lugar. Ganhe tempo na gestão e atenção para cada cliente.</p>
          <div className="marketing-hero-actions">
            <Link className="marketing-primary-button" to={trialLink}>Começar teste grátis de 7 dias <ArrowRight size={17} /></Link>
            <a className="marketing-secondary-link" href="#funcionalidades" onClick={(event) => followSectionLink(event, "funcionalidades")}>Conhecer o sistema</a>
          </div>
          <div className="marketing-proof"><ShieldCheck size={15} /><span>7 dias grátis</span><i /><span>Sem cartão de crédito</span><i /><span>Cadastro online</span></div>
        </div>
        <DashboardPreview />
      </section>

      <section className="marketing-benefits" aria-label="Principais recursos">
        <article><span><CalendarDays size={18} /></span><div><strong>Agenda online</strong><small>Seus clientes escolhem o horário pelo link.</small></div></article>
        <article><span><WalletCards size={18} /></span><div><strong>Agenda e caixa</strong><small>Veja atendimentos e pagamentos na mesma tela.</small></div></article>
        <article><span><Users size={18} /></span><div><strong>Equipe organizada</strong><small>Crie um acesso individual para cada barbeiro.</small></div></article>
      </section>

      <section className="marketing-features" id="funcionalidades">
        <div className="marketing-section-heading">
          <div><p className="marketing-eyebrow"><span /> FUNCIONALIDADES</p><h2>Controle sua barbearia,<br /><em>do agendamento ao caixa.</em></h2></div>
          <p>As ferramentas essenciais da operação em uma interface simples para você e sua equipe.</p>
        </div>
        <div className="marketing-feature-layout">
          <DashboardPreview large />
          <div className="marketing-feature-list">
            <article><span><CalendarDays size={18} /></span><div><h3>Agendamento online</h3><p>Compartilhe seu link e permita que o cliente escolha serviço, profissional e horário.</p></div></article>
            <article><span><DollarSign size={18} /></span><div><h3>Agenda e caixa</h3><p>Acompanhe os atendimentos do dia e registre pagamentos direto no painel.</p></div></article>
            <article><span><Users size={18} /></span><div><h3>Equipe com acesso próprio</h3><p>Organize os profissionais e conceda acesso individual à agenda de cada um.</p></div></article>
            <article><span><Scissors size={18} /></span><div><h3>Serviços, clientes e fidelidade</h3><p>Cadastre seus serviços e preços. Seus clientes acompanham agendamentos e cortes pelo portal.</p></div></article>
          </div>
        </div>
      </section>

      <section className="marketing-pricing" id="planos">
        <div className="marketing-section-heading centered">
          <div><p className="marketing-eyebrow"><span /> PLANOS E PREÇOS</p><h2>Escolha o plano ideal<br />para sua barbearia.</h2></div>
          <p>Comece com 7 dias grátis. Depois, escolha a capacidade que combina com sua equipe.</p>
        </div>
        {plansLoading ? <div className="marketing-plans-loading" aria-label="Carregando planos"><span /><span /><span /></div> : plansError ? <div className="marketing-plans-error" role="alert"><p>Não foi possível carregar os preços agora.</p><button type="button" onClick={() => setRefreshPlans((value) => value + 1)}>Tentar novamente</button></div> : <div className="marketing-plan-grid">
          {paidPlans.map((plan) => {
            const popular = plan.code === "pro";
            const features = planFeatures[plan.code] || ["Agendamento online por link", "Agenda e caixa", "Área do cliente"];
            return <article className={`marketing-plan-card ${popular ? "popular" : ""}`} key={plan.id}>
              {popular && <span className="marketing-popular-badge">MAIS ESCOLHIDO</span>}
              <p className="marketing-plan-name">{plan.name}</p>
              <p className="marketing-plan-audience">{plan.code === "starter" ? "Para barbearias solo" : plan.code === "pro" ? "Para equipes em crescimento" : "Para equipes maiores"}</p>
              <div className="marketing-plan-price"><strong>{money(plan.price)}</strong><span>/ {planBillingPeriod(plan.duration_days)}</span></div>
              <p className="marketing-plan-capacity">{teamSize(plan)}</p>
              <ul>{features.map((feature) => <li key={feature}><Check size={15} />{feature}</li>)}</ul>
              <Link className={popular ? "marketing-plan-button primary" : "marketing-plan-button"} to={`/assinatura?novo=1&plano=${encodeURIComponent(plan.code)}`}>Escolher {plan.name}</Link>
            </article>;
          })}
        </div>}
        <div className="marketing-trial-note"><span><Clock3 size={17} /></span><p><strong>Experimente por 7 dias, sem custo.</strong><small>Conheça o sistema antes de escolher um plano pago.</small></p><Link to={trialLink}>Começar teste grátis <ArrowRight size={15} /></Link></div>
        <p className="marketing-billing-note">O preço exibido corresponde ao ciclo do plano. A liberação acontece após a confirmação do Pix.</p>
      </section>

      <section className="marketing-about" id="sobre">
        <div className="marketing-about-copy"><p className="marketing-eyebrow"><span /> FEITO PARA A ROTINA DA BARBEARIA</p><h2>Mais tempo para<br /><em>cuidar de cada corte.</em></h2><p>Uma ferramenta direta para centralizar os horários, organizar a equipe e manter os pagamentos do dia à vista. A gestão acompanha o ritmo do seu atendimento.</p><Link to={trialLink}>Conhecer por 7 dias <ArrowRight size={16} /></Link></div>
        <div className="marketing-about-cards">
          <article><span>01</span><strong>O cliente agenda</strong><small>Escolhe serviço, barbeiro e horário no seu link.</small></article>
          <article><span>02</span><strong>A equipe atende</strong><small>Cada profissional acompanha sua agenda.</small></article>
          <article><span>03</span><strong>Você acompanha</strong><small>Consulte atendimentos e caixa no painel.</small></article>
        </div>
      </section>

      <footer className="marketing-footer">
        <a className="marketing-brand" href="#inicio" onClick={(event) => followSectionLink(event, "inicio")}><span className="marketing-brand-mark"><Scissors size={18} /></span><span><strong>BARBEARIA MDM</strong><small>GESTÃO PARA BARBEARIAS</small></span></a>
        <span>Agenda, equipe e caixa em um só lugar.</span>
        <div><a href="#planos" onClick={(event) => followSectionLink(event, "planos")}>Planos</a><Link to="/acessar">Acessar</Link><Link to="/barbeiros">Espaço do barbeiro</Link></div>
      </footer>
    </main>
  );
}

function DashboardPreview({ large = false }: { large?: boolean }) {
  return <div className={`marketing-dashboard ${large ? "large" : ""}`} role="img" aria-label="Prévia ilustrativa da agenda e do painel financeiro">
    <div className="marketing-dashboard-top"><span className="marketing-window-dots"><i /><i /><i /></span><span className="marketing-dashboard-brand"><Scissors size={13} /> MDM</span><span className="marketing-dashboard-preview-label">PRÉVIA DO SISTEMA</span></div>
    <div className="marketing-dashboard-body">
      <aside className="marketing-dashboard-sidebar"><strong><Scissors size={14} /></strong><span className="active"><CalendarDays size={13} /> Agenda</span><span><WalletCards size={13} /> Caixa</span><span><Users size={13} /> Equipe</span><span><Scissors size={13} /> Serviços</span></aside>
      <div className="marketing-dashboard-main">
        <div className="marketing-dashboard-heading"><div><small>QUARTA-FEIRA · VISÃO DE DEMONSTRAÇÃO</small><strong>Agenda do dia</strong></div><span>Hoje⌄</span></div>
        <div className="marketing-calendar">
          <div className="marketing-calendar-head"><span>HORÁRIO</span><span>RAFAEL</span><span>IGOR</span><span>LUCAS</span></div>
          {["09:00", "10:00", "11:00", "12:00"].map((hour, index) => <div className="marketing-calendar-row" key={hour}>
            <span>{hour}</span>
            <span>{index === 0 ? <i className="gold">Corte social</i> : index === 2 ? <i>Barba</i> : null}</span>
            <span>{index === 1 ? <i className="green">Corte + barba</i> : null}</span>
            <span>{index === 0 ? <i className="blue">Degradê</i> : index === 3 ? <i className="gold">Corte social</i> : null}</span>
          </div>)}
        </div>
        <div className="marketing-dashboard-summary"><div><small><TrendingUp size={12} /> RESUMO DO DIA</small><strong>Agenda e caixa no mesmo painel</strong></div><span>PAINEL DE GESTÃO</span></div>
      </div>
    </div>
  </div>;
}
