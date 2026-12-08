import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CalendarDays, Check, Clock3, Gift, LogOut, Scissors, Star, UserRound } from "lucide-react";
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
};

type LoyaltyStampData = { number: number; date: string; service: string; barber: string };

type CustomerData = {
  name: string;
  phone: string;
  loyalty_stamps: number;
  loyalty_rewards: number;
  loyalty_cycle: number;
  loyalty_card: LoyaltyStampData[];
  appointments: CustomerAppointment[];
};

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

export function CustomerLoginPage() {
  const navigate = useNavigate();
  const [slug, setSlug] = useState(new URLSearchParams(window.location.search).get("barbearia") || "");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!slug.trim()) {
      toast.error("Informe a barbearia.");
      return;
    }
    setSubmitting(true);
    try {
      const { data } = await publicApi.post<{ access: string }>(
        `/public/shops/${encodeURIComponent(slug.trim())}/client/login/`,
        { phone, password },
      );
      localStorage.setItem("client_access_token", data.access);
      navigate(`/cliente/${encodeURIComponent(slug.trim())}`, { replace: true });
    } catch {
      toast.error("Telefone ou senha inválidos.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-screen min-h-screen">
      <Link className="login-back" to="/?barbearia=barbearia-demo">Voltar ao agendamento</Link>
      <section className="login-card">
        <span className="login-mark"><UserRound size={22} /></span>
        <p className="eyebrow">ÁREA DO CLIENTE</p>
        <h1>Acompanhe seus cortes</h1>
        <p className="login-description">Veja seus próximos horários, histórico e progresso no cartão fidelidade.</p>
        <form className="login-form" onSubmit={signIn}>
          <label className="field">Identificador da barbearia
            <input required autoCapitalize="none" value={slug} onChange={(event) => setSlug(event.target.value)} placeholder="barbearia-demo" />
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
  }, [navigate, slug]);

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
        <Link className="portal-brand" to={`/?barbearia=${encodeURIComponent(slug)}`}><span className="brand-mark"><Scissors size={20} /></span><span><strong>Barbearia</strong><small>ÁREA DO CLIENTE</small></span></Link>
        <div className="staff-header-user"><span className="staff-user-name"><UserRound size={15} />{data?.name}</span><button type="button" className="logout-button" onClick={signOut} aria-label="Sair"><LogOut size={17} /></button></div>
      </header>
      <section className="staff-content customer-content">
        <div className="staff-title-row"><div><p className="eyebrow"><Scissors size={14} /> SUA CONTA</p><h1>Olá, {data?.name.split(" ")[0]}.</h1><p className="staff-subtitle">Seus horários e seu histórico ficam reunidos aqui.</p></div><Link className="refresh-button customer-book-link" to={`/?barbearia=${encodeURIComponent(slug)}`}>Agendar outro corte</Link></div>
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
              <div><strong>{appointment.service}</strong><span>Com {appointment.barber}</span></div>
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
