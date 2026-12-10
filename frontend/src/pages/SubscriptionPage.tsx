import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { Check, Clock3, Copy, Crown, KeyRound, LockKeyhole, RefreshCw, Scissors, ShieldCheck, Sparkles, WalletCards } from "lucide-react";
import toast from "react-hot-toast";
import { api, publicApi } from "../services/api";

type Plan = { id: number; code: string; name: string; duration_days: number; price: string; barber_limit?: number | null; is_trial: boolean; is_active: boolean };
type Billing = { pix_key?: string; pix_recipient?: string; pix_city?: string; pix_copia_e_cola?: string; qr_code_data_url?: string; email_delivery_ready?: boolean };
type SubscriptionInfo = { is_active: boolean; plan: Plan | null; source: string | null; show_countdown: boolean; days_remaining: number | null; subscription_required: boolean };
type OrderInfo = { id: number; plan: string; amount: string; pix: Billing; message: string; status?: string; charge_status?: string; expires_at?: string | null; email_delivery_ready?: boolean; email_sent_at?: string | null; email_delivery_error?: string };
type PendingOrder = { id: number; plan: string; amount: string; status: string; status_code: string; created_at: string; paid_at: string | null; email_sent_at: string | null; email_delivery_error: string; pix_copy_paste?: string; qr_code_data_url?: string; charge_status?: string };
type OwnerSubscriptionData = { subscription: SubscriptionInfo; owner_email: string; shop_name: string; plans: Plan[]; pix: Billing; orders: PendingOrder[]; email_delivery_ready: boolean };

function money(value: string) { return Number(value).toLocaleString("pt-BR", { style: "currency", currency: "BRL" }); }
function monthlyPrice(plan: Plan) {
  return money(plan.price);
}
function errorMessage(cause: any) {
  const payload = cause?.response?.data;
  const detail = payload?.detail;
  if (typeof detail === "string") return detail;
  return detail?.message || payload?.message || "Não foi possível concluir. Confira os dados.";
}

function restoredOrder(data: OwnerSubscriptionData, orderId = ""): OrderInfo | null {
  const pending = orderId ? data.orders.find((item) => String(item.id) === orderId) : data.orders[0];
  return pending ? {
    id: pending.id,
    plan: pending.plan,
    amount: pending.amount,
    pix: {
      ...data.pix,
      pix_copia_e_cola: pending.pix_copy_paste || undefined,
      qr_code_data_url: pending.qr_code_data_url || undefined,
    },
    status: pending.charge_status === "paid" ? "paid" : pending.status_code,
    charge_status: pending.charge_status,
    email_sent_at: pending.email_sent_at,
    email_delivery_error: pending.email_delivery_error,
    message: pending.charge_status ? `Pedido criado em ${new Date(pending.created_at).toLocaleString("pt-BR")}. Pague pelo Pix e aguarde a confirmação automática; a chave chegará por e-mail.` : `Pedido criado em ${new Date(pending.created_at).toLocaleString("pt-BR")}. Faça o Pix e aguarde a conferência para receber sua chave de ativação.`,
  } : null;
}

function cachedOrder(): OrderInfo | null {
  try {
    const saved = sessionStorage.getItem("subscription_checkout");
    return saved ? JSON.parse(saved) as OrderInfo : null;
  } catch { return null; }
}

export default function SubscriptionPage() {
  const navigate = useNavigate();
  const [shopSlug, setShopSlug] = useState(new URLSearchParams(window.location.search).get("barbearia") || "");
  const [plans, setPlans] = useState<Plan[]>([]);
  const [billing, setBilling] = useState<Billing>({ pix_key: "", pix_recipient: "", pix_city: "" });
  const [subscription, setSubscription] = useState<SubscriptionInfo | null>(null);
  const [order, setOrder] = useState<OrderInfo | null>(cachedOrder);
  const [mode, setMode] = useState<"signup" | "existing">(() => new URLSearchParams(window.location.search).get("novo") === "1" ? "signup" : "existing");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [selectedPlan, setSelectedPlan] = useState("");
  const [licenseKey, setLicenseKey] = useState("");
  const [showLogin, setShowLogin] = useState(!localStorage.getItem("access_token"));
  const [form, setForm] = useState({ name: "", slug: "", owner_name: "", email: "", username: "", password: "", phone: "", address: "" });
  const [ownerEmail, setOwnerEmail] = useState("");
  const [shopName, setShopName] = useState("");
  const [login, setLogin] = useState({ username: "", password: "" });
  const [emailDeliveryReady, setEmailDeliveryReady] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [orderStatusNotice, setOrderStatusNotice] = useState("");
  const checkoutOrderId = new URLSearchParams(window.location.search).get("pedido");

  useEffect(() => {
    const controller = new AbortController();
    publicApi.get<{ plans: Plan[]; pix: Billing }>("/public/plans/", { signal: controller.signal })
      .then(({ data }) => {
        setPlans(data.plans);
        setBilling(data.pix);
        setEmailDeliveryReady(Boolean(data.pix.email_delivery_ready));
        const requestedPlan = new URLSearchParams(window.location.search).get("plano");
        setSelectedPlan(data.plans.find((plan) => plan.code === requestedPlan)?.code || data.plans.find((plan) => plan.is_trial)?.code || data.plans[0]?.code || "");
      })
      .catch((cause) => { if (!controller.signal.aborted) toast.error(errorMessage(cause)); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!shopSlug || !localStorage.getItem("access_token")) return;
    api.get<OwnerSubscriptionData>(
      `/staff/shops/${encodeURIComponent(shopSlug)}/subscription/`,
    ).then(({ data }) => {
      setSubscription(data.subscription);
      setPlans(data.plans);
      setBilling(data.pix);
      setOwnerEmail(data.owner_email || "");
      setShopName(data.shop_name || "");
      setEmailDeliveryReady(data.email_delivery_ready);
      setOrder(restoredOrder(data, checkoutOrderId || ""));
      setSelectedPlan(data.plans[0]?.code || "");
      setShowLogin(false);
    }).catch(() => setShowLogin(true));
  }, [shopSlug, checkoutOrderId]);

  useEffect(() => {
    const activeOrderId = order?.id;
    const hasAutomaticPix = Boolean(order?.pix.pix_copia_e_cola);
    if (!activeOrderId || !hasAutomaticPix || order?.status === "paid" || !shopSlug || !localStorage.getItem("access_token")) return;
    let active = true;
    let checking = false;
    const checkStatus = async () => {
      if (checking) return;
      checking = true;
      try {
        const { data } = await api.get<{ status: string; paid_at: string | null; order_status: string; email_sent_at: string | null; email_delivery_error: string; subscription: SubscriptionInfo }>(
          `/staff/shops/${encodeURIComponent(shopSlug)}/pix-charges/${activeOrderId}/`,
        );
        if (!active) return;
        setSubscription(data.subscription);
        if (data.status === "paid") {
          setOrder((current) => {
            if (!current || current.id !== activeOrderId) return current;
            const updated = {
              ...current,
              status: data.order_status,
              charge_status: data.status,
              email_sent_at: data.email_sent_at,
              email_delivery_error: data.email_delivery_error,
            };
            sessionStorage.setItem("subscription_checkout", JSON.stringify(updated));
            return updated;
          });
          toast.success("Pix confirmado. Consulte seu e-mail para receber a chave de ativação.");
        }
      } catch { /* A próxima consulta repete em poucos segundos. */ }
      finally { checking = false; }
    };
    void checkStatus();
    const timer = window.setInterval(() => void checkStatus(), 5000);
    return () => { active = false; window.clearInterval(timer); };
  }, [order?.id, order?.pix.pix_copia_e_cola, order?.status, shopSlug]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!shopSlug.trim()) { toast.error("Informe o identificador da barbearia."); return; }
    setSubmitting(true);
    try {
      const { data } = await publicApi.post<{ access: string; refresh: string }>("/auth/token/", login);
      localStorage.setItem("access_token", data.access);
      localStorage.setItem("refresh_token", data.refresh);
      const response = await api.get<OwnerSubscriptionData>(`/staff/shops/${encodeURIComponent(shopSlug)}/subscription/`);
      setSubscription(response.data.subscription);
      setPlans(response.data.plans);
      setBilling(response.data.pix);
      setOwnerEmail(response.data.owner_email || "");
      setShopName(response.data.shop_name || "");
      setEmailDeliveryReady(response.data.email_delivery_ready);
      setOrder(restoredOrder(response.data, checkoutOrderId || ""));
      setSelectedPlan(response.data.plans[0]?.code || "");
      setShowLogin(false);
    } catch (cause) { localStorage.removeItem("access_token"); localStorage.removeItem("refresh_token"); toast.error(errorMessage(cause)); }
    finally { setSubmitting(false); }
  }

  async function registerShop(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    try {
      const { data } = await publicApi.post<{
        shop_slug: string;
        shop_name: string;
        trial_started: boolean;
        access: string;
        refresh: string;
        order?: { id: number; status: string; amount: string };
        pix?: Billing;
        message: string;
        email_delivery_ready?: boolean;
      }>("/public/shops/onboard/", { ...form, plan_code: selectedPlan });
      localStorage.setItem("access_token", data.access);
      localStorage.setItem("refresh_token", data.refresh);
      setShopSlug(data.shop_slug);
      setShopName(data.shop_name);
      setOwnerEmail(form.email);
      setShowLogin(false);
      if (data.trial_started) {
        setOrder(null);
        navigate(`/painel/${encodeURIComponent(data.shop_slug)}`, { replace: true });
        toast.success(`Bem-vindo ?? ${data.shop_name}. Seu teste de 7 dias come??ou.`);
      } else {
        setEmailDeliveryReady(Boolean(data.email_delivery_ready));
        const checkoutOrder = { id: data.order?.id, plan: plans.find((plan) => plan.code === selectedPlan)?.name || "", amount: data.order?.amount || "0.00", pix: data.pix || billing, message: data.message, status: data.order?.status } as OrderInfo;
        setOrder(checkoutOrder);
        sessionStorage.setItem("subscription_checkout", JSON.stringify(checkoutOrder));
        navigate(`/assinatura?barbearia=${encodeURIComponent(data.shop_slug)}&pedido=${checkoutOrder.id}`, { replace: true });
        toast.success("Cadastro criado. Fa??a o Pix para solicitar a libera????o.");
      }
    } catch (cause) { toast.error(errorMessage(cause)); }
    finally { setSubmitting(false); }
  }

  async function createOrder(planCode = selectedPlan) {
    if (!shopSlug) return;
    setSubmitting(true);
    try {
      if (!ownerEmail.trim()) { toast.error("Informe o e-mail que receber&aacute; a chave."); return; }
      const { data } = await api.post<OrderInfo>(`/staff/shops/${encodeURIComponent(shopSlug)}/subscription/`, { plan_code: planCode, owner_email: ownerEmail });
      setEmailDeliveryReady(Boolean(data.email_delivery_ready));
      setOrder(data);
      sessionStorage.setItem("subscription_checkout", JSON.stringify(data));
      navigate(`/assinatura?barbearia=${encodeURIComponent(shopSlug)}&pedido=${data.id}`);
      toast.success("Pedido criado. Faça o Pix e aguarde a conferência.");
    } catch (cause) { toast.error(errorMessage(cause)); }
    finally { setSubmitting(false); }
  }

  async function activateKey(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    try {
      const { data } = await api.post(`/staff/shops/${encodeURIComponent(shopSlug)}/subscription/activate/`, { license_key: licenseKey });
      setSubscription(data.subscription);
      setLicenseKey("");
      setOrder(null);
      sessionStorage.removeItem("subscription_checkout");
      toast.success("Plano ativado. Bem-vindo de volta!");
      navigate(`/painel/${encodeURIComponent(shopSlug)}`, { replace: true });
    } catch (cause) { toast.error(errorMessage(cause)); }
    finally { setSubmitting(false); }
  }

  async function refreshOrderStatus() {
    if (!shopSlug || !localStorage.getItem("access_token")) { setShowLogin(true); return; }
    setRefreshing(true);
    try {
      const { data } = await api.get<OwnerSubscriptionData>(`/staff/shops/${encodeURIComponent(shopSlug)}/subscription/`);
      setSubscription(data.subscription);
      setPlans(data.plans);
      setBilling(data.pix);
      setOwnerEmail(data.owner_email || "");
      setShopName(data.shop_name || "");
      setEmailDeliveryReady(data.email_delivery_ready);
      const updated = restoredOrder(data, checkoutOrderId || String(order?.id || ""));
      if (updated) {
        setOrder(updated);
        sessionStorage.setItem("subscription_checkout", JSON.stringify(updated));
      }
      setOrderStatusNotice(updated?.status === "paid"
        ? "Pagamento confirmado. Confira abaixo a liberação da sua chave."
        : "Seu Pix ainda aguarda a conferência da administração.");
    } catch (cause) {
      setShowLogin(true);
      toast.error(errorMessage(cause));
    } finally { setRefreshing(false); }
  }

  if (loading) return <main className="loading-screen"><span className="loader" />Carregando planos...</main>;
  if (order && checkoutOrderId === String(order.id)) return (
    <main className="subscription-screen min-h-screen">
      <header className="subscription-header"><a href="/" className="subscription-logo"><span><Scissors size={20} /></span><strong>{shopName || "BARBEARIA MDM"}</strong></a><span className="subscription-secure"><ShieldCheck size={15} />{order.pix.pix_copia_e_cola ? "Pix automático via Inter" : "Pagamento manual via Pix"}</span></header>
      <div className="subscription-content subscription-checkout-content">
        <button type="button" className="text-link" onClick={() => navigate(`/assinatura?barbearia=${encodeURIComponent(shopSlug)}`)}>Voltar &agrave; assinatura</button>
        <section className="subscription-hero"><div><p className="eyebrow"><WalletCards size={14} /> ASSINATURA {order.status === "paid" ? "CONFIRMADA" : "EM ANDAMENTO"}</p><h1>{order.status === "paid" ? <>Ative seu<br /><em>plano agora.</em></> : <>Conclua seu<br /><em>pagamento Pix.</em></>}</h1><p>{order.status === "paid" ? "Pagamento confirmado. Entre com o acesso do responsável e informe a chave enviada por e-mail." : (order.pix.pix_copia_e_cola ? "Pague pelo QR Code ou Pix Copia e Cola. Depois da confirmação do Inter, enviaremos a chave por e-mail." : "Depois de pagar, entre com o acesso do responsável para acompanhar e receber a chave de ativação.")}</p></div><div className="subscription-hero-mark"><CrownShape /></div></section>
        <OrderCard order={order} />
        {order.status === "paid" ? (
          <section className="subscription-panel checkout-activation-panel">
            <p className="eyebrow">PAGAMENTO CONFIRMADO</p>
            <>
              {order.email_sent_at ? <p className="email-delivery-status">Chave enviada para <strong>{ownerEmail || "o e-mail cadastrado"}</strong> em {new Date(order.email_sent_at).toLocaleString("pt-BR")}.</p> : <div className="email-delivery-warning"><strong>{emailDeliveryReady ? "O envio da chave não foi confirmado." : "Envio de e-mail ainda não configurado neste servidor."}</strong><span>{order.email_delivery_error || (emailDeliveryReady ? "Fale com o suporte da plataforma para reemitir a chave." : "O responsável pela plataforma precisa configurar SMTP para enviar mensagens à caixa de entrada.")}</span></div>}
              {showLogin ? <><h2>Acesse para ativar</h2><form className="subscription-form single-column" onSubmit={signIn}><label>Identificador da barbearia<input required value={shopSlug} onChange={(event) => setShopSlug(event.target.value)} /></label><label>Usuário<input required value={login.username} onChange={(event) => setLogin({ ...login, username: event.target.value })} autoComplete="username" /></label><label>Senha<input required type="password" value={login.password} onChange={(event) => setLogin({ ...login, password: event.target.value })} autoComplete="current-password" /></label><button className="subscription-primary" type="submit" disabled={submitting}><LockKeyhole size={16} />{submitting ? "Entrando..." : "Entrar para ativar"}</button></form></> : <><h2>Cole sua chave de ativação</h2><form className="license-activate-form" onSubmit={activateKey}><label><KeyRound size={15} />Chave enviada ao responsável<input required value={licenseKey} onChange={(event) => setLicenseKey(event.target.value.toUpperCase())} placeholder="AAAAAA-BBBBBB-CCCCCC-DDDDDD" autoComplete="off" /></label><button type="submit" disabled={submitting}>{submitting ? "Ativando..." : "Ativar meu plano"}</button></form><button type="button" className="text-link" onClick={() => void refreshOrderStatus()} disabled={refreshing}><RefreshCw size={14} />Atualizar status</button></>}
            </>
          </section>
        ) : (
          <section className="subscription-panel checkout-activation-panel"><p className="eyebrow">ACOMPANHE SEU PEDIDO</p><h2>{order.pix.pix_copia_e_cola ? "Aguardando confirmação automática" : "Confirmação manual do Pix"}</h2><p>{order.pix.pix_copia_e_cola ? "Esta tela consulta o pagamento a cada 5 segundos. Quando o Inter confirmar, enviaremos sua chave por e-mail." : "Assim que a administração confirmar o pagamento, enviaremos sua chave de ativação por e-mail."}</p>{showLogin ? <form className="subscription-form single-column" onSubmit={signIn}><label>Identificador da barbearia<input required value={shopSlug} onChange={(event) => setShopSlug(event.target.value)} /></label><label>Usuário<input required value={login.username} onChange={(event) => setLogin({ ...login, username: event.target.value })} autoComplete="username" /></label><label>Senha<input required type="password" value={login.password} onChange={(event) => setLogin({ ...login, password: event.target.value })} autoComplete="current-password" /></label><button className="subscription-primary" type="submit" disabled={submitting}><LockKeyhole size={16} />{submitting ? "Entrando..." : "Entrar para acompanhar"}</button></form> : <><button type="button" className="subscription-primary" onClick={() => void refreshOrderStatus()} disabled={refreshing}><RefreshCw size={15} />{refreshing ? "Consultando..." : "Atualizar status do pagamento"}</button>{orderStatusNotice && <p className="subscription-order-status-notice" role="status" aria-live="polite">{orderStatusNotice}</p>}</>}</section>
        )}
      </div>
      <footer className="subscription-footer">{shopName || "BARBEARIA MDM"} - Acesso liberado ap&oacute;s a confirma&ccedil;&atilde;o do pagamento.</footer>
    </main>
  );

  return (
    <main className="subscription-screen min-h-screen">
      <header className="subscription-header"><a href="/" className="subscription-logo"><span><Scissors size={20} /></span><strong>{shopName || "BARBEARIA MDM"}</strong></a><span className="subscription-secure"><ShieldCheck size={15} />Acesso seguro</span></header>
      <div className="subscription-content">
        <section className="subscription-hero"><div><p className="eyebrow"><Sparkles size={14} /> TECNOLOGIA PARA SUA BARBEARIA</p><h1>Seu negócio<br /><em>no próximo nível.</em></h1><p>Agenda, equipe, clientes e fidelidade em um só lugar. Escolha um plano e continue atendendo.</p></div><div className="subscription-hero-mark"><CrownShape /></div></section>

        {mode === "signup" ? (
          <div className="subscription-columns">
            <section className="subscription-panel"><p className="eyebrow">NOVO POR AQUI?</p><h2>Comece sua barbearia</h2><form className="subscription-form" onSubmit={registerShop}>
              <label>Nome da barbearia<input required minLength={2} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
              <label>Identificador do link<input required minLength={2} value={form.slug} onChange={(event) => setForm({ ...form, slug: event.target.value })} placeholder="ex.: barbearia-central" /></label>
              <label>Nome do responsável<input required minLength={2} value={form.owner_name} onChange={(event) => setForm({ ...form, owner_name: event.target.value })} /></label>
              <label>E-mail do respons&aacute;vel<input required type="email" autoComplete="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} /></label><label>Seu usuário<input required minLength={3} value={form.username} onChange={(event) => setForm({ ...form, username: event.target.value })} autoComplete="username" /></label>
              <label>Senha<input required minLength={8} type="password" value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} autoComplete="new-password" /></label>
              <label>WhatsApp<input required type="tel" value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} /></label>
              <label className="subscription-field-full">Endereço<input value={form.address} onChange={(event) => setForm({ ...form, address: event.target.value })} /></label>
              <div className="plan-picker subscription-field-full">{plans.map((plan) => <button type="button" key={plan.code} className={selectedPlan === plan.code ? "selected" : ""} onClick={() => setSelectedPlan(plan.code)}><span>{plan.name}</span><strong>{plan.is_trial ? "Grátis" : money(plan.price)}</strong>{!plan.is_trial && <small>{plan.duration_days} dias de acesso · {monthlyPrice(plan)} / m&ecirc;s</small>}{selectedPlan === plan.code && <Check size={16} />}</button>)}</div>
              <button className="subscription-primary subscription-field-full" type="submit" disabled={submitting}>{submitting ? "Criando..." : selectedPlan === "trial_7" ? "Começar teste de 7 dias" : "Criar conta e solicitar plano"}</button>
            </form><button type="button" className="text-link" onClick={() => setMode("existing")}>Já tenho uma conta</button></section>
            {order && <OrderCard order={order} />}
          </div>
        ) : (
          <div className="subscription-existing">
            {showLogin ? <section className="subscription-panel subscription-login-panel"><p className="eyebrow">JÁ É CLIENTE?</p><h2>Volte ao seu painel</h2><p>Entre com o acesso do dono para escolher um plano, acompanhar o Pix ou ativar sua chave.</p><form className="subscription-form single-column" onSubmit={signIn}><label>Identificador da barbearia<input required value={shopSlug} onChange={(event) => setShopSlug(event.target.value)} placeholder="ex.: barbearia-central" /></label><label>Usuário<input required value={login.username} onChange={(event) => setLogin({ ...login, username: event.target.value })} autoComplete="username" /></label><label>Senha<input required type="password" value={login.password} onChange={(event) => setLogin({ ...login, password: event.target.value })} autoComplete="current-password" /></label><button className="subscription-primary" type="submit" disabled={submitting}><LockKeyhole size={16} />{submitting ? "Entrando..." : "Entrar e gerenciar assinatura"}</button></form><button type="button" className="text-link" onClick={() => setMode("signup")}>Criar uma nova barbearia</button></section> : (
              <>
                <section className={`subscription-status-card ${subscription?.is_active ? "active" : "expired"}`}><span className="subscription-status-icon">{subscription?.is_active ? <Check size={19} /> : <Clock3 size={19} />}</span><div><p className="eyebrow">{subscription?.is_active ? (subscription.plan?.is_trial ? "PERÍODO DE TESTE" : subscription.show_countdown ? "RENOVAÇÃO PRÓXIMA" : "ASSINATURA ATIVA") : "ACESSO PAUSADO"}</p><h2>{subscription?.is_active ? (subscription.show_countdown ? `${subscription.days_remaining} dia(s) restantes` : subscription.plan?.is_trial ? "Seu período de teste está ativo" : "Sistema liberado") : "Escolha um plano para voltar"}</h2><span>{subscription?.show_countdown ? "Renove agora para manter sua operação ativa." : subscription?.is_active ? "Seu sistema está liberado." : "Seu período terminou. Ative uma licença após a conferência do Pix."}</span></div></section>
                <section className="subscription-panel"><div className="subscription-panel-heading"><div><p className="eyebrow">PLANOS DISPONÍVEIS</p><h2>Escolha seu próximo ciclo</h2></div></div><label className="subscription-email-field">E-mail para receber a chave<input required type="email" autoComplete="email" value={ownerEmail} onChange={(event) => setOwnerEmail(event.target.value)} /></label><div className="owner-plan-grid">{plans.filter((plan) => !plan.is_trial).map((plan) => <button type="button" key={plan.code} className={`owner-plan-card ${selectedPlan === plan.code ? "selected" : ""}`} disabled={submitting} onClick={() => { setSelectedPlan(plan.code); void createOrder(plan.code); }}><span>{plan.name}</span><strong>{money(plan.price)}</strong><small>{plan.duration_days} dias de acesso</small>{plan.barber_limit === null || plan.code === "master" ? <small>Barbeiros ilimitados</small> : plan.barber_limit ? <small>At&eacute; {plan.barber_limit} barbeiro(s)</small> : null}<small>{monthlyPrice(plan)} / m&ecirc;s</small>{selectedPlan === plan.code && <Check size={16} />}</button>)}</div><button type="button" className="subscription-primary" disabled={!selectedPlan || submitting} onClick={() => void createOrder()}><WalletCards size={16} />{submitting ? "Criando pedido..." : "Gerar pedido Pix"}</button>
                  <form className="license-activate-form" onSubmit={activateKey}><label><KeyRound size={15} />Já recebeu uma chave de ativação?<input required value={licenseKey} onChange={(event) => setLicenseKey(event.target.value.toUpperCase())} placeholder="AAAAAA-BBBBBB-CCCCCC-DDDDDD" /></label><button type="submit" disabled={submitting}>Ativar acesso</button></form>
                </section>
                {order && <OrderCard order={order} />}
                <button type="button" className="text-link sign-out-link" onClick={() => { localStorage.removeItem("access_token"); localStorage.removeItem("refresh_token"); setShowLogin(true); }}>Sair da conta</button>
              </>
            )}
          </div>
        )}
      </div>
      <footer className="subscription-footer">BARBEARIA MDM · Gestão feita para quem vive de bom corte.</footer>
    </main>
  );
}

function OrderCard({ order }: { order: OrderInfo }) {
  const paid = order.status === "paid";
  const automaticPix = Boolean(order.pix.pix_copia_e_cola);
  async function copyPix(value: string) {
    try { await navigator.clipboard.writeText(value); toast.success("Código Pix copiado."); }
    catch { toast.error("Não foi possível copiar o código Pix."); }
  }
  return (
    <section className="pix-order-card">
      <div className="pix-order-icon"><WalletCards size={20} /></div>
      <p className="eyebrow">{paid ? "PAGAMENTO CONFIRMADO" : "PEDIDO DE ASSINATURA"}</p>
      <h2>{order.plan}</h2>
      <strong className="pix-order-price">{money(order.amount)}</strong>
      <p>{paid ? "Pagamento confirmado. Use a chave enviada por e-mail para ativar o plano." : order.message}</p>
      {!paid && automaticPix && <div className="pix-automatic-payment">
        {order.pix.qr_code_data_url && <img className="pix-qr-code" style={{ display: "block", width: 190, height: 190, margin: "0 auto 16px", background: "#fff", borderRadius: 10, padding: 10 }} src={order.pix.qr_code_data_url} alt="QR Code Pix para pagamento" />}
        <div className="pix-key-line"><span>Pix Copia e Cola</span><code>{order.pix.pix_copia_e_cola}</code><button type="button" className="pix-copy-button" onClick={() => void copyPix(order.pix.pix_copia_e_cola || "")}><Copy size={14} />Copiar código Pix</button></div>
        <p className="pix-help">A confirmação é consultada automaticamente. Depois de pagar, a chave de ativação será enviada por e-mail.</p>
      </div>}
      {!paid && !automaticPix && (order.pix.pix_key ? <div className="pix-key-line"><span>Chave Pix</span><strong>{order.pix.pix_key}</strong><button type="button" className="pix-copy-button" onClick={() => void copyPix(order.pix.pix_key || "")}><Copy size={14} />Copiar chave Pix</button>{order.pix.pix_recipient && <small>{order.pix.pix_recipient} &middot; {order.pix.pix_city}</small>}</div> : <div className="pix-key-line"><strong>Chave Pix ainda não configurada.</strong><small>Entre em contato com a administração da plataforma.</small></div>)}
      {!paid && !automaticPix && <p className="pix-help">Após pagar, envie o comprovante à administração. A liberação será feita após a conferência e você receberá uma chave para ativar o plano.</p>}
    </section>
  );
}

function CrownShape() { return <div className="crown-shape"><Crown size={55} /><span>PRO</span><Scissors size={72} /></div>; }
