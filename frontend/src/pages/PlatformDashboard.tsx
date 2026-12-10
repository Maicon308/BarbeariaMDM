import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Copy, Crown, KeyRound, RefreshCw, Save, ShieldCheck, WalletCards } from "lucide-react";
import toast from "react-hot-toast";
import { api } from "../services/api";

type Plan = { id: number; code: string; name: string; duration_days: number; price: string; barber_limit?: number | null; is_trial: boolean; is_active: boolean };
type Billing = { pix_key: string; pix_recipient: string; pix_city: string; email_delivery_ready?: boolean };
type Order = { id: number; shop: string; slug: string; plan: string; amount: string; status: string; status_display: string; created_at: string; email_sent_at: string | null; email_delivery_error: string };

function money(value: string) {
  return Number(value).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
}

function errorMessage(cause: any) {
  const payload = cause?.response?.data;
  const detail = payload?.detail;
  if (typeof detail === "string") return detail;
  return detail?.message || payload?.message || "Não foi possível carregar a administração.";
}

export default function PlatformDashboard() {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [billing, setBilling] = useState<Billing>({ pix_key: "", pix_recipient: "", pix_city: "" });
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [keyPlan, setKeyPlan] = useState("");
  const [newKey, setNewKey] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [planResponse, billingResponse, orderResponse] = await Promise.all([
        api.get<Plan[]>("/platform/plans/"),
        api.get<Billing>("/platform/billing/"),
        api.get<Order[]>("/platform/orders/"),
      ]);
      setPlans(planResponse.data);
      setBilling(billingResponse.data);
      setOrders(orderResponse.data);
      if (!keyPlan) setKeyPlan(planResponse.data.find((item) => !item.is_trial && item.price !== "0.00")?.code || "");
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setLoading(false);
    }
  }, [keyPlan]);

  useEffect(() => { void load(); }, [load]);

  async function savePlan(plan: Plan, price: string, active: boolean) {
    setSaving(true);
    try {
      const { data } = await api.patch<Plan>(`/platform/plans/${plan.id}/`, { price, is_active: active });
      setPlans((current) => current.map((item) => item.id === plan.id ? data : item));
      toast.success(`${plan.name} atualizado.`);
    } catch (cause) {
      toast.error(errorMessage(cause));
    } finally { setSaving(false); }
  }

  async function saveBilling(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    try {
      const { data } = await api.patch<Billing>("/platform/billing/", billing);
      setBilling(data);
      toast.success("Dados do Pix salvos.");
    } catch (cause) { toast.error(errorMessage(cause)); }
    finally { setSaving(false); }
  }

  async function generateKey(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!keyPlan) return;
    try {
      const { data } = await api.post<{ license_key: string; plan: string }>("/platform/license-keys/", { plan_code: keyPlan });
      setNewKey(data.license_key);
      setMessage(`Chave para ${data.plan}. Copie agora; ela não poderá ser consultada novamente.`);
      toast.success("Chave de licença criada.");
    } catch (cause) { toast.error(errorMessage(cause)); }
  }

  async function confirmPayment(order: Order) {
    if (!window.confirm(`Confirma que o Pix de ${money(order.amount)} da ${order.shop} foi recebido?`)) return;
    try {
      const { data } = await api.post<{ license_key: string; shop: string; plan: string; email: string; email_sent: boolean; email_mode: string; email_error: string }>(`/platform/orders/${order.id}/approve/`);
      setNewKey(data.license_key);
      setMessage(data.email_sent ? `Pix confirmado - chave enviada para ${data.email}.` : `Pix confirmado, mas o e-mail não foi entregue para ${data.email}. ${data.email_error || "Configure SMTP e tente novamente."}`);
      await load();
    } catch (cause) { toast.error(errorMessage(cause)); }
  }

  async function resendActivation(order: Order) {
    if (!window.confirm(`Gerar uma nova chave para ${order.shop}? Se a anterior ainda não foi usada, ela será invalidada.`)) return;
    try {
      const { data } = await api.post<{ license_key: string; email: string; email_sent: boolean; email_error: string }>(`/platform/orders/${order.id}/resend/`);
      setNewKey(data.license_key);
      setMessage(data.email_sent ? `Nova chave enviada para ${data.email}. A chave anterior foi invalidada.` : `Nova chave criada, mas o e-mail não foi entregue para ${data.email}. ${data.email_error || "Configure SMTP e tente novamente."}`);
      await load();
    } catch (cause) { toast.error(errorMessage(cause)); }
  }

  async function copyKey() {
    await navigator.clipboard.writeText(newKey);
    toast.success("Chave copiada.");
  }

  if (loading) return <main className="loading-screen"><span className="loader" />Carregando administração...</main>;
  if (error) return <main className="loading-screen"><div className="platform-error"><ShieldCheck size={26} /><strong>Área da plataforma</strong><span>{String(error)}</span><button type="button" onClick={() => void load()}>Tentar novamente</button></div></main>;

  return (
    <main className="platform-screen min-h-screen">
      <header className="platform-header"><div className="platform-brand"><span><Crown size={19} /></span><div><strong>BARBEARIA MDM</strong><small>ADMINISTRAÇÃO DA PLATAFORMA</small></div></div><button className="refresh-button" type="button" onClick={() => void load()}><RefreshCw size={15} />Atualizar</button></header>
      <div className="platform-content">
        <section className="platform-hero"><div><p className="eyebrow">GESTÃO DE ASSINATURAS</p><h1>Planos, licenças<br />e pagamentos.</h1><p>Configure seus valores, receba Pix manual e libere o acesso com chaves de uso único.</p></div><div className="platform-hero-seal"><Crown size={30} /><span>PAINEL<br />MASTER</span></div></section>

        {!billing.email_delivery_ready && <div className="email-delivery-warning"><strong>O envio para a caixa de entrada n&atilde;o est&aacute; configurado.</strong><span>Configure EMAIL_HOST, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD e DEFAULT_FROM_EMAIL no ambiente do backend. Os c&oacute;digos ficam dispon&iacute;veis aqui para c&oacute;pia at&eacute; o SMTP estar pronto.</span></div>}
        {newKey && <section className="license-reveal"><div><p className="eyebrow">CHAVE EXIBIDA UMA ÚNICA VEZ</p><strong>{newKey}</strong><span>{message}</span></div><button type="button" onClick={() => void copyKey()}><Copy size={15} />Copiar chave</button></section>}
        {!newKey && message && <div className="platform-message">{message}</div>}

        <section className="platform-section"><div className="platform-section-heading"><div><p className="eyebrow">CATÁLOGO DE PLANOS</p><h2>Defina os preços</h2></div><span>O teste gratuito dura 7 dias</span></div>
          <div className="platform-plans-grid">{plans.map((plan) => <PlanCard key={plan.id} plan={plan} saving={saving} onSave={savePlan} />)}</div>
        </section>

        <div className="platform-columns">
          <section className="platform-section"><div className="platform-section-heading"><div><p className="eyebrow"><WalletCards size={13} /> COBRANÇA MANUAL</p><h2>Dados para receber Pix</h2></div></div>
            <form className="platform-form" onSubmit={saveBilling}>
              <label>Chave Pix<input value={billing.pix_key} onChange={(event) => setBilling({ ...billing, pix_key: event.target.value })} placeholder="CPF, CNPJ, e-mail, telefone ou aleatória" /></label>
              <label>Nome do recebedor<input value={billing.pix_recipient} onChange={(event) => setBilling({ ...billing, pix_recipient: event.target.value })} placeholder="Nome exibido no pagamento" /></label>
              <label>Cidade<input value={billing.pix_city} onChange={(event) => setBilling({ ...billing, pix_city: event.target.value })} placeholder="Sua cidade" /></label>
              <button className="team-submit" type="submit" disabled={saving}><Save size={15} />Salvar dados de cobrança</button>
            </form>
            <form className="license-form" onSubmit={generateKey}><p className="eyebrow"><KeyRound size={13} /> LICENÇA AVULSA</p><label>Plano<select required value={keyPlan} onChange={(event) => setKeyPlan(event.target.value)}><option value="">Escolher plano...</option>{plans.filter((plan) => !plan.is_trial && plan.is_active).map((plan) => <option key={plan.code} value={plan.code}>{plan.name} · {money(plan.price)}</option>)}</select></label><button className="team-submit" type="submit" disabled={!keyPlan}>Gerar chave de ativação</button></form>
          </section>
          <section className="platform-section platform-orders"><div className="platform-section-heading"><div><p className="eyebrow">CONFERÊNCIA PIX</p><h2>Pedidos pendentes</h2></div><span>{orders.filter((order) => order.status === "pending").length} aguardando</span></div>
            {orders.filter((order) => order.status === "pending").length ? orders.filter((order) => order.status === "pending").map((order) => <article className="platform-order" key={order.id}><div><strong>{order.shop}</strong><span>{order.plan} · {order.slug}</span><small>{new Date(order.created_at).toLocaleString("pt-BR")}</small></div><strong>{money(order.amount)}</strong><button type="button" onClick={() => void confirmPayment(order)}>Confirmar Pix e gerar chave</button></article>) : <div className="staff-empty"><WalletCards size={22} /><strong>Nenhum Pix pendente</strong><span>Novos pedidos aparecerão aqui.</span></div>}
          </section>
        </div>
        <section className="platform-section platform-paid-orders"><div className="platform-section-heading"><div><p className="eyebrow">CHAVES E ENTREGA</p><h2>Pedidos confirmados</h2></div><span>{orders.filter((order) => order.status === "paid").length} confirmados</span></div>
          {orders.filter((order) => order.status === "paid").length ? orders.filter((order) => order.status === "paid").map((order) => <article className="platform-order paid-platform-order" key={order.id}><div><strong>{order.shop}</strong><span>{order.plan} &middot; {order.slug}</span><small>{order.email_sent_at ? `E-mail enviado em ${new Date(order.email_sent_at).toLocaleString("pt-BR")}` : order.email_delivery_error || "E-mail ainda n&atilde;o enviado"}</small></div><strong>{money(order.amount)}</strong><button type="button" onClick={() => void resendActivation(order)}>Gerar nova chave e reenviar</button></article>) : <div className="staff-empty"><KeyRound size={22} /><strong>Nenhum pagamento confirmado</strong><span>Depois de confirmar o Pix, o envio da chave aparecer&aacute; aqui.</span></div>}
        </section>
        <footer className="platform-footer">Chaves são armazenadas com segurança e só podem ser ativadas uma vez. Confirme o recebimento antes de liberar uma licença.</footer>
      </div>
    </main>
  );
}

function PlanCard({ plan, saving, onSave }: { plan: Plan; saving: boolean; onSave: (plan: Plan, price: string, active: boolean) => void }) {
  const [price, setPrice] = useState(plan.price);
  const [active, setActive] = useState(plan.is_active);
  useEffect(() => { setPrice(plan.price); setActive(plan.is_active); }, [plan]);
  return (
    <article className={`platform-plan-card ${plan.is_trial ? "trial" : ""}`}>
      <div className="platform-plan-top"><span>{plan.is_trial ? "EXPERIMENTE" : "PLANO DE ACESSO"}</span>{plan.is_trial && <strong>GRÁTIS</strong>}</div>
      <h3>{plan.name.replace(" · ", "\n")}</h3>
      <p>{plan.is_trial ? "Uma semana para conhecer o sistema." : `${plan.duration_days} dias · ${plan.barber_limit === null ? "barbeiros ilimitados" : plan.barber_limit ? `até ${plan.barber_limit} barbeiro(s)` : "sem limite de equipe"}.`}</p>
      {plan.is_trial ? <div className="platform-plan-price">R$ 0,00</div> : <label className="platform-price-field">Preço do plano<input type="number" min="0" step="0.01" value={price} onChange={(event) => setPrice(event.target.value)} /></label>}
      {!plan.is_trial && <div className="platform-plan-toggle"><label><input type="checkbox" checked={active} onChange={(event) => setActive(event.target.checked)} />Disponível para venda</label><button type="button" onClick={() => onSave(plan, price, active)} disabled={saving}><Save size={14} />Salvar preço</button></div>}
    </article>
  );
}
