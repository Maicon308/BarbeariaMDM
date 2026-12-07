import axios from "axios";
import type { AxiosRequestConfig } from "axios";
import toast from "react-hot-toast";
import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Clock3,
  MapPin,
  Scissors,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { publicApi, WS_BASE_URL } from "./services/api";

type Service = {
  id: number;
  name: string;
  description: string;
  duration_minutes: number;
  price: string;
};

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
    const message = (typeof result?.detail === "string" && result.detail) || fieldMessage ||
      "Não foi possível concluir. Confira os dados e tente novamente.";
    throw new Error(message);
  }
}

export default function BookingPage() {
  const routeParams = useParams<{ slug?: string }>();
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
        if (!controller.signal.aborted) setError(cause.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingShop(false);
      });
    return () => controller.abort();
  }, [shopPath]);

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
        setSlots([]);
        setError(cause.message);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingSlots(false);
      });
    return () => controller.abort();
  }, [availabilityVersion, date, serviceId, shopPath]);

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
      <header className="topbar">
        <a className="brand" href="/" aria-label="Página inicial">
          <span className="brand-mark"><Scissors size={21} /></span>
          <span className="brand-name">{shop.name}<small>BARBEARIA</small></span>
        </a>
        <div className="topbar-actions">
          <a className="client-login-link" href={`/cliente/login?barbearia=${encodeURIComponent(shop.slug)}`}>Área do cliente</a>
          <span className="topbar-note"><ShieldCheck size={15} /> Agendamento seguro</span>
        </div>
      </header>

      <main className="booking-layout">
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
      <footer><span>© {new Date().getFullYear()} {shop.name}</span><span>Feito para cuidar bem de você.</span></footer>
    </div>
  );
}
