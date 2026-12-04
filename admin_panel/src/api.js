import axios from 'axios';

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
).replace(/\/+$/, '');

export const WS_BASE_URL = (
  import.meta.env.VITE_WS_BASE_URL ||
  API_BASE_URL.replace(/^https:\/\//i, 'wss://').replace(/^http:\/\//i, 'ws://')
).replace(/\/+$/, '');

export const MAPBOX_TOKEN = (import.meta.env.VITE_MAPBOX_TOKEN || '').trim();

const TOKEN_STORAGE_KEY = 'my_rider_admin_token';

export function getAdminToken() {
  return sessionStorage.getItem(TOKEN_STORAGE_KEY) || '';
}

export function setAdminToken(token) {
  sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function clearAdminToken() {
  sessionStorage.removeItem(TOKEN_STORAGE_KEY);
}

export function resolveAssetUrl(url) {
  if (!url) return '';
  if (url.startsWith('/')) return `${API_BASE_URL}${url}`;
  return url.replace(/^http:\/\/(127\.0\.0\.1|localhost|10\.0\.2\.2):8000/i, API_BASE_URL);
}

const api = axios.create({
  baseURL: API_BASE_URL,
});

api.interceptors.request.use((config) => {
  const token = getAdminToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401) {
      clearAdminToken();
      window.dispatchEvent(new Event('admin-unauthorized'));
    }
    return Promise.reject(error);
  }
);

export default api;
