import axios from 'axios';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000/api',
  timeout: 15000,
});

// Attach MongoDB admin session Bearer token to all outgoing requests
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('bc_admin_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Auto-handle expired or unauthorized admin sessions
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response && error.response.status === 401) {
      localStorage.removeItem('bc_admin_token');
      localStorage.removeItem('bc_admin');
    }
    return Promise.reject(error);
  }
);

export default api;
