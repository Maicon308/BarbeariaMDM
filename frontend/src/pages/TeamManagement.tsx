import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { KeyRound, Plus, Scissors, ShieldCheck, UserRound, UserX, Users } from "lucide-react";
import toast from "react-hot-toast";
import { api } from "../services/api";

type Barber = {
  id: number;
  name: string;
  username: string;
  is_active: boolean;
  appointment_count: number;
  rating_average: number | null;
  rating_count: number;
};

function errorMessage(cause: any) {
  const data = cause?.response?.data;
  if (typeof data?.detail === "string") return data.detail;
  const value = data && Object.values(data).flatMap((item: any) => Array.isArray(item) ? item : [item]).find((item) => typeof item === "string");
  return value || "Não foi possível atualizar a equipe.";
}

export default function TeamManagement({ slug }: { slug: string }) {
  const [barbers, setBarbers] = useState<Barber[]>([]);
  const [barberLimit, setBarberLimit] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [refreshVersion, setRefreshVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    api.get<{ members: Barber[]; barber_limit: number | null }>(`/staff/shops/${encodeURIComponent(slug)}/barbers/`, { signal: controller.signal })
      .then(({ data }) => { setBarbers(data.members); setBarberLimit(data.barber_limit); })
      .catch((cause) => { if (!controller.signal.aborted) toast.error(errorMessage(cause)); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [refreshVersion, slug]);

  async function addBarber(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    try {
      const { data } = await api.post<Barber>(`/staff/shops/${encodeURIComponent(slug)}/barbers/`, { name, username, password });
      setBarbers((current) => [...current, data]);
      setName("");
      setUsername("");
      setPassword("");
      toast.success(`Acesso criado para ${data.name}.`);
    } catch (cause) {
      toast.error(errorMessage(cause));
    } finally {
      setSaving(false);
    }
  }

  const activeBarbers = barbers.filter((barber) => barber.is_active).length;
  const atLimit = barberLimit !== null && activeBarbers >= barberLimit;

  async function toggleBarber(barber: Barber) {
    try {
      const { data } = await api.patch<Partial<Barber>>(
        `/staff/shops/${encodeURIComponent(slug)}/barbers/${barber.id}/`,
        { is_active: !barber.is_active },
      );
      setBarbers((current) => current.map((item) => item.id === barber.id ? { ...item, ...data } : item));
      toast.success(data.is_active ? "Acesso do barbeiro reativado." : "Acesso do barbeiro desativado.");
    } catch (cause) {
      toast.error(errorMessage(cause));
    }
  }

  async function resetPassword(event: FormEvent<HTMLFormElement>, barber: Barber) {
    event.preventDefault();
    const form = event.currentTarget;
    const formData = new FormData(form);
    const newPassword = String(formData.get("new_password") || "");
    try {
      await api.patch(`/staff/shops/${encodeURIComponent(slug)}/barbers/${barber.id}/`, { password: newPassword });
      form.reset();
      toast.success(`Senha de ${barber.name} atualizada.`);
    } catch (cause) {
      toast.error(errorMessage(cause));
    }
  }

  return (
    <div className="team-management">
      <section className="team-intro-card">
        <div className="team-intro-icon"><Users size={20} /></div>
        <div><p className="eyebrow">ACESSO INDIVIDUAL</p><h2>Equipe de barbeiros</h2><p>Crie um usuário e uma senha para cada barbeiro. Cada profissional vê apenas a própria agenda.</p></div>
        <span className="team-total"><strong>{activeBarbers}{barberLimit === null ? "" : ` / ${barberLimit}`}</strong> ativos</span>
      </section>

      <div className="team-columns">
        <section className="team-panel">
          <div className="section-heading"><div><p className="eyebrow">CADASTRO</p><h2>Novo barbeiro</h2></div><span className="team-intro-icon"><UserRound size={18} /></span></div>
          <form className="team-form" onSubmit={addBarber}>
            <label className="field">Nome completo<input required minLength={2} maxLength={120} value={name} onChange={(event) => setName(event.target.value)} placeholder="Ex.: Rafael Santos" /></label>
            <label className="field">Usuário de acesso<input required minLength={3} maxLength={150} autoCapitalize="none" autoComplete="off" value={username} onChange={(event) => setUsername(event.target.value)} placeholder="Ex.: rafael.santos" /></label>
            <label className="field">Senha inicial<input required minLength={8} maxLength={128} type="password" autoComplete="new-password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Mínimo 8 caracteres" /></label>
            <button className="team-submit" type="submit" disabled={saving || atLimit}><Plus size={16} />{saving ? "Criando acesso..." : atLimit ? "Limite do plano atingido" : "Cadastrar barbeiro"}</button>
          </form>
          <p className="team-note"><ShieldCheck size={14} /> O barbeiro poderá entrar em <strong>Área da equipe</strong> com esse usuário e senha.</p>
          {atLimit && <p className="team-note" role="status">Seu plano chegou ao limite de profissionais. <Link to={`/assinatura?barbearia=${encodeURIComponent(slug)}`}>Ver planos disponíveis</Link>.</p>}
        </section>

        <section className="team-panel team-list-panel">
          <div className="section-heading"><div><p className="eyebrow">PROFISSIONAIS</p><h2>Usuários cadastrados</h2></div><button className="team-refresh" type="button" onClick={() => setRefreshVersion((version) => version + 1)}>Atualizar</button></div>
          {loading ? <div className="staff-empty"><span className="loader" />Carregando equipe...</div> : !barbers.length ? <div className="staff-empty"><Scissors size={23} /><strong>Nenhum barbeiro cadastrado</strong><span>Cadastre o primeiro acesso ao lado.</span></div> : (
            <div className="team-list">
              {barbers.map((barber) => (
                <article className={`team-member ${barber.is_active ? "" : "team-member-inactive"}`} key={barber.id}>
                  <span className="team-avatar"><Scissors size={17} /></span>
                  <div className="team-member-info"><strong>{barber.name}</strong><span>@{barber.username} · {barber.appointment_count} atendimento(s) · {barber.rating_average ? `★ ${barber.rating_average} (${barber.rating_count})` : "sem avaliações"}</span></div>
                  <span className={`team-access ${barber.is_active ? "active" : "inactive"}`}>{barber.is_active ? "Ativo" : "Inativo"}</span>
                  <button type="button" className="team-toggle" onClick={() => toggleBarber(barber)} aria-label={barber.is_active ? `Desativar ${barber.name}` : `Reativar ${barber.name}`}>
                    {barber.is_active ? <UserX size={16} /> : <UserRound size={16} />}
                  </button>
                  <details className="team-password-details">
                    <summary aria-label={`Alterar senha de ${barber.name}`}><KeyRound size={15} /> Alterar senha</summary>
                    <form onSubmit={(event) => resetPassword(event, barber)}>
                      <input name="new_password" type="password" required minLength={8} maxLength={128} placeholder="Nova senha (mín. 8)" autoComplete="new-password" />
                      <button type="submit">Salvar</button>
                    </form>
                  </details>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
