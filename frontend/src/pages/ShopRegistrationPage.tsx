import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Check, LoaderCircle, Scissors, ShieldCheck, Sparkles } from "lucide-react";
import toast from "react-hot-toast";
import { publicApi } from "../services/api";
import "../registration.css";

type FormData = {
  name: string;
  slug: string;
  owner_name: string;
  email: string;
  username: string;
  phone: string;
  address: string;
  password: string;
};
type SlugState = "idle" | "checking" | "available" | "taken" | "error";

function slugify(value: string) {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 80);
}

function errorMessage(cause: any) {
  const data = cause?.response?.data;
  if (typeof data?.detail === "string") return data.detail;
  if (Array.isArray(data?.password)) return data.password.join(" ");
  if (typeof data?.username === "string") return data.username;
  if (typeof data?.email === "string") return data.email;
  if (typeof data?.phone === "string") return data.phone;
  return "Não foi possível criar o cadastro. Confira os dados e tente novamente.";
}

export default function ShopRegistrationPage() {
  const navigate = useNavigate();
  const [form, setForm] = useState<FormData>({
    name: "", slug: "", owner_name: "", email: "", username: "", phone: "", address: "", password: "",
  });
  const [slugTouched, setSlugTouched] = useState(false);
  const [slugState, setSlugState] = useState<SlugState>("idle");
  const [suggestedSlug, setSuggestedSlug] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const publicUrl = useMemo(() => `${window.location.origin}/barbearia/${form.slug || "sua-barbearia"}`, [form.slug]);

  useEffect(() => {
    if (!slugTouched) setForm((current) => ({ ...current, slug: slugify(current.name) }));
  }, [form.name, slugTouched]);

  useEffect(() => {
    const normalized = slugify(form.slug);
    if (normalized !== form.slug) setForm((current) => ({ ...current, slug: normalized }));
    if (normalized.length < 2) {
      setSlugState("idle");
      setSuggestedSlug("");
      return;
    }
    setSlugState("checking");
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      publicApi.get<{ slug: string; available: boolean; suggested_slug: string }>(
        "/public/register-shop/slug-availability/",
        { params: { slug: normalized }, signal: controller.signal },
      ).then(({ data }) => {
        setSlugState(data.available ? "available" : "taken");
        setSuggestedSlug(data.suggested_slug || "");
      }).catch(() => { if (!controller.signal.aborted) setSlugState("error"); });
    }, 350);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [form.slug]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (slugState !== "available") {
      toast.error("Escolha um endereço disponível para sua barbearia.");
      return;
    }
    setSubmitting(true);
    try {
      const { data } = await publicApi.post<{
        shop_slug: string; shop_name: string; access: string; refresh: string; message: string;
      }>("/public/register-shop/", form);
      localStorage.setItem("access_token", data.access);
      localStorage.setItem("refresh_token", data.refresh);
      toast.success("Cadastro criado. Seu teste gratuito de 7 dias começou.");
      navigate(`/painel/${encodeURIComponent(data.shop_slug)}`, { replace: true });
    } catch (cause) {
      toast.error(errorMessage(cause));
      if ((cause as any)?.response?.data?.slug) setSlugState("taken");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="shop-registration-screen">
      <header className="shop-registration-header">
        <Link to="/" className="shop-registration-brand"><span><Scissors size={19} /></span><strong>BARBEARIA MDM<small>GESTÃO PARA BARBEARIAS</small></strong></Link>
        <Link to="/" className="shop-registration-back"><ArrowLeft size={15} /> Voltar ao início</Link>
      </header>
      <div className="shop-registration-layout">
        <section className="shop-registration-intro">
          <p className="eyebrow"><Sparkles size={14} /> COMEÇE SEM CUSTO</p>
          <h1>Sua barbearia<br /><em>pronta para crescer.</em></h1>
          <p>Crie seu espaço em poucos minutos e organize agenda, equipe e financeiro em um só lugar.</p>
          <ul>
            <li><Check size={16} /> 7 dias para experimentar todas as funções</li>
            <li><Check size={16} /> Sem cartão de crédito</li>
            <li><Check size={16} /> Endereço próprio para seus agendamentos</li>
          </ul>
          <div className="shop-registration-trust"><ShieldCheck size={17} /><span>Seus dados ficam protegidos e cada equipe acessa apenas a própria barbearia.</span></div>
        </section>
        <form className="shop-registration-card" onSubmit={submit}>
          <div className="shop-registration-card-heading"><p className="eyebrow">CADASTRO GRATUITO</p><h2>Comece seu teste</h2><span>Preencha os dados do responsável e da barbearia.</span></div>
          <div className="shop-registration-fields">
            <label className="wide">Nome da barbearia<input required minLength={2} maxLength={120} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} placeholder="Ex.: Barbearia Central" /></label>
            <label className="wide">Endereço do seu site
              <div className="shop-registration-slug-input"><span>{window.location.host}/barbearia/</span><input required minLength={2} maxLength={80} value={form.slug} onChange={(event) => { setSlugTouched(true); setForm({ ...form, slug: event.target.value }); }} aria-describedby="slug-feedback" /></div>
              <small id="slug-feedback" className={`slug-feedback ${slugState}`}>
                {slugState === "checking" && <><LoaderCircle size={13} className="spin" /> Verificando disponibilidade...</>}
                {slugState === "available" && <><Check size={13} /> Endereço disponível: {publicUrl}</>}
                {slugState === "taken" && <>Este endereço já está em uso. {suggestedSlug && <button type="button" onClick={() => setForm({ ...form, slug: suggestedSlug })}>Usar {suggestedSlug}</button>}</>}
                {slugState === "error" && "Não foi possível consultar agora. Tente novamente."}
              </small>
            </label>
            <label>Nome do responsável<input required minLength={2} maxLength={120} autoComplete="name" value={form.owner_name} onChange={(event) => setForm({ ...form, owner_name: event.target.value })} /></label>
            <label>Telefone<input required type="tel" minLength={8} maxLength={20} autoComplete="tel" value={form.phone} onChange={(event) => setForm({ ...form, phone: event.target.value })} placeholder="(11) 99999-9999" /></label>
            <label>E-mail<input required type="email" maxLength={254} autoComplete="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} /></label>
            <label>Usuário<input required minLength={3} maxLength={150} autoComplete="username" value={form.username} onChange={(event) => setForm({ ...form, username: event.target.value })} /></label>
            <label className="wide">Endereço da barbearia <small>(opcional)</small><input maxLength={255} autoComplete="street-address" value={form.address} onChange={(event) => setForm({ ...form, address: event.target.value })} placeholder="Rua, número e bairro" /></label>
            <label className="wide">Senha<input required minLength={8} type="password" autoComplete="new-password" value={form.password} onChange={(event) => setForm({ ...form, password: event.target.value })} /><small>Use pelo menos 8 caracteres.</small></label>
          </div>
          <button className="shop-registration-submit" type="submit" disabled={submitting || slugState !== "available"}>
            {submitting ? <><LoaderCircle size={17} className="spin" /> Criando sua conta...</> : <>Começar teste grátis <ArrowLeft size={16} className="arrow-forward" /></>}
          </button>
          <p className="shop-registration-terms">Ao continuar, você cria uma conta com acesso gratuito por 7 dias.</p>
          <p className="shop-registration-login">Já tem uma conta? <Link to="/painel/login">Entrar no painel</Link></p>
        </form>
      </div>
    </main>
  );
}
