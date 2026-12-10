import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowRight, CalendarDays, Check, Clock3, Gift, LogOut, Scissors, Star, UserRound, X } from "lucide-react";
import toast from "react-hot-toast";
import { clientApi, publicApi } from "../services/api";

type CustomerAppointment = {
  id: number;
  starts_at: string;
  status: string;
  service: string;
  barber: string;
  price: string;
  payment_method: string;
  payment_status: string;
  change_due: string;
  loyalty_redeemed: boolean;
  rating: number | null;
  review: string;
  shop_name: string;
  shop_slug: string;
};

type LoyaltyStampData = { number: number; date: string; service: string; barber: string };

type CustomerData = {
  name: string;
  phone: string;
  shop_name: string;
  loyalty_stamps: number;
  loyalty_rewards: number;
  loyalty_cycle: number;
  total_cuts: number;
  total_spent: string;
  shops: { name: string; slug: string; address: string }[];
  loyalty_card: LoyaltyStampData[];
  appointments: CustomerAppointment[];
};

type BookingShop = {
  timezone: string;
  services: { id: number; name: string; description: string; duration_minutes: number; price: string }[];
};
type BookingSlot = { starts_at: string; barber_id: number; barber_name: string };

const statusNames: Record<string, string> = {
  booked: "Reservado",
  confirmed: "Confirmado",
  completed: "Concluído",
  cancelled: "Cancelado",
  no_show: "Não compareceu",
};

function formatDate(value: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    weekday: "short",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function money(value: string) {
  return Number(value).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function todayForTimezone(timeZone: string) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const part = (type: string) => parts.find((item) => item.type === type)?.value ?? "";
  return `${part("year")}-${part("month")}-${part("day")}`;
}

function formatSlotTime(value: string, timeZone: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone,
  }).format(new Date(value));
}

export function CustomerLoginPage() {
  const navigate = useNavigate();
  const [slug, setSlug] = useState(new URLSearchParams(window.location.search).get("barbearia") || "");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const shopSlug = slug.trim();
    if (!shopSlug) {
      toast.error("Informe o endereço da sua barbearia.");
      return;
    }
    setSubmitting(true);
    try {
      const { data } = await publicApi.post<{ access: string }>(
        `/public/shops/${encodeURIComponent(shopSlug)}/client/login/`,
        { phone, password },
      );
      localStorage.setItem("client_access_token", data.access);
      navigate(`/cliente/${encodeURIComponent(shopSlug)}`, { replace: true });
    } catch {
      toast.error("Telefone ou senha inválidos.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-screen min-h-screen">
      <Link className="login-back" to={slug ? `/?barbearia=${encodeURIComponent(slug)}` : "/acessar"}>Voltar</Link>
      <section className="login-card">
        <span className="login-mark"><UserRound size={22} /></span>
        <p className="eyebrow">ÁREA DO CLIENTE</p>
        <h1>Acompanhe seus cortes</h1>
        <p className="login-description">Veja seus próximos horários, histórico e progresso no cartão fidelidade.</p>
        <form className="login-form" onSubmit={signIn}>
          <label className="field">Endereço da barbearia
            <input required autoCapitalize="none" autoComplete="url" value={slug} onChange={(event) => setSlug(event.target.value.toLowerCase().trim())} placeholder="Ex.: barbearia-central" />
          </label>
          <label className="field">WhatsApp
            <input required type="tel" value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="(11) 99999-9999" />
          </label>
          <label className="field">Senha
            <input required type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} />
          </label>
          <button className="login-button" type="submit" disabled={submitting}>{submitting ? "Entrando..." : "Entrar na minha conta"}</button>
        </form>
        <small className="login-footnote">Crie sua senha ao fazer seu primeiro agendamento.</small>
        <Link className="login-role-link" to="/acessar">Ver outras opções de acesso</Link>
      </section>
    </main>
  );
}

export function CustomerDashboard() {
  const { slug = "" } = useParams<{ slug: string }>();
  const navigate = useNavigate();
  const [data, setData] = useState<CustomerData | null>(null);
  const [loading, setLoading] = useState(true);
  const [barbershopPaused, setBarbershopPaused] = useState(false);
  const [bookingOpen, setBookingOpen] = useState(false);
  const [refreshVersion, setRefreshVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    clientApi.get<CustomerData>(`/client/shops/${encodeURIComponent(slug)}/`, { signal: controller.signal })
      .then(({ data: result }) => setData(result))
      .catch((cause) => {
        if (controller.signal.aborted) return;
        if (cause?.response?.status === 402) {
          setBarbershopPaused(true);
          return;
        }
        localStorage.removeItem("client_access_token");
        toast.error(cause?.response?.data?.detail || "Entre novamente para acessar sua conta.");
        navigate(`/cliente/login?barbearia=${encodeURIComponent(slug)}`, { replace: true });
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [navigate, refreshVersion, slug]);

  function signOut() {
    localStorage.removeItem("client_access_token");
    navigate(`/cliente/login?barbearia=${encodeURIComponent(slug)}`, { replace: true });
  }

  async function saveRating(appointmentId: number, rating: number, review: string) {
    try {
      await clientApi.post(`/client/appointments/${appointmentId}/rating/`, { rating, review });
      setData((current) => current ? {
        ...current,
        appointments: current.appointments.map((appointment) => appointment.id === appointmentId
          ? { ...appointment, rating, review } : appointment),
      } : current);
      toast.success("Obrigado pela avaliação!");
    } catch (cause: any) {
      toast.error(cause?.response?.data?.detail || "Não foi possível salvar sua avaliação.");
    }
  }

  if (loading) return <main className="loading-screen"><span className="loader" />Carregando sua conta...</main>;
  if (barbershopPaused) return <main className="customer-paused"><Scissors size={28}/><p className="eyebrow">ÁREA DO CLIENTE</p><h1>Voltamos em breve.</h1><p>O sistema desta barbearia está temporariamente pausado. Fale com a equipe para saber mais.</p><Link to={`/?barbearia=${encodeURIComponent(slug)}`}>Voltar para a página da barbearia</Link></main>;

  return (
    <main className="staff-screen min-h-screen">
      <header className="staff-header">
        <Link className="portal-brand" to={`/?barbearia=${encodeURIComponent(slug)}`}><span className="brand-mark"><Scissors size={20} /></span><span><strong>{data?.shop_name || "Barbearia"}</strong><small>ÁREA DO CLIENTE</small></span></Link>
        <div className="staff-header-user"><span className="staff-user-name"><UserRound size={15} />{data?.name}</span><button type="button" className="logout-button" onClick={signOut} aria-label="Sair"><LogOut size={17} /></button></div>
      </header>
      <section className="staff-content customer-content">
        <div className="staff-title-row"><div><p className="eyebrow"><Scissors size={14} /> SUA CONTA</p><h1>Olá, {data?.name.split(" ")[0]}.</h1><p className="staff-subtitle">Seus horários e seu histórico ficam reunidos aqui.</p></div><button className="refresh-button customer-book-link" type="button" aria-expanded={bookingOpen} onClick={() => setBookingOpen((open) => !open)}>{bookingOpen ? "Fechar agendamento" : data?.appointments.length ? "Agendar outro corte" : "Agendar primeiro corte"}</button></div>
        <div className="customer-summary-grid"><article><span>CORTES REALIZADOS</span><strong>{data?.total_cuts ?? 0}</strong></article><article><span>TOTAL GASTO NA PLATAFORMA</span><strong>{money(data?.total_spent || "0")}</strong></article><article><span>HISTORICO COMPLETO</span><strong>{data?.appointments.length ?? 0}<small> atendimentos</small></strong></article></div>
        <section className="customer-network-shops"><div className="section-heading"><div><p className="eyebrow">REDE BARBEARIA MDM</p><h2>Agende em outra barbearia</h2></div><span>{data?.shops.length ?? 0} unidades</span></div><div className="customer-network-grid">{data?.shops.map((shop) => <Link className={shop.slug === slug ? "customer-network-shop current" : "customer-network-shop"} key={shop.slug} to={`/cliente/${encodeURIComponent(shop.slug)}`}><strong>{shop.name}</strong><span>{shop.address || "Ver servicos e horarios"}</span><small>{shop.slug === slug ? "Cartao fidelidade desta unidade" : "Agendar atendimento"} <ArrowRight size={13} /></small></Link>)}</div></section>
        {bookingOpen && <CustomerBookingForm
          slug={slug}
          onClose={() => setBookingOpen(false)}
          onBooked={() => {
            setBookingOpen(false);
            setRefreshVersion((version) => version + 1);
          }}
        />}
        <section className="loyalty-card">
          <div className="loyalty-card-heading"><span className="loyalty-gift"><Gift size={20} /></span><div><p className="eyebrow">CARTÃO FIDELIDADE</p><h2>Seu próximo corte grátis</h2></div></div>
          <div className="loyalty-stamps" aria-label={`${data?.loyalty_stamps ?? 0} de 10 cortes`}>
            {Array.from({ length: 10 }, (_, index) => {
              const mark = data?.loyalty_card?.find((item) => item.number === index + 1);
              const filled = Boolean(mark) || index < (data?.loyalty_stamps ?? 0);
              return <div className="loyalty-stamp-cell" key={index} title={mark ? `${mark.service} · ${formatDate(mark.date)}` : "Corte ainda não realizado"}><span className={filled ? "stamp filled" : "stamp"}>{filled ? <Check size={13} /> : index + 1}</span><small>{mark ? formatStampDate(mark.date) : "—"}</small></div>;
            })}
          </div>
          <div className="loyalty-card-footer"><span>{data?.loyalty_stamps ?? 0} de 10 cortes concluídos · cartão {data?.loyalty_cycle ?? 1}</span><strong>{data?.loyalty_rewards ?? 0} corte(s) grátis disponível(is)</strong></div>
        </section>
        <section className="customer-history">
          <div className="section-heading"><div><p className="eyebrow">AGENDA E HISTÓRICO</p><h2>Seus atendimentos</h2></div><span className="history-count">{data?.appointments.length ?? 0} registro(s)</span></div>
          {!data?.appointments.length ? <div className="staff-empty"><CalendarDays size={24} /><strong>Você ainda não tem atendimentos</strong><span>Escolha um horário para começar.</span></div> : data.appointments.map((appointment) => (
            <article className="customer-appointment" key={appointment.id}>
              <div className="customer-appointment-date"><Clock3 size={16} /><strong>{formatDate(appointment.starts_at)}</strong></div>
              <div><strong>{appointment.service}</strong><span>Com {appointment.barber}</span><Link to={`/cliente/${encodeURIComponent(appointment.shop_slug)}`}>{appointment.shop_name}</Link></div>
              <div><span className={statusClassName(appointment.status)}>{statusNames[appointment.status] || appointment.status}</span><span>{appointment.payment_status}{appointment.payment_method ? ` · ${appointment.payment_method}` : ""}</span></div>
              <div><strong>{appointment.loyalty_redeemed ? "Corte fidelidade" : money(appointment.price)}</strong>{Number(appointment.change_due) > 0 && <span>Troco: {money(appointment.change_due)}</span>}</div>
              {appointment.status === "completed" && <ReviewForm appointment={appointment} onSave={saveRating} />}
            </article>
          ))}
        </section>
      </section>
    </main>
  );
}

function CustomerBookingForm({ slug, onClose, onBooked }: {
  slug: string;
  onClose: () => void;
  onBooked: () => void;
}) {
  const [shop, setShop] = useState<BookingShop | null>(null);
  const [serviceId, setServiceId] = useState<number | null>(null);
  const [date, setDate] = useState("");
  const [slots, setSlots] = useState<BookingSlot[]>([]);
  const [selectedSlot, setSelectedSlot] = useState<BookingSlot | null>(null);
  const [loadingShop, setLoadingShop] = useState(true);
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const shopPath = `/public/shops/${encodeURIComponent(slug)}`;
  const selectedService = shop?.services.find((service) => service.id === serviceId) || null;

  useEffect(() => {
    const controller = new AbortController();
    publicApi.get<BookingShop>(`${shopPath}/`, { signal: controller.signal })
      .then(({ data: result }) => {
        setShop(result);
        setServiceId(result.services[0]?.id ?? null);
        setDate(todayForTimezone(result.timezone));
      })
      .catch((cause: any) => {
        if (!controller.signal.aborted) {
          setError(cause?.response?.data?.detail || "N\u00e3o foi poss\u00edvel carregar os servi\u00e7os.");
        }
      })
      .finally(() => { if (!controller.signal.aborted) setLoadingShop(false); });
    return () => controller.abort();
  }, [shopPath]);

  useEffect(() => {
    if (!serviceId || !date) return;
    const controller = new AbortController();
    setLoadingSlots(true);
    setSelectedSlot(null);
    publicApi.get<{ slots: BookingSlot[] }>(
      `${shopPath}/availability/?service_id=${serviceId}&date=${date}`,
      { signal: controller.signal },
    )
      .then(({ data: result }) => setSlots(result.slots))
      .catch((cause: any) => {
        if (!controller.signal.aborted) {
          setSlots([]);
          setError(cause?.response?.data?.detail || "N\u00e3o foi poss\u00edvel carregar os hor\u00e1rios.");
        }
      })
      .finally(() => { if (!controller.signal.aborted) setLoadingSlots(false); });
    return () => controller.abort();
  }, [date, serviceId, shopPath]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedService || !selectedSlot) return;
    setSubmitting(true);
    setError("");
    try {
      const { data: appointment } = await clientApi.post<{ starts_at: string; barber: string }>(
        `/client/shops/${encodeURIComponent(slug)}/appointments/`,
        {
          service_id: selectedService.id,
          starts_at: selectedSlot.starts_at,
          barber_id: selectedSlot.barber_id,
        },
      );
      toast.success(`Agendamento confirmado para ${formatSlotTime(appointment.starts_at, shop?.timezone || "America/Sao_Paulo")} com ${appointment.barber}.`);
      onBooked();
    } catch (cause: any) {
      const message = cause?.response?.data?.detail || "N\u00e3o foi poss\u00edvel agendar. Escolha outro hor\u00e1rio.";
      setError(message);
      toast.error(message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <section className="customer-booking-panel" aria-label="Agendar atendimento">
      <div className="customer-booking-heading">
        <div><p className="eyebrow"><CalendarDays size={14} /> NOVO AGENDAMENTO</p><h2>Escolha seu próximo horário</h2><p>Seus dados de cliente já estão vinculados à sua conta.</p></div>
        <button type="button" className="customer-booking-close" onClick={onClose} aria-label="Fechar agendamento"><X size={18} /></button>
      </div>
      {loadingShop ? <div className="staff-empty"><span className="loader" />Carregando serviços...</div> : error && !shop ? <div className="feedback error" role="alert">{error}</div> : !shop ? null : (
        <form className="customer-booking-form" onSubmit={submit}>
          <div className="customer-booking-services">
            <p className="customer-booking-label">1. Escolha o serviço</p>
            {shop.services.map((service) => <button type="button" className={`customer-service-choice ${service.id === serviceId ? "selected" : ""}`} key={service.id} onClick={() => { setServiceId(service.id); setError(""); }}>
              <span><strong>{service.name}</strong><small>{service.duration_minutes} min</small></span><strong>{money(service.price)}</strong>
            </button>)}
            {!shop.services.length && <p className="staff-empty">Nenhum serviço está disponível.</p>}
          </div>
          <div className="customer-booking-date">
            <label className="customer-booking-label" htmlFor="customer-booking-date">2. Escolha a data</label>
            <input id="customer-booking-date" type="date" min={todayForTimezone(shop.timezone)} value={date} onChange={(event) => { setDate(event.target.value); setError(""); }} />
          </div>
          <div className="customer-booking-times">
            <p className="customer-booking-label">3. Horários disponíveis</p>
            {loadingSlots ? <div className="slots-loading"><span className="loader small" />Buscando horários...</div> : (
              <div className="customer-slot-grid">{slots.map((slot) => <button type="button" key={`${slot.starts_at}-${slot.barber_id}`} className={`customer-slot ${selectedSlot === slot ? "selected" : ""}`} onClick={() => setSelectedSlot(slot)}>
                <strong>{formatSlotTime(slot.starts_at, shop.timezone)}</strong><small>{slot.barber_name}</small>
              </button>)}{!slots.length && <p className="staff-empty">Não há horários livres nesta data. Escolha outro dia.</p>}</div>
            )}
          </div>
          {error && <div className="feedback error" role="alert">{error}</div>}
          <button className="customer-booking-submit" type="submit" disabled={!selectedService || !selectedSlot || submitting || loadingSlots}>
            {submitting ? "Confirmando..." : "Confirmar agendamento"}{!submitting && <ArrowRight size={16} />}
          </button>
        </form>
      )}
    </section>
  );
}

function statusClassName(status: string) {
  return `status-badge status-${status}`;
}

function formatStampDate(value: string) {
  return new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit" }).format(new Date(value));
}

function ReviewForm({ appointment, onSave }: {
  appointment: CustomerAppointment;
  onSave: (appointmentId: number, rating: number, review: string) => Promise<void>;
}) {
  const [rating, setRating] = useState(appointment.rating || 0);
  const [review, setReview] = useState(appointment.review || "");
  const [saving, setSaving] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!rating) return;
    setSaving(true);
    await onSave(appointment.id, rating, review);
    setSaving(false);
  }
  return (
    <form className="customer-review" onSubmit={submit}>
      <span>{appointment.rating ? "Sua avaliação" : "Como foi seu atendimento?"}</span>
      <div className="rating-buttons" role="group" aria-label="Nota de 1 a 5">
        {Array.from({ length: 5 }, (_, index) => <button type="button" key={index} aria-label={`${index + 1} estrelas`} onClick={() => setRating(index + 1)}><Star size={17} fill={index < rating ? "currentColor" : "none"} /></button>)}
      </div>
      <textarea maxLength={500} value={review} onChange={(event) => setReview(event.target.value)} placeholder="Conte como foi o atendimento (opcional)" />
      <button className="review-submit" type="submit" disabled={!rating || saving}>{saving ? "Salvando..." : appointment.rating ? "Atualizar avaliação" : "Enviar avaliação"}</button>
    </form>
  );
}
