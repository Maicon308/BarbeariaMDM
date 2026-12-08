import { useEffect, useState } from "react";
import { BadgeCheck, Clock3, Crown, Scissors, Save } from "lucide-react";
import toast from "react-hot-toast";
import { api } from "../services/api";

type ServiceItem = { id: number; name: string; description: string; duration_minutes: number; price: string; is_featured: boolean };

function money(value: string) { return Number(value).toLocaleString("pt-BR", { style: "currency", currency: "BRL" }); }

export default function ServiceManagement({ slug }: { slug: string }) {
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api.get<ServiceItem[]>(`/staff/shops/${encodeURIComponent(slug)}/services/`, { signal: controller.signal })
      .then(({ data }) => setServices(data))
      .catch((cause) => { if (!controller.signal.aborted) toast.error(cause?.response?.data?.detail || "Não foi possível carregar os serviços."); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [slug]);

  async function saveService(service: ServiceItem) {
    setSavingId(service.id);
    try {
      const { data } = await api.patch<ServiceItem>(`/staff/shops/${encodeURIComponent(slug)}/services/${service.id}/`, {
        price: service.price,
        is_featured: service.is_featured,
      });
      setServices((current) => current.map((item) => ({ ...item, ...(item.id === service.id ? data : {}), ...(data.is_featured && item.id !== service.id ? { is_featured: false } : {}) })));
      toast.success(`${service.name}: preço e destaque atualizados.`);
    } catch (cause: any) {
      toast.error(cause?.response?.data?.price?.[0] || cause?.response?.data?.detail || "Não foi possível salvar o serviço.");
    } finally { setSavingId(null); }
  }

  return (
    <div className="service-management">
      <section className="team-intro-card"><div className="team-intro-icon"><Scissors size={20}/></div><div><p className="eyebrow">MENU DA BARBEARIA</p><h2>Serviços, valores e destaque</h2><p>Defina o preço que aparecerá na página inicial. Marque um serviço para destacar no topo do site.</p></div></section>
      {loading ? <div className="staff-empty"><span className="loader"/>Carregando serviços...</div> : <div className="service-management-grid">{services.map((service) => <article className={`managed-service-card ${service.is_featured ? "is-featured" : ""}`} key={service.id}><div className="managed-service-icon"><Scissors size={20}/></div><div className="managed-service-copy"><strong>{service.name}</strong><span>{service.description || "Serviço da barbearia"}</span><small><Clock3 size={13}/>{service.duration_minutes} minutos · Atual: {money(service.price)}</small></div><label className="managed-price">Preço ao cliente<input type="number" min="0" step="0.01" value={service.price} onChange={(event) => setServices((current) => current.map((item) => item.id === service.id ? { ...item, price: event.target.value } : item))}/></label><label className="managed-feature"><input type="checkbox" checked={service.is_featured} onChange={(event) => setServices((current) => current.map((item) => item.id === service.id ? { ...item, is_featured: event.target.checked } : { ...item, is_featured: event.target.checked ? false : item.is_featured }))}/><span>{service.is_featured ? <Crown size={14}/> : <BadgeCheck size={14}/>} Destaque na página inicial</span></label><button type="button" className="team-submit" disabled={savingId === service.id} onClick={() => void saveService(service)}><Save size={15}/>{savingId === service.id ? "Salvando..." : "Salvar serviço"}</button></article>)}</div>}
    </div>
  );
}
