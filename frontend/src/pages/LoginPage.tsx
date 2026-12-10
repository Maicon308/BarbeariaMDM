import { useState } from "react";
import type { FormEvent } from "react";
import { ArrowLeft, LockKeyhole, Scissors } from "lucide-react";
import toast from "react-hot-toast";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../services/api";

type TokenResponse = { access: string; refresh: string };

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const returnPath = (location.state as { from?: string } | null)?.from || "";
  const returnSlug = returnPath.match(/^\/painel\/([^/]+)/)?.[1] || "";
  const [shopSlug, setShopSlug] = useState(
    new URLSearchParams(window.location.search).get("barbearia") || returnSlug || "",
  );
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const slug = shopSlug.trim();
    if (!slug) {
      toast.error("Informe o identificador da barbearia.");
      return;
    }

    setSubmitting(true);
    try {
      const { data } = await api.post<TokenResponse>("/auth/token/", {
        username: username.trim(),
        password,
      });
      localStorage.setItem("access_token", data.access);
      localStorage.setItem("refresh_token", data.refresh);
      await api.get(`/staff/shops/${encodeURIComponent(slug)}/`);
      navigate(`/painel/${encodeURIComponent(slug)}`, { replace: true });
    } catch (cause: any) {
      if (cause?.response?.status === 402) {
        navigate(`/assinatura?barbearia=${encodeURIComponent(slug)}`, { replace: true });
        return;
      }
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
      const detail = cause?.response?.data?.detail;
      toast.error(typeof detail === "string" ? detail : "Usuário, senha ou barbearia inválidos.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-screen min-h-screen">
      <Link className="login-back" to="/">
        <ArrowLeft size={16} /> Voltar ao agendamento
      </Link>
      <section className="login-card">
        <span className="login-mark"><Scissors size={22} /></span>
        <p className="eyebrow">ÁREA DA EQUIPE</p>
        <h1>Acesse sua barbearia</h1>
        <p className="login-description">Entre para acompanhar os atendimentos e atualizar a agenda.</p>
        <form className="login-form" onSubmit={signIn}>
          <label className="field">
            Identificador da barbearia
            <input
              required
              autoCapitalize="none"
              autoComplete="organization"
              value={shopSlug}
              onChange={(event) => setShopSlug(event.target.value)}
              placeholder="ex.: barbearia-mdm"
            />
          </label>
          <label className="field">
            Usuário
            <input
              required
              autoCapitalize="none"
              autoComplete="username"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              placeholder="Seu usuário"
            />
          </label>
          <label className="field">
            Senha
            <input
              required
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Sua senha"
            />
          </label>
          <button className="login-button" type="submit" disabled={submitting}>
            <LockKeyhole size={17} /> {submitting ? "Entrando..." : "Entrar no painel"}
          </button>
        </form>
        <small className="login-footnote">O acesso é liberado pelo administrador da barbearia.</small>
        <Link className="login-role-link" to="/acessar">Entrar como cliente ou barbeiro</Link>
      </section>
    </main>
  );
}
