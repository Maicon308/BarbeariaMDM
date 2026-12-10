import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, CalendarDays, Check, LockKeyhole, LogIn, LogOut, Scissors, UserPlus, WalletCards } from "lucide-react";
import toast from "react-hot-toast";
import { api, publicApi } from "../services/api";

type Period = "day" | "week" | "month" | "year";
type Offer = {
  id: number; shop_name: string; slug: string; address: string; phone: string;
  seats_available: number; reserved_now: number; prices: Record<Period, string>; notes: string;
};
type RentalRequest = {
  id: number; shop_name: string; slug: string; period: Period; period_display: string;
  units: number; starts_on: string; ends_on: string; amount: string; status: string; status_display: string;
};
type Marketplace = { name: string; offers: Offer[]; requests: RentalRequest[]; shops: { name: string; slug: string; expires_at: string | null }[] };
type AuthForm = { name: string; username: string; email: string; password: string };
const periodLabels: Record<Period, string> = { day: "Dia", week: "Semana", month: "Mês", year: "Ano" };

function money(value: string | number) { return Number(value).toLocaleString("pt-BR", { style: "currency", currency: "BRL" }); }
function today() {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
  const part = (type: string) => parts.find((item) => item.type === type)?.value || "";
  return `${part("year")}-${part("month")}-${part("day")}`;
}
function errorMessage(cause: any) {
  const data = cause?.response?.data;
  if (typeof data?.detail === "string") return data.detail;
  if (Array.isArray(data?.password)) return data.password.join(" ");
  return data?.username || data?.message || "Não foi possível concluir. Confira seus dados e tente novamente.";
}

export default function BarberMarketplacePage() {
  const navigate = useNavigate();
  const [authenticated, setAuthenticated] = useState(Boolean(localStorage.getItem("access_token")));
  const [data, setData] = useState<Marketplace | null>(null);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [showSignup, setShowSignup] = useState(false);
  const [login, setLogin] = useState({ username: "", password: "" });
  const [form, setForm] = useState<AuthForm>({ name: "", username: "", email: "", password: "" });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const response = await api.get<Marketplace>("/barber/marketplace/");
      setData(response.data);
    } catch (cause: any) {
      if (cause?.response?.status === 401) setAuthenticated(false);
      else toast.error(errorMessage(cause));
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { if (authenticated) void load(); }, [authenticated, load]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    try {
      const { data: tokens } = await publicApi.post<{ access: string; refresh: string }>("/auth/token/", login);
      localStorage.setItem("access_token", tokens.access);
      localStorage.setItem("refresh_token", tokens.refresh);
      setAuthenticated(true);
      toast.success("Acesso liberado.");
    } catch (cause) { toast.error(errorMessage(cause)); }
    finally { setSubmitting(false); }
  }

  async function register(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    try {
      const { data: tokens } = await publicApi.post<{ access: string; refresh: string }>("/public/barbers/register/", form);
      localStorage.setItem("access_token", tokens.access);
      localStorage.setItem("refresh_token", tokens.refresh);
      setAuthenticated(true);
      toast.success("Cadastro gratuito criado. Veja as cadeiras disponíveis.");
    } catch (cause) { toast.error(errorMessage(cause)); }
    finally { setSubmitting(false); }
  }

  async function requestRental(offerId: number, period: Period, units: number, startsOn: string) {
    setSubmitting(true);
    try {
      await api.post("/barber/marketplace/", { offer_id: offerId, period, units, starts_on: startsOn });
      toast.success("Solicitação enviada para a barbearia.");
      await load();
    } catch (cause) { toast.error(errorMessage(cause)); }
    finally { setSubmitting(false); }
  }

  function signOut() {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    setData(null);
    setAuthenticated(false);
  }

  return (
    <main className="barber-marketplace-screen min-h-screen">
      <header className="barber-marketplace-header"><Link to="/" className="barber-marketplace-brand"><span><Scissors size={20} /></span><strong>BARBEARIA MDM <small>ESPAÇO DO BARBEIRO</small></strong></Link>{authenticated && <button type="button" onClick={signOut}><LogOut size={15} />Sair</button>}</header>
      <div className="barber-marketplace-content">
        <section className="barber-marketplace-hero"><div><p className="eyebrow">SUA CARREIRA, SEU ESPAÇO</p><h1>Encontre uma cadeira<br /><em>para o próximo corte.</em></h1><p>Crie sua conta de barbeiro gratuitamente, escolha uma barbearia e solicite o período de trabalho que combina com sua agenda.</p></div><div className="barber-marketplace-mark"><Scissors size={42} /></div></section>
        {!authenticated ? <section className="barber-auth-grid">
          <form className="barber-auth-card" onSubmit={signIn}><p className="eyebrow"><LogIn size={14} /> JÁ TEM CADASTRO?</p><h2>Entrar como barbeiro</h2><label>Usuário<input required autoComplete="username" value={login.username} onChange={(event) => setLogin({ ...login, username: event.target.value })} /></label><label>Senha<input required type="password" autoComplete="current-password" value={login.password} onChange={(event) => setLogin({ ...login, password: event.target.value })} /></label><button type="submit" disabled={submitting}><LockKeyhole size={15} />{submitting ? "Entrando..." : "Entrar e ver vagas"}</button><Link to="/painel/login">Acesso da equipe de uma barbearia</Link></form>
          <form className="barber-auth-card" onSubmit={register}><p className="eyebrow"><UserPlus size={14} /> CADASTRO GRATUITO</p><h2>Seu perfil profissional</h2><label>Nome completo<input required minLength={2} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label><label>Usuário<input required minLength={3} autoComplete="username" value={form.username} onChange={(event) => setForm({ ...form, username: event.target.value })} /></label><label>E-mail<input type="email" autoComplete="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} /></label><label>Senha<input required minLength={8} type="password" autoComplete="new-password" value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} /></label><button type="submit" disabled={submitting}><UserPlus size={15} />{submitting ? "Criando perfil..." : "Criar perfil gratuito"}</button></form>
        </section> : <>
          <section className="barber-marketplace-welcome"><div><p className="eyebrow">BEM-VINDO</p><h2>{data?.name || "Barbeiro"}</h2><span>Solicite uma cadeira por dia, semana, mês ou ano. A barbearia aprova cada período.</span></div><button type="button" onClick={() => void load()} disabled={loading}><CalendarDays size={15} />{loading ? "Atualizando..." : "Atualizar vagas"}</button></section>
          {data?.shops.length ? <section className="barber-my-shops"><p className="eyebrow">MINHAS BARBEARIAS</p><div>{data.shops.map((shop) => <button type="button" key={shop.slug} onClick={() => navigate(`/painel/${encodeURIComponent(shop.slug)}`)}><strong>{shop.name}</strong><span>{shop.expires_at ? `Aluguel até ${new Date(shop.expires_at).toLocaleDateString("pt-BR")}` : "Acesso permanente"}</span><ArrowRight size={15} /></button>)}</div></section> : null}
          <section className="barber-offers-section"><div className="barber-marketplace-heading"><div><p className="eyebrow">CADEIRAS DISPONÍVEIS</p><h2>Escolha onde trabalhar</h2></div><span>{data?.offers.length || 0} vagas</span></div>{!data?.offers.length ? <div className="barber-marketplace-empty"><Scissors size={24} /><strong>Nenhuma cadeira publicada agora</strong><span>Volte mais tarde. Novas oportunidades aparecem aqui.</span></div> : <div className="barber-offers-grid">{data.offers.map((offer) => <OfferCard key={offer.id} offer={offer} submitting={submitting} onRequest={requestRental} />)}</div>}</section>
          <section className="barber-requests-section"><div className="barber-marketplace-heading"><div><p className="eyebrow">ACOMPANHAMENTO</p><h2>Minhas solicitações</h2></div></div>{!data?.requests.length ? <p className="barber-no-requests">Suas solicitações enviadas aparecerão aqui.</p> : data.requests.map((request) => <article className="barber-request-row" key={request.id}><div><strong>{request.shop_name}</strong><span>{request.period_display} · {request.units} período(s) · {new Date(`${request.starts_on}T12:00:00`).toLocaleDateString("pt-BR")} a {new Date(`${request.ends_on}T12:00:00`).toLocaleDateString("pt-BR")}</span></div><strong>{money(request.amount)}</strong><span className={`barber-request-status ${request.status}`}>{request.status_display}</span></article>)}</section>
        </>}
      </div>
      <footer className="barber-marketplace-footer">Cadastro gratuito para barbeiros · Aluguéis aprovados pela barbearia</footer>
    </main>
  );
}

function OfferCard({ offer, submitting, onRequest }: { offer: Offer; submitting: boolean; onRequest: (id: number, period: Period, units: number, startsOn: string) => Promise<void> }) {
  const [period, setPeriod] = useState<Period>("day");
  const [units, setUnits] = useState(1);
  const [startsOn, setStartsOn] = useState(today);
  const price = Number(offer.prices[period] || 0);
  return <article className="barber-offer-card"><div className="barber-offer-top"><span><Scissors size={16} />{offer.seats_available} cadeira(s)</span><small>{offer.reserved_now} ocupada(s) hoje</small></div><h3>{offer.shop_name}</h3><p>{offer.address || "Endereço informado pela barbearia"}</p>{offer.notes && <p className="barber-offer-notes">{offer.notes}</p>}<div className="barber-offer-prices">{(["day", "week", "month", "year"] as Period[]).map((item) => <span key={item}><small>{periodLabels[item]}</small><strong>{money(offer.prices[item])}</strong></span>)}</div><form onSubmit={(event) => { event.preventDefault(); void onRequest(offer.id, period, units, startsOn); }}><label>Período<select value={period} onChange={(event) => setPeriod(event.target.value as Period)}>{Object.entries(periodLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label><label>Quantidade<input type="number" min={1} max={365} value={units} onChange={(event) => setUnits(Math.max(1, Number(event.target.value)))} /></label><label className="barber-offer-date">Data inicial<input required type="date" min={today()} value={startsOn} onChange={(event) => setStartsOn(event.target.value)} /></label><div className="barber-offer-total"><span>Valor estimado</span><strong>{money(price * units)}</strong></div><button type="submit" disabled={submitting || price <= 0 || offer.reserved_now >= offer.seats_available}><WalletCards size={15} />{submitting ? "Enviando..." : "Solicitar este período"}</button></form></article>;
}
