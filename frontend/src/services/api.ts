import axios from "axios";
import type { AxiosError, InternalAxiosRequestConfig } from "axios";

export const API_BASE_URL = (
  process.env.REACT_APP_API_URL?.trim() || "http://localhost:8000/api/v1"
).replace(/\/$/, "");

export const WS_BASE_URL = (
  process.env.REACT_APP_WS_URL?.trim() ||
  API_BASE_URL.replace(/^http:/, "ws:").replace(/^https:/, "wss:").replace(/\/api\/v1$/, "")
).replace(/\/$/, "");

export const api = axios.create({ baseURL: API_BASE_URL, timeout: 20_000 });
export const publicApi = axios.create({ baseURL: API_BASE_URL, timeout: 20_000 });
export const clientApi = axios.create({ baseURL: API_BASE_URL, timeout: 20_000 });

clientApi.interceptors.request.use((config) => {
  const access = localStorage.getItem("client_access_token");
  if (access) config.headers.Authorization = `Bearer ${access}`;
  return config;
});

interface RetryRequest extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

api.interceptors.request.use((config) => {
  const access = localStorage.getItem("access_token");
  if (access) config.headers.Authorization = `Bearer ${access}`;
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as RetryRequest | undefined;
    const isTokenRequest = original?.url?.includes("/auth/token/");
    if (error.response?.status !== 401 || !original || original._retry || isTokenRequest) {
      return Promise.reject(error);
    }

    const refresh = localStorage.getItem("refresh_token");
    if (!refresh) return Promise.reject(error);

    original._retry = true;
    try {
      const response = await axios.post<{ access: string; refresh?: string }>(
        `${API_BASE_URL}/auth/token/refresh/`,
        { refresh },
        { timeout: 20_000 },
      );
      localStorage.setItem("access_token", response.data.access);
      if (response.data.refresh) localStorage.setItem("refresh_token", response.data.refresh);
      original.headers.Authorization = `Bearer ${response.data.access}`;
      return api(original);
    } catch (refreshError) {
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
      if (window.location.pathname.startsWith("/painel/") && window.location.pathname !== "/painel/login") {
        window.location.assign("/painel/login");
      }
      return Promise.reject(refreshError);
    }
  },
);
