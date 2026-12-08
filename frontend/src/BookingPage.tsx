import axios from "axios";
import type { AxiosRequestConfig } from "axios";
import toast from "react-hot-toast";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  Award,
  Check,
  Clock3,
  Crown,
  Gift,
  Menu,
  MapPin,
  Quote,
  Scissors,
  Sparkles,
  Star,
  UserRound,
  X,
} from "lucide-react";
import { publicApi, WS_BASE_URL } from "./services/api";

type Service = {
  id: number;
  name: string;
  description: string;
  duration_minutes: number;
  price: string;
  is_featured: boolean;
};

type Barber = { id: number; name: string; rating_average: number | null; rating_count: number };
type Review = { rating: number; review: string; service: string; barber: string; completed_at: string | null };

type Slot = {
  starts_at: string;
  barber_id: number;
  barber_name: string;
};

type Shop = {
  name: string;
  slug: string;
  phone: string;
  address: string;
  timezone: string;
  services: Service[];
  barbers: Barber[];
  reviews: Review[];
  rating_average: number | null;
};

function todayInTimezone(timeZone: string) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const part = (type: string) => parts.find((item) => item.type === type)?.value ?? "";
  return `${part("year")}-${part("month")}-${part("day")}`;
}

function shiftDate(value: string, days: number) {
  const date = new Date(`${value}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

const MIN_DATE = todayInTimezone("America/Sao_Paulo");

function money(value: string) {
  return Number(value).toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });
}

function formatTime(value: string, timeZone: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone,
  }).format(new Date(value));
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    timeZone: "UTC",
  }).format(new Date(`${value}T12:00:00Z`));
}

async function request<T>(path: string, config?: AxiosRequestConfig): Promise<T> {
  try {
    const response = await publicApi.request<T>({ ...config, url: path });
    return response.data;
  } catch (cause) {
    const result = axios.isAxiosError(cause) ? cause.response?.data : null;
    const values = result && typeof result === "object"
      ? Object.values(result as Record<string, unknown>)
      : [];
    const fieldMessage = values
      .flatMap((value) => Array.isArray(value) ? value : typeof value === "string" ? [value] : [])
      .find((value): value is string => typeof value === "string");
    const detail = result && typeof result === "object" ? (result as any).detail : null;
    const message = (typeof detail === "string" && detail) || detail?.message || fieldMessage ||
      "Não foi possível concluir. Confira os dados e tente novamente.";
    const error = new Error(message) as Error & { status?: number; code?: string };
    error.status = axios.isAxiosError(cause) ? cause.response?.status : undefined;
    error.code = detail?.code;
    throw error;
  }
}

export default function BookingPage() {
  const routeParams = useParams<{ slug?: string }>();
  const navigate = useNavigate();
  const shopSlug = routeParams.slug || new URLSearchParams(window.location.search).get("barbearia") || "barbearia-mdm";
  const shopPath = `/public/shops/${encodeURIComponent(shopSlug)}`;
  const [shop, setShop] = useState<Shop | null>(null);
  const [serviceId, setServiceId] = useState<number | null>(null);
  const [date, setDate] = useState(MIN_DATE);
  const [availabilityVersion, setAvailabilityVersion] = useState(0);
  const [slots, setSlots] = useState<Slot[]>([]);
  const [selectedSlot, setSelectedSlot] = useState<Slot | null>(null);
  const [customerName, setCustomerName] = useState("");
  const [phone, setPhone] = useState("");
  const [cpf, setCpf] = useState("");
  const [customerPassword, setCustomerPassword] = useState("");
  const [loadingShop, setLoadingShop] = useState(true);
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);

  const selectedService = useMemo(
    () => shop?.services.find((service) => service.id === serviceId) || null,
    [shop, serviceId],
  );
  const featuredService = shop?.services.find((service) => service.is_featured) || shop?.services[0];
  const barbers = shop?.barbers || [];
  const reviews = shop?.reviews || [];
  const minDate = todayInTimezone(shop?.timezone ?? "America/Sao_Paulo");
  const canSubmit = Boolean(
    selectedSlot && customerName.trim().length > 1 && phone.trim().length >= 8 && customerPassword.length >= 8,
  );

  useEffect(() => {
    const controller = new AbortController();
    setLoadingShop(true);
    setShop(null);
    setServiceId(null);
    setSlots([]);
    setError("");
    request<Shop>(`${shopPath}/`, { signal: controller.signal })
      .then((data) => {
        setShop(data);
        setServiceId(data.services[0]?.id ?? null);
        setDate(todayInTimezone(data.timezone));
      })
      .catch((cause: Error) => {
        if ((cause as Error & { status?: number }).status === 402) {
          navigate(`/assinatura?barbearia=${encodeURIComponent(shopSlug)}`, { replace: true });
          return;
        }
        if (!controller.signal.aborted) setError(cause.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingShop(false);
      });
    return () => controller.abort();
  }, [navigate, shopPath, shopSlug]);

  useEffect(() => {
    if (!serviceId || !date) return;
    const controller = new AbortController();
    setLoadingSlots(true);
    setSelectedSlot(null);
    request<{ slots: Slot[] }>(
      `${shopPath}/availability/?service_id=${serviceId}&date=${date}`,
      { signal: controller.signal },
    )
      .then((result) => setSlots(result.slots))
      .catch((cause: Error) => {
        if (controller.signal.aborted) return;
        if ((cause as Error & { status?: number }).status === 402) {
          navigate(`/assinatura?barbearia=${encodeURIComponent(shopSlug)}`, { replace: true });
          return;
        }
        setSlots([]);
        setError(cause.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingSlots(false);
      });
    return () => controller.abort();
  }, [availabilityVersion, date, navigate, serviceId, shopPath, shopSlug]);

  useEffect(() => {
    const socket = new WebSocket(
      `${WS_BASE_URL}/ws/shops/${encodeURIComponent(shopSlug)}/availability/`,
    );
    socket.onmessage = (event) => {
      try {
        const notification = JSON.parse(event.data) as { type?: string; date?: string };
        if (notification.type === "availability.changed" && notification.date === date) {
          setAvailabilityVersion((version) => version + 1);
        }
      } catch {
        // Ignora mensagens incompletas e preserva o fluxo de reserva.
      }
    };
    return () => socket.close();
  }, [date, shopSlug]);

  async function submitBooking(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedSlot || !selectedService || !shop || !canSubmit) return;
    setSubmitting(true);
    setError("");
    try {
      const result = await request<{ starts_at: string; barber: string }>(
        `${shopPath}/appointments/`,
        {
          method: "POST",
          data: {
            service_id: selectedService.id,
            starts_at: selectedSlot.starts_at,
            barber_id: selectedSlot.barber_id,
            customer_name: customerName.trim(),
            phone: phone.trim(),
            cpf: cpf.trim(),
            customer_password: customerPassword,
          },
        },
      );
      setConfirmation(
        `Reserva confirmada para ${formatTime(result.starts_at, shop.timezone)} com ${result.barber}.`,
      );
      setSelectedSlot(null);
      setCustomerName("");
      setPhone("");
      setCpf("");
      setCustomerPassword("");
      setAvailabilityVersion((version) => version + 1);
      toast.success("Agendamento confirmado!");
    } catch (cause) {
      if ((cause as Error & { status?: number }).status === 402) {
        navigate(`/assinatura?barbearia=${encodeURIComponent(shopSlug)}`, { replace: true });
        return;
      }
      setError(cause instanceof Error ? cause.message : "Não foi possível reservar.");
      toast.error(cause instanceof Error ? cause.message : "Não foi possível reservar.");
      setSlots([]);
      setSelectedSlot(null);
      setAvailabilityVersion((version) => version + 1);
    } finally {
      setSubmitting(false);
    }
  }

  if (loadingShop) {
    return <main className="loading-screen"><span className="loader" />Carregando barbearia...</main>;
  }

  if (!shop) {
    return (
      <main className="error-screen">
        <Scissors size={28} />
        <h1>Não encontramos essa barbearia</h1>
        <p>{error || "Confira o link ou tente novamente mais tarde."}</p>
        <small>Barbearia: {shopSlug}</small>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <header className="pro-header" id="top">
        <div className="pro-header-inner">
          <a className="pro-brand" href={`/?barbearia=${encodeURIComponent(shop.slug)}`} aria-label={`${shop.name} — página inicial`}>
            <span className="pro-brand-mark"><Scissors size={21} /></span>
            <span className="pro-brand-type"><strong>{shop.name}</strong><small>BARBEARIA</small></span>
          </a>
          <nav className="pro-nav" aria-label="Navegação principal">
            <a href="#servicos">Serviços</a>
            <a href="#barbeiros">Nossa equipe</a>
            <a href="#fidelidade">Fidelidade</a>
          </nav>
          <div className="pro-header-actions">
            <a className="pro-client-link" href={`/cliente/login?barbearia=${encodeURIComponent(shop.slug)}`}><UserRound size={16} /> Área do cliente</a>
            <a className="pro-book-link" href="#agendar">Agendar horário <ArrowRight size={15} /></a>
          </div>
          <button className="pro-menu-toggle" type="button" aria-label={menuOpen ? "Fechar menu" : "Abrir menu"} aria-expanded={menuOpen} onClick={() => setMenuOpen((open) => !open)}>
            {menuOpen ? <X size={22} /> : <Menu size={22} />}
          </button>
        </div>
        {menuOpen && <nav className="pro-mobile-menu" aria-label="Navegação móvel">
          <a href="#servicos" onClick={() => setMenuOpen(false)}>Serviços</a>
          <a href="#barbeiros" onClick={() => setMenuOpen(false)}>Nossa equipe</a>
          <a href="#fidelidade" onClick={() => setMenuOpen(false)}>Fidelidade</a>
          <a href="#agendar" onClick={() => setMenuOpen(false)}>Agendar horário</a>
          <a href={`/cliente/login?barbearia=${encodeURIComponent(shop.slug)}`}>Área do cliente</a>
        </nav>}
      </header>

      <section className="pro-hero">
        <div className="pro-hero-copy">
          <p className="pro-eyebrow"><span /> CORTE · BARBA · ESTILO</p>
          <h1>O seu corte.<br /><em>Do seu jeito.</em></h1>
          <p className="pro-hero-description">Técnica apurada, conversa boa e atenção em cada detalhe. Escolha seu profissional e reserve o horário que funciona para você.</p>
          <div className="pro-hero-actions">
            <a className="pro-primary-button" href="#agendar">Agendar agora <ArrowRight size={17} /></a>
            <a className="pro-secondary-link" href="#servicos">Conhecer serviços</a>
          </div>
          <div className="pro-proof-row">
            {shop.rating_average ? <span className="pro-rating"><Star size={15} fill="currentColor" /> {shop.rating_average.toFixed(1)} <small>({reviews.length} avaliações)</small></span> : <span className="pro-rating-note">Atendimento com hora marcada</span>}
            <i />
            <span>{barbers.length} {barbers.length === 1 ? "profissional" : "profissionais"}</span>
            <i />
            <span>{shop.services.length} serviços</span>
          </div>
          {shop.address && <p className="pro-address"><MapPin size={15} /> {shop.address}</p>}
        </div>
        <figure className="pro-hero-media">
          <img src="/images/barber-hero.jpg" alt="Barbeiro trabalhando em um corte de cabelo em uma barbearia" fetchPriority="high" />
          <div className="pro-hero-shade" />
          <figcaption className="pro-photo-caption">
            <span>O RITUAL DO BOM CORTE</span>
            <strong>Precisão em cada detalhe.</strong>
          </figcaption>
          {featuredService && <div className="pro-featured-service"><span>DESTAQUE DA CASA</span><strong>{featuredService.name}</strong><small>{featuredService.duration_minutes} min <i /> {money(featuredService.price)}</small></div>}
          <a className="pro-photo-credit" href="https://unsplash.com/photos/a-man-cutting-another-mans-hair-in-a-salon-JsiH9gv73n0" target="_blank" rel="noreferrer">Foto: Kawê Rodrigues / Unsplash</a>
        </figure>
        <div className="pro-hero-bottom"><span>01</span><i /><span>AGENDAMENTO ONLINE</span></div>
      </section>

      <section className="pro-benefits" aria-label="Vantagens">
        <div><span>01</span><strong>Horário reservado</strong><small>Escolha a data e o profissional.</small></div>
        <div><span>02</span><strong>Atendimento pessoal</strong><small>Um corte pensado para você.</small></div>
        <div><span>03</span><strong>Fidelidade de verdade</strong><small>Complete 10 cortes e ganhe o próximo.</small></div>
      </section>

      <main className="booking-layout" id="agendar">
        <section className="intro">
          <div className="eyebrow"><Sparkles size={14} /> RESERVA DIRETA</div>
          <h1>Seu horário,<br /><em>do seu jeito.</em></h1>
          <p>Escolha o serviço, o profissional e o horário. Sua reserva fica confirmada na hora.</p>
          <div className="shop-meta">
            {shop.address && <span><MapPin size={16} />{shop.address}</span>}
            <span><Clock3 size={16} />Horários atualizados em tempo real</span>
          </div>
        </section>

        <section className="booking-card" aria-label="Agendar atendimento">
          <div className="card-heading">
            <div><span className="step-kicker">RESERVA ONLINE</span><h2>Agende seu horário</h2></div>
            <span className="step-count">01 <i>/ 03</i></span>
          </div>
          <form onSubmit={submitBooking}>
            <fieldset>
              <legend><span className="number">1</span>Escolha seu serviço</legend>
              <div className="service-list">
                {shop.services.map((service) => (
                  <button
                    className={`service-option ${serviceId === service.id ? "selected" : ""}`}
                    key={service.id}
                    onClick={() => {
                      setServiceId(service.id);
                      setError("");
                      setConfirmation("");
                    }}
                    type="button"
                    aria-pressed={serviceId === service.id}
                  >
                    <span className="service-icon"><Scissors size={18} /></span>
                    <span className="service-copy"><strong>{service.name}</strong><small>{service.duration_minutes} min{service.description ? ` · ${service.description}` : ""}</small></span>
                    <span className="service-price">{money(service.price)}</span>
                    <span className="radio-dot">{serviceId === service.id && <Check size={12} />}</span>
                  </button>
                ))}
                {shop.services.length === 0 && <p className="empty-note">Nenhum serviço disponível no momento.</p>}
              </div>
            </fieldset>

            <fieldset>
              <legend><span className="number">2</span>Escolha data e horário</legend>
              <label className="input-label" htmlFor="booking-date">Data do atendimento</label>
              <div className="date-control">
                <button type="button" className="date-arrow" aria-label="Dia anterior" onClick={() => {
                  const next = shiftDate(date, -1);
                  if (next >= minDate) {
                    setDate(next);
                    setError("");
                    setConfirmation("");
                  }
                }}><ArrowLeft size={17} /></button>
                <input id="booking-date" type="date" min={minDate} value={date} onChange={(event) => {
                  setDate(event.target.value);
                  setError("");
                  setConfirmation("");
                }} />
                <button type="button" className="date-arrow" aria-label="Próximo dia" onClick={() => {
                  setDate(shiftDate(date, 1));
                  setError("");
                  setConfirmation("");
                }}><ArrowRight size={17} /></button>
              </div>
              <p className="selected-date">{formatDate(date)}</p>
              {loadingSlots ? <div className="slots-loading"><span className="loader small" /> Buscando horários...</div> : (
                <div className="slots-grid">
                  {slots.map((slot) => (
                    <button
                      type="button"
                      key={`${slot.starts_at}-${slot.barber_id}`}
                      className={`slot ${selectedSlot === slot ? "active" : ""}`}
                      onClick={() => setSelectedSlot(slot)}
                      aria-label={`${formatTime(slot.starts_at, shop.timezone)} com ${slot.barber_name}`}
                    >
                      <span>{formatTime(slot.starts_at, shop.timezone)}</span>
                      <small>{slot.barber_name}</small>
                    </button>
                  ))}
                  {!slots.length && <p className="empty-note">Sem horários livres nesta data. Escolha outro dia.</p>}
                </div>
              )}
              {selectedSlot && <p className="barber-hint">Atendimento com <strong>{selectedSlot.barber_name}</strong></p>}
            </fieldset>

            <fieldset>
              <legend><span className="number">3</span>Seus dados</legend>
              <div className="form-grid">
                <label className="field full">Nome completo<input required minLength={2} maxLength={120} value={customerName} onChange={(event) => setCustomerName(event.target.value)} placeholder="Como podemos te chamar?" /></label>
                <label className="field">WhatsApp<input required type="tel" minLength={8} maxLength={20} value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="(11) 99999-9999" /></label>
                <label className="field">CPF <span className="optional">opcional</span><input inputMode="numeric" maxLength={14} value={cpf} onChange={(event) => setCpf(event.target.value)} placeholder="000.000.000-00" /></label>
                <label className="field full">Senha para acessar seus agendamentos<input required type="password" minLength={8} maxLength={128} autoComplete="new-password" value={customerPassword} onChange={(event) => setCustomerPassword(event.target.value)} placeholder="Crie ou informe sua senha (mínimo 8 caracteres)" /></label>
              </div>
              <p className="privacy-note">Use a mesma senha nos próximos agendamentos. Na Área do cliente você acompanha sua agenda e seus cortes de fidelidade.</p>
            </fieldset>

            {error && <div className="feedback error" role="alert">{error}</div>}
            {confirmation && <div className="feedback success" role="status"><Check size={17} />{confirmation}</div>}
            <button className="submit-button" type="submit" disabled={!canSubmit || submitting || !selectedService}>
              {submitting ? "Confirmando..." : "Confirmar agendamento"} {!submitting && <ArrowRight size={18} />}
            </button>
            <p className="terms">A equipe poderá entrar em contato pelo WhatsApp sobre seu agendamento.</p>
          </form>
        </section>
      </main>
      <section className="landing-services" id="servicos">
        <div className="landing-section-heading">
          <div><p className="eyebrow"><Scissors size={14} /> SERVIÇOS</p><h2>Um bom corte<br /><em>começa na escolha.</em></h2></div>
          <p>Veja os serviços disponíveis, compare o tempo de atendimento e escolha o cuidado que combina com seu estilo.</p>
        </div>
        <div className="landing-service-grid">
          {shop.services.map((service, index) => <article className={`landing-service-card ${service.is_featured ? "featured" : ""}`} key={service.id}>
            <div className="service-card-top"><span>0{index + 1} / {service.duration_minutes} MIN</span>{service.is_featured && <span className="featured-tag"><Star size={12} fill="currentColor" /> DESTAQUE</span>}</div>
            <div className="landing-service-icon"><Scissors size={21} /></div>
            <h3>{service.name}</h3>
            <p>{service.description || `Atendimento profissional de ${service.duration_minutes} minutos.`}</p>
            <div className="landing-service-meta"><span><Clock3 size={14} />{service.duration_minutes} min</span><strong>{money(service.price)}</strong></div>
            <a href="#agendar">Escolher este serviço <ArrowRight size={14} /></a>
          </article>)}
          {!shop.services.length && <p className="landing-empty-team">Os serviços estarão disponíveis em breve.</p>}
        </div>
      </section>
      <section className="craft-section">
        <div className="craft-photo">
          <img src="/images/barber-detail.jpg" alt="Detalhe do acabamento de um corte masculino feito com máquina" loading="lazy" />
          <a href="https://unsplash.com/photos/a-man-getting-his-hair-cut-by-a-hair-stylist-PDDvMlScofU" target="_blank" rel="noreferrer">Foto: Redd Francisco / Unsplash</a>
        </div>
        <div className="craft-copy">
          <p className="eyebrow">TÉCNICA NO DETALHE</p>
          <h2>Acabamento preciso.<br /><em>Estilo que permanece.</em></h2>
          <p>Cada atendimento começa entendendo o que você quer. O profissional ajusta o corte ao seu estilo e cuida do acabamento até o último detalhe.</p>
          <a className="craft-link" href="#agendar">Escolher um horário <ArrowRight size={16} /></a>
        </div>
      </section>
      <section className="landing-team" id="barbeiros">
        <div className="landing-section-heading">
          <div><p className="eyebrow"><UserRound size={14} /> NOSSA EQUIPE</p><h2>Quem cuida<br /><em>do seu estilo.</em></h2></div>
          <p>Escolha o profissional que vai atender você. As avaliações são feitas por clientes após cada serviço.</p>
        </div>
        <div className="landing-team-grid">
          {barbers.map((barber, index) => <article className="landing-barber-card" key={barber.id}>
            <div className="pro-barber-card-head"><span className="pro-barber-initials">{barber.name.split(" ").map((part) => part[0]).slice(0, 2).join("").toUpperCase()}</span><div><small>PROFISSIONAL</small><h3>{barber.name}</h3></div><span className="pro-barber-index">0{index + 1}</span></div>
            <div className="pro-barber-rating">{barber.rating_average ? <><span>{Array.from({ length: 5 }, (_, star) => <Star size={13} key={star} fill={star < Math.round(barber.rating_average as number) ? "currentColor" : "none"} />)}</span><strong>{barber.rating_average.toFixed(1)}</strong><small>({barber.rating_count} avaliações)</small></> : <span className="pro-no-rating">Avaliações após o atendimento</span>}</div>
            <a href="#agendar">Ver horários <ArrowRight size={14} /></a>
          </article>)}
          {!barbers.length && <p className="landing-empty-team">A equipe estará disponível para agendamento em breve.</p>}
        </div>
      </section>
      <section className="landing-loyalty" id="fidelidade"><div className="loyalty-promo-copy"><p className="eyebrow"><Gift size={14}/> SEU ESTILO MERECE RECOMPENSA</p><h2>10 cortes.<br /><em>O próximo é nosso.</em></h2><p>A cada atendimento concluído e pago, seu cartão ganha uma marca. Completou 10? Seu próximo corte é por nossa conta.</p><a href={`/cliente/login?barbearia=${encodeURIComponent(shop.slug)}`}>Acompanhar meu cartão <ArrowRight size={15}/></a></div><div className="landing-loyalty-card"><div><span>CARTÃO FIDELIDADE</span><Gift size={18}/></div><div className="landing-loyalty-stamps">{Array.from({length:10},(_,index)=><span key={index}>{index===9?<Crown size={14}/>:String(index+1).padStart(2,"0")}</span>)}</div><strong>Seu próximo corte, por nossa conta.</strong></div></section>
      {reviews.length > 0 && <section className="landing-reviews"><div className="landing-section-heading"><div><p className="eyebrow"><Award size={14}/> A EXPERIÊNCIA DE QUEM JÁ VEIO</p><h2>Palavra de cliente.</h2></div><div className="landing-review-average"><strong>★ {shop.rating_average?.toFixed(1)}</strong><span>avaliação média</span></div></div><div className="landing-review-grid">{reviews.slice(0,3).map((review,index)=><article className="landing-review-card" key={`${review.completed_at}-${index}`}><Quote size={19}/><p>{review.review || "Cliente avaliou este atendimento."}</p><div>{Array.from({length:review.rating},(_,star)=><Star size={12} fill="currentColor" key={star}/>)}</div><strong>{review.barber}</strong><span>{review.service}</span></article>)}</div></section>}
      <footer className="landing-footer"><a className="pro-brand" href={`/?barbearia=${encodeURIComponent(shop.slug)}`}><span className="pro-brand-mark"><Scissors size={19} /></span><span className="pro-brand-type"><strong>{shop.name}</strong><small>BARBEARIA</small></span></a><span>© {new Date().getFullYear()} {shop.name}. Todos os direitos reservados.</span><a href={`/painel/login?barbearia=${encodeURIComponent(shop.slug)}`}>Acesso da equipe</a></footer>
    </div>
  );
}
