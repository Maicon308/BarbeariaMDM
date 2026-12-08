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
  MapPin,
  Quote,
  Scissors,
  ShieldCheck,
  Sparkles,
  Star,
  UserRound,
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
  const shopSlug = routeParams.slug || new URLSearchParams(window.location.search).get("barbearia") || "barbearia-demo";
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
      <header className="topbar" id="top">
        <a className="brand" href="/" aria-label="Página inicial">
          <span className="brand-mark"><Scissors size={21} /></span>
          <span className="brand-name">{shop.name}<small>BARBEARIA</small></span>
        </a>
        <nav className="landing-nav" aria-label="Navegação principal"><a href="#servicos">Serviços</a><a href="#barbeiros">Barbeiros</a><a href="#fidelidade">Fidelidade</a></nav>
        <div className="topbar-actions">
          <a className="client-login-link" href={`/cliente/login?barbearia=${encodeURIComponent(shop.slug)}`}>Área do cliente</a>
          <span className="topbar-note"><ShieldCheck size={15} /> Agendamento seguro</span>
        </div>
      </header>

      <section className="landing-hero">
        <div className="landing-hero-copy">
          <p className="landing-kicker"><span /> EXPERIÊNCIA PREMIUM · {shop.name.toUpperCase()}</p>
          <h1>Seu estilo.<br /><em>Sua assinatura.</em></h1>
          <p className="landing-hero-description">Mais que um corte, um momento para você. Atendimento preciso, ambiente exclusivo e o cuidado de quem entende de estilo.</p>
          <div className="landing-hero-actions"><a className="landing-primary" href="#agendar">Reservar meu horário <ArrowRight size={17} /></a><a className="landing-secondary" href="#servicos">Conhecer serviços</a></div>
          <div className="landing-proof"><div className="landing-proof-stars">{Array.from({ length: 5 }, (_, index) => <Star size={14} fill="currentColor" key={index} />)}</div><strong>{shop.rating_average ? `${shop.rating_average.toFixed(1)} / 5` : "Experiência de excelência"}</strong><span>{shop.rating_average ? `· ${reviews.length} avaliações` : "· Atendimento feito para você"}</span></div>
          <div className="landing-location"><MapPin size={15} /><span>{shop.address || "Um espaço feito para cuidar de você"}</span><i /> <Clock3 size={15} /><span>Seg–Sáb · 09h–19h</span></div>
        </div>
        <div className="landing-hero-art" aria-label="Ilustração de um barbeiro em uma barbearia sofisticada">
          <div className="landing-art-glow" />
          <div className="landing-art-frame"><div className="landing-art-noise" /><svg className="barber-portrait" viewBox="0 0 420 520" role="img" aria-hidden="true"><defs><linearGradient id="portraitCoat" x1="0" x2="1"><stop stopColor="#090909"/><stop offset=".45" stopColor="#28221a"/><stop offset="1" stopColor="#090909"/></linearGradient><linearGradient id="portraitSkin" x1="0" x2="1"><stop stopColor="#805337"/><stop offset=".55" stopColor="#c08d63"/><stop offset="1" stopColor="#513b2b"/></linearGradient><linearGradient id="portraitGold" x1="0" x2="1"><stop stopColor="#9b702d"/><stop offset=".5" stopColor="#f2c76d"/><stop offset="1" stopColor="#6d4717"/></linearGradient></defs><path d="M40 500c13-116 73-183 170-183s157 67 170 183H40Z" fill="url(#portraitCoat)"/><path d="M116 161c0-76 38-126 94-126 57 0 94 50 94 126v43c0 64-43 112-94 112-52 0-94-48-94-112v-43Z" fill="url(#portraitSkin)"/><path d="M103 173c-15-84 21-148 91-159 74-12 125 34 128 111 1 28-7 53-19 74-2-46-15-77-40-96-29 29-80 45-147 42-2 31 1 56 9 78-18-12-22-31-22-50Z" fill="#11100e"/><path d="M158 242c16 13 37 19 57 19 21 0 42-6 57-19-5 42-27 66-57 66-30 0-52-24-57-66Z" fill="#39281e"/><path d="M151 194c16-10 34-12 51-5M222 189c17-7 36-5 51 5" fill="none" stroke="#211a15" strokeWidth="8" strokeLinecap="round"/><path d="M178 218h2m62 0h2" stroke="#171311" strokeWidth="9" strokeLinecap="round"/><path d="M143 324l67 90 67-90" fill="none" stroke="url(#portraitGold)" strokeWidth="4" opacity=".7"/><path d="M107 499c15-75 43-121 103-143l-44 143m147 0c-15-75-43-121-103-143l44 143" fill="#151411"/><path d="M84 439h252M70 466h280" stroke="url(#portraitGold)" strokeWidth="2" opacity=".42"/></svg><div className="landing-art-caption"><span>01 / {shop.services.length.toString().padStart(2,"0")}</span><strong>O ritual do bom corte</strong></div></div>
          {featuredService && <div className="landing-feature-card"><span><Crown size={14} /> SERVIÇO EM DESTAQUE</span><strong>{featuredService.name}</strong><small>{featuredService.duration_minutes} min · {money(featuredService.price)}</small></div>}
          <div className="landing-roundel"><Scissors size={25} /><span>EST. 2024</span></div>
        </div>
        <div className="landing-hero-index"><span>SCROLL PARA DESCOBRIR</span><i /></div>
      </section>

      <section className="landing-ribbon"><span>PRECISÃO</span><i>✦</i><span>ESTILO</span><i>✦</i><span>EXPERIÊNCIA</span><i>✦</i><span>CONFIANÇA</span><i>✦</i><span>PRECISÃO</span></section>

      <main className="booking-layout" id="agendar">
        <section className="intro">
          <div className="eyebrow"><Sparkles size={14} /> CUIDADO NOS DETALHES</div>
          <h1>Seu próximo<br /><em>bom corte</em> começa aqui.</h1>
          <p>Escolha o serviço e o melhor horário. A gente cuida do resto.</p>
          <div className="shop-meta">
            {shop.address && <span><MapPin size={16} />{shop.address}</span>}
            <span><Clock3 size={16} />Horários disponíveis em tempo real</span>
          </div>
          <div className="intro-rule" />
          <div className="quote">
            <span className="quote-mark">“</span>
            <p>Estilo não é o que você veste.<br />É como você se sente.</p>
            <span className="quote-caption">MARQUE SEU MOMENTO</span>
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
        <div className="landing-section-heading"><div><p className="eyebrow"><Scissors size={14} /> NOSSO MENU</p><h2>O cuidado está<br /><em>em cada detalhe.</em></h2></div><p>Serviços feitos para realçar o que você tem de melhor. Escolha seu ritual e reserve seu momento.</p></div>
        <div className="landing-service-grid">{shop.services.map((service, index) => <article className={`landing-service-card ${service.is_featured ? "featured" : ""}`} key={service.id}><div className="service-card-top"><span>0{index + 1} / SERVIÇO</span>{service.is_featured && <span className="featured-tag"><Crown size={12} /> FAVORITO</span>}</div><div className="landing-service-icon"><Scissors size={21} /></div><h3>{service.name}</h3><p>{service.description || "Técnica refinada e acabamento impecável para o seu estilo."}</p><div className="landing-service-meta"><span><Clock3 size={14} />{service.duration_minutes} min</span><strong>{money(service.price)}</strong></div><a href="#agendar">Agendar este serviço <ArrowRight size={14} /></a></article>)}</div>
      </section>
      <section className="landing-team" id="barbeiros"><div className="landing-section-heading"><div><p className="eyebrow"><UserRound size={14} /> QUEM CUIDA DO SEU ESTILO</p><h2>Mãos experientes.<br /><em>Resultado pessoal.</em></h2></div><p>Profissionais atentos aos detalhes, à conversa e ao corte que combina com você.</p></div><div className="landing-team-grid">{barbers.map((barber,index)=><article className="landing-barber-card" key={barber.id}><div className="landing-barber-portrait"><span>0{index+1}</span><UserRound size={46}/></div><h3>{barber.name}</h3><p>BARBEIRO · ESPECIALISTA EM ESTILO</p><div className="barber-rating">{Array.from({length:5},(_,star)=><Star size={13} key={star} fill={barber.rating_average && star < Math.round(barber.rating_average) ? "currentColor" : "none"}/>) }<span>{barber.rating_average ? `${barber.rating_average} · ${barber.rating_count} avaliações` : "Novo por aqui"}</span></div></article>)}{!barbers.length&&<p className="landing-empty-team">Nosso time está preparando os próximos horários para você.</p>}</div></section>
      <section className="landing-loyalty" id="fidelidade"><div className="loyalty-promo-copy"><p className="eyebrow"><Gift size={14}/> SEU ESTILO MERECE RECOMPENSA</p><h2>10 cortes.<br /><em>O próximo é nosso.</em></h2><p>A cada atendimento concluído e pago, seu cartão ganha uma marca. Completou 10? Seu próximo corte é por nossa conta.</p><a href={`/cliente/login?barbearia=${encodeURIComponent(shop.slug)}`}>Acompanhar meu cartão <ArrowRight size={15}/></a></div><div className="landing-loyalty-card"><div><span>CARTÃO FIDELIDADE</span><Gift size={18}/></div><div className="landing-loyalty-stamps">{Array.from({length:10},(_,index)=><span key={index}>{index===9?<Crown size={14}/>:String(index+1).padStart(2,"0")}</span>)}</div><strong>Seu próximo corte, por nossa conta.</strong></div></section>
      {reviews.length > 0 && <section className="landing-reviews"><div className="landing-section-heading"><div><p className="eyebrow"><Award size={14}/> A EXPERIÊNCIA DE QUEM JÁ VEIO</p><h2>Palavra de cliente.</h2></div><div className="landing-review-average"><strong>★ {shop.rating_average?.toFixed(1)}</strong><span>avaliação média</span></div></div><div className="landing-review-grid">{reviews.slice(0,3).map((review,index)=><article className="landing-review-card" key={`${review.completed_at}-${index}`}><Quote size={19}/><p>{review.review || "Atendimento excelente, ambiente impecável e resultado do jeito que eu queria."}</p><div>{Array.from({length:review.rating},(_,star)=><Star size={12} fill="currentColor" key={star}/>)}</div><strong>{review.barber}</strong><span>{review.service}</span></article>)}</div></section>}
      <footer className="landing-footer"><a className="brand" href="#top"><span className="brand-mark"><Scissors size={20}/></span><span className="brand-name">{shop.name}<small>BARBEARIA</small></span></a><span>© {new Date().getFullYear()} {shop.name}. Feito para cuidar bem de você.</span><a href={`/painel/login?barbearia=${encodeURIComponent(shop.slug)}`}>Área da equipe</a></footer>
    </div>
  );
}
