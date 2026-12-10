import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { CalendarDays, Check, Clock3, Gift, LogOut, RefreshCw, Scissors, Search, UserRound, Users, X } from "lucide-react";
import toast from "react-hot-toast";
import { api, WS_BASE_URL } from "../services/api";
import TeamManagement from "./TeamManagement";
import ServiceManagement from "./ServiceManagement";

type Shop = {
  name: string;
  slug: string;
  role: string;
  role_display: string;
  user_name: string;
  timezone: string;
  rating_average: number | null;
  rating_count: number;
  is_platform_admin: boolean;
};

type Subscription = { is_active: boolean; plan: { name: string; is_trial: boolean } | null; show_countdown: boolean; days_remaining: number | null; subscription_required: boolean };

type Appointment = {
  id: number;
  starts_at: string;
  ends_at: string;
  status: "booked" | "confirmed" | "completed" | "cancelled" | "no_show";
  client_name: string;
  phone: string;
  service_name: string;
  price: string;
  barber_name: string;
  payment_method: string;
  payment_method_display: string;
  payment_status: string;
  amount_received: string | null;
  change_due: string;
  loyalty_redeemed: boolean;
  client_loyalty_stamps: number;
  client_loyalty_rewards: number;
};

type Page<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};

const statusLabels: Record<Appointment["status"], string> = {
  booked: "Reservado",
  confirmed: "Confirmado",
  completed: "Concluído",
  cancelled: "Cancelado",
  no_show: "Não compareceu",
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

function formatTime(value: string, timeZone: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone,
  }).format(new Date(value));
}

function formatShortDate(value: string, timeZone: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone,
  }).format(new Date(value));
}

function formatCurrency(value: string) {
  return Number(value).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function errorMessage(cause: any) {
  const payload = cause?.response?.data;
  const detail = payload?.detail;
  if (typeof detail === "string") return detail;
  if (typeof detail?.message === "string") return detail.message;
  if (typeof payload?.message === "string") return payload.message;
  const firstFieldError = Object.values(cause?.response?.data ?? {})
    .flatMap((value: any) => Array.isArray(value) ? value : [value])
    .find((value) => typeof value === "string");
  return firstFieldError || "Não foi possível carregar os dados. Tente novamente.";
}

function statusClass(status: Appointment["status"]) {
  return `status-badge status-${status}`;
}

export default function StaffDashboard() {
  const { slug = "" } = useParams<{ slug: string }>();
  const navigate = useNavigate();
  const [shop, setShop] = useState<Shop | null>(null);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [filterDate, setFilterDate] = useState("");
  const [filterStatus, setFilterStatus] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [pageInfo, setPageInfo] = useState<Page<Appointment> | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshVersion, setRefreshVersion] = useState(0);
  const [updatingId, setUpdatingId] = useState<number | null>(null);
  const [section, setSection] = useState<"agenda" | "equipe" | "servicos">("agenda");
  const [checkout, setCheckout] = useState<Appointment | null>(null);
  const [paymentMethod, setPaymentMethod] = useState("pix");
  const [cashReceived, setCashReceived] = useState("");
  const [subscription, setSubscription] = useState<Subscription | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api.get<Shop>(`/staff/shops/${encodeURIComponent(slug)}/`, { signal: controller.signal })
      .then(({ data }) => {
        setShop(data);
        setFilterDate(todayInTimezone(data.timezone));
      })
      .catch((cause) => {
        if (controller.signal.aborted) return;
        if (cause?.response?.status === 402) {
          navigate(`/assinatura?barbearia=${encodeURIComponent(slug)}`, { replace: true });
          return;
        }
        toast.error(errorMessage(cause));
        if (cause?.response?.status === 403 || cause?.response?.status === 404) {
          localStorage.removeItem("access_token");
          localStorage.removeItem("refresh_token");
          navigate("/painel/login", { replace: true });
        }
      });
    return () => controller.abort();
  }, [navigate, slug]);

  useEffect(() => {
    if (!shop || (shop.role !== "owner" && shop.role !== "admin")) return;
    api.get<{ subscription: Subscription }>(`/staff/shops/${encodeURIComponent(slug)}/subscription/`)
      .then(({ data }) => setSubscription(data.subscription))
      .catch(() => setSubscription(null));
  }, [shop, slug]);

  useEffect(() => {
    if (!filterDate) return;
    const controller = new AbortController();
    const searchTimer = window.setTimeout(() => {
      setLoading(true);
      api.get<Page<Appointment>>(
        `/staff/shops/${encodeURIComponent(slug)}/appointments/`,
        {
          signal: controller.signal,
          params: {
            date: filterDate,
            status: filterStatus || undefined,
            search: search.trim() || undefined,
            page,
          },
        },
      )
        .then(({ data }) => {
          setPageInfo(data);
          setAppointments(data.results);
        })
        .catch((cause) => {
          if (!controller.signal.aborted) toast.error(errorMessage(cause));
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    }, 180);
    return () => {
      window.clearTimeout(searchTimer);
      controller.abort();
    };
  }, [filterDate, filterStatus, page, refreshVersion, search, slug]);

  useEffect(() => {
    if (!filterDate) return;
    const socket = new WebSocket(
      `${WS_BASE_URL}/ws/shops/${encodeURIComponent(slug)}/availability/`,
    );
    socket.onmessage = (event) => {
      try {
        const notification = JSON.parse(event.data) as { type?: string; date?: string };
        if (notification.type === "availability.changed" && notification.date === filterDate) {
          setRefreshVersion((version) => version + 1);
        }
      } catch {
        // O painel continua funcionando se uma mensagem em tempo real vier inválida.
      }
    };
    return () => socket.close();
  }, [filterDate, slug]);

  const counts = useMemo(() => ({
    total: pageInfo?.count ?? appointments.length,
    booked: appointments.filter((item) => item.status === "booked").length,
    confirmed: appointments.filter((item) => item.status === "confirmed").length,
    revenue: appointments
      .filter((item) => item.status === "completed" && item.payment_status === "paid")
      .reduce((sum, item) => sum + Math.max(0, Number(item.amount_received || 0) - Number(item.change_due || 0)), 0),
  }), [appointments, pageInfo]);

  const updateStatus = useCallback(async (appointment: Appointment, status: Appointment["status"]) => {
    setUpdatingId(appointment.id);
    try {
      await api.patch(
        `/staff/shops/${encodeURIComponent(slug)}/appointments/${appointment.id}/status/`,
        { status },
      );
      toast.success(`Atendimento ${statusLabels[status].toLowerCase()}.`);
      setRefreshVersion((version) => version + 1);
    } catch (cause) {
      toast.error(errorMessage(cause));
    } finally {
      setUpdatingId(null);
    }
  }, [slug]);

  const completeAppointment = useCallback(async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!checkout) return;
    setUpdatingId(checkout.id);
    try {
      await api.patch(
        `/staff/shops/${encodeURIComponent(slug)}/appointments/${checkout.id}/status/`,
        {
          status: "completed",
          payment_method: paymentMethod,
          ...(paymentMethod === "cash" ? { amount_received: cashReceived } : {}),
        },
      );
      toast.success(paymentMethod === "loyalty" ? "Corte grátis resgatado e atendimento concluído." : "Pagamento lançado e atendimento concluído.");
      setCheckout(null);
      setRefreshVersion((version) => version + 1);
    } catch (cause) {
      toast.error(errorMessage(cause));
    } finally {
      setUpdatingId(null);
    }
  }, [cashReceived, checkout, paymentMethod, slug]);

  const isAdmin = shop?.role === "owner" || shop?.role === "admin";

  function signOut() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    navigate("/painel/login", { replace: true });
  }

  return (
    <main className="staff-screen min-h-screen">
      {shop?.role === "owner" && subscription?.show_countdown && <div className="subscription-countdown"><Clock3 size={14} />Seu plano termina em <strong>{subscription.days_remaining} dia(s)</strong><button type="button" onClick={() => navigate(`/assinatura?barbearia=${encodeURIComponent(slug)}`)}>Renovar agora</button></div>}
      <header className="staff-header">
        <LinkButton name={shop?.name || "Barbearia"} onClick={() => navigate(`/barbearia/${encodeURIComponent(slug)}`)} />
        <div className="staff-header-user">
          {shop?.rating_average && <span className="shop-rating-chip">★ {shop.rating_average} <small>({shop.rating_count})</small></span>}
          <span className="staff-user-name"><UserRound size={15} />{shop?.user_name || "Equipe"}</span>
          <span className="staff-role">{shop?.role_display || "Equipe"}</span>
          {shop?.is_platform_admin && <button type="button" className="platform-shortcut" onClick={() => navigate("/plataforma")}>Plataforma</button>}
          <button type="button" className="logout-button" onClick={signOut} aria-label="Sair">
            <LogOut size={17} />
          </button>
        </div>
      </header>

      <section className="staff-content">
        <div className="staff-title-row">
          <div>
            <p className="eyebrow"><Scissors size={14} /> PAINEL DE ATENDIMENTOS</p>
            <h1>{shop?.name || "Barbearia"}</h1>
            <p className="staff-subtitle">Acompanhe a agenda e atualize os atendimentos da equipe.</p>
          </div>
          <button
            type="button"
            className="refresh-button"
            onClick={() => setRefreshVersion((version) => version + 1)}
            disabled={loading}
          >
            <RefreshCw size={16} className={loading ? "spinning" : ""} /> Atualizar
          </button>
        </div>

        {isAdmin && (
          <nav className="panel-tabs" aria-label="Seções do painel">
            <button type="button" className={section === "agenda" ? "active" : ""} onClick={() => setSection("agenda")}><CalendarDays size={15} />Agenda e caixa</button>
            <button type="button" className={section === "equipe" ? "active" : ""} onClick={() => setSection("equipe")}><Users size={15} />Equipe e acessos</button>
            <button type="button" className={section === "servicos" ? "active" : ""} onClick={() => setSection("servicos")}><Scissors size={15} />Serviços e preços</button>
          </nav>
        )}

        {section === "agenda" && <div className="staff-stats">
          <article className="staff-stat"><span>Atendimentos no filtro</span><strong>{counts.total}</strong></article>
          <article className="staff-stat"><span>Aguardando confirmação</span><strong>{counts.booked}</strong></article>
          <article className="staff-stat"><span>Confirmados na página</span><strong>{counts.confirmed}</strong></article>
          <article className="staff-stat"><span>Receita registrada na página</span><strong>{formatCurrency(String(counts.revenue))}</strong></article>
          <article className="staff-stat"><span>Avaliação do serviço</span><strong>{shop?.rating_average ? `★ ${shop.rating_average}` : "—"}<small>{shop?.rating_count ? `${shop.rating_count} nota(s)` : "Sem avaliações"}</small></strong></article>
        </div>}

        {section === "equipe" && isAdmin ? <TeamManagement slug={slug} /> : section === "servicos" && isAdmin ? <ServiceManagement slug={slug} /> : <section className="appointments-panel">
          <div className="appointments-toolbar">
            <label className="filter-control">
              <span><CalendarDays size={15} /> Data</span>
              <input type="date" value={filterDate} onChange={(event) => { setFilterDate(event.target.value); setPage(1); }} />
            </label>
            <label className="filter-control">
              <span>Status</span>
              <select value={filterStatus} onChange={(event) => { setFilterStatus(event.target.value); setPage(1); }}>
                <option value="">Todos</option>
                <option value="booked">Reservado</option>
                <option value="confirmed">Confirmado</option>
                <option value="completed">Concluído</option>
                <option value="cancelled">Cancelado</option>
                <option value="no_show">Não compareceu</option>
              </select>
            </label>
            <label className="filter-control search-control">
              <span><Search size={15} /> Buscar cliente</span>
              <input value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder="Nome ou telefone" />
            </label>
          </div>

          {loading ? (
            <div className="staff-empty"><span className="loader" /> Carregando agenda...</div>
          ) : appointments.length === 0 ? (
            <div className="staff-empty"><CalendarDays size={24} /><strong>Nenhum atendimento encontrado</strong><span>Tente outra data ou altere os filtros.</span></div>
          ) : (
            <div className="appointment-list">
              {appointments.map((appointment) => (
                <article className="appointment-row" key={appointment.id}>
                  <div className="appointment-time"><Clock3 size={16} /><strong>{shop && formatTime(appointment.starts_at, shop.timezone)}</strong><span>{shop && formatShortDate(appointment.starts_at, shop.timezone)}</span><small>{shop && formatTime(appointment.ends_at, shop.timezone)}</small></div>
                  <div className="appointment-client"><strong>{appointment.client_name}</strong><a href={`tel:${appointment.phone}`}>{appointment.phone}</a></div>
                  <div className="appointment-service"><strong>{appointment.service_name}</strong><span>{appointment.barber_name}</span></div>
                  <div className="appointment-meta"><span>{formatCurrency(appointment.price)}</span><span className={statusClass(appointment.status)}>{statusLabels[appointment.status]}</span></div>
                  {appointment.status === "completed" && <div className="appointment-payment"><span>{appointment.payment_method_display || "Pagamento registrado"}</span>{Number(appointment.change_due) > 0 && <small>Troco: {formatCurrency(appointment.change_due)}</small>}</div>}
                  {appointment.status !== "completed" && <div className="appointment-loyalty"><Gift size={13} />{appointment.client_loyalty_stamps}/10{appointment.client_loyalty_rewards > 0 && <strong>{appointment.client_loyalty_rewards} grátis</strong>}</div>}
                  <div className="appointment-actions">
                    {appointment.status === "booked" && (
                      <>
                        <button type="button" className="action-confirm" disabled={updatingId === appointment.id} onClick={() => updateStatus(appointment, "confirmed")}><Check size={14} /> Confirmar</button>
                        <button type="button" className="action-cancel" disabled={updatingId === appointment.id} onClick={() => updateStatus(appointment, "cancelled")}>Cancelar</button>
                      </>
                    )}
                    {appointment.status === "confirmed" && (
                      <>
                        <button type="button" className="action-confirm" disabled={updatingId === appointment.id} onClick={() => { setCheckout(appointment); setPaymentMethod(appointment.client_loyalty_rewards > 0 ? "loyalty" : "pix"); setCashReceived(appointment.price); }}>Pagamento e concluir</button>
                        <button type="button" className="action-cancel" disabled={updatingId === appointment.id} onClick={() => updateStatus(appointment, "no_show")}>Não compareceu</button>
                      </>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}

          <footer className="pagination-bar">
            <span>{pageInfo?.count ?? 0} atendimento(s)</span>
            <div>
              <button type="button" disabled={!pageInfo?.previous || loading} onClick={() => setPage((value) => Math.max(1, value - 1))}>Anterior</button>
              <span>Página {page}</span>
              <button type="button" disabled={!pageInfo?.next || loading} onClick={() => setPage((value) => value + 1)}>Próxima</button>
            </div>
          </footer>
        </section>}
      </section>
      {checkout && <CheckoutDialog appointment={checkout} paymentMethod={paymentMethod} cashReceived={cashReceived} onMethodChange={setPaymentMethod} onCashChange={setCashReceived} onClose={() => setCheckout(null)} onSubmit={completeAppointment} loading={updatingId === checkout.id} />}
    </main>
  );
}

function LinkButton({ name, onClick }: { name: string; onClick: () => void }) {
  return (
    <button type="button" className="staff-brand" onClick={onClick}>
      <span className="brand-mark"><Scissors size={20} /></span>
      <span><strong>{name}</strong><small>GESTÃO</small></span>
    </button>
  );
}

function CheckoutDialog({
  appointment,
  paymentMethod,
  cashReceived,
  onMethodChange,
  onCashChange,
  onClose,
  onSubmit,
  loading,
}: {
  appointment: Appointment;
  paymentMethod: string;
  cashReceived: string;
  onMethodChange: (value: string) => void;
  onCashChange: (value: string) => void;
  onClose: () => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  loading: boolean;
}) {
  const price = Number(appointment.price);
  const change = Math.max(0, Number(cashReceived || 0) - price);
  return (
    <div className="checkout-overlay" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className="checkout-dialog" role="dialog" aria-modal="true" aria-labelledby="checkout-title">
        <button type="button" className="checkout-close" onClick={onClose} aria-label="Fechar"><X size={18} /></button>
        <p className="eyebrow"><Gift size={14} /> FINALIZAR ATENDIMENTO</p>
        <h2 id="checkout-title">Pagamento e fechamento</h2>
        <div className="checkout-summary"><span>{appointment.client_name} · {appointment.service_name}</span><strong>{formatCurrency(appointment.price)}</strong><small>{appointment.barber_name} · {appointment.client_loyalty_stamps}/10 cortes de fidelidade</small></div>
        <form className="checkout-form" onSubmit={onSubmit}>
          <label className="field">Forma de pagamento
            <select required value={paymentMethod} onChange={(event) => onMethodChange(event.target.value)}>
              <option value="pix">Pix</option><option value="card">Cartão</option><option value="check">Cheque</option><option value="cash">Dinheiro</option>
              {appointment.client_loyalty_rewards > 0 && <option value="loyalty">Cartão fidelidade — usar corte grátis ({appointment.client_loyalty_rewards} disponível)</option>}
            </select>
          </label>
          {paymentMethod === "cash" && <>
            <label className="field">Valor recebido em dinheiro<input type="number" min={price} step="0.01" required value={cashReceived} onChange={(event) => onCashChange(event.target.value)} /></label>
            <div className="change-box"><span>Troco para devolver</span><strong>{formatCurrency(String(change))}</strong></div>
          </>}
          {paymentMethod === "loyalty" && <div className="loyalty-redeem-note"><Gift size={16} />O corte será marcado como grátis. Nenhum valor será lançado no caixa.</div>}
          <div className="checkout-actions"><button type="button" className="checkout-cancel" onClick={onClose}>Voltar</button><button type="submit" className="team-submit" disabled={loading}>{loading ? "Salvando..." : "Registrar pagamento e concluir"}</button></div>
        </form>
      </section>
    </div>
  );
}
