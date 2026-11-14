import { createContext, useContext, useEffect, useState } from 'react';
import api from '../services/api';

const Ctx = createContext(null);

export function AdminAuthProvider({ children }) {
  const [admin, setAdmin] = useState(() => {
    try {
      const stored = localStorage.getItem('bc_admin');
      const token = localStorage.getItem('bc_admin_token');
      return stored && token ? JSON.parse(stored) : null;
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(true);

  // Validate active session against MongoDB Atlas on initial load
  useEffect(() => {
    const token = localStorage.getItem('bc_admin_token');
    if (!token) {
      setLoading(false);
      return;
    }

    api.get('/admin-portal/verify/')
      .then((res) => {
        if (res.data?.valid) {
          const verifiedUser = {
            username: res.data.username || 'admin',
            role: res.data.role || 'Studio Administrator',
            name: res.data.username === 'admin' ? 'Master Curator (Admin)' : res.data.username,
          };
          setAdmin(verifiedUser);
          localStorage.setItem('bc_admin', JSON.stringify(verifiedUser));
        }
      })
      .catch(() => {
        // Session expired or invalid
        localStorage.removeItem('bc_admin_token');
        localStorage.removeItem('bc_admin');
        setAdmin(null);
      })
      .finally(() => {
        setLoading(false);
      });
  }, []);

  const login = async ({ username, password }) => {
    const res = await api.post('/admin-portal/login/', {
      username: username.trim(),
      password: password.trim(),
    });

    const { token, admin: adminData } = res.data;
    const adminUser = {
      username: adminData?.username || username,
      name: adminData?.username === 'admin' ? 'Master Curator (Admin)' : adminData?.username,
      role: adminData?.role || 'Administrator',
    };

    localStorage.setItem('bc_admin_token', token);
    localStorage.setItem('bc_admin', JSON.stringify(adminUser));
    setAdmin(adminUser);
    return adminUser;
  };

  const logout = () => {
    localStorage.removeItem('bc_admin_token');
    localStorage.removeItem('bc_admin');
    setAdmin(null);
  };

  return (
    <Ctx.Provider value={{ admin, login, logout, loading }}>
      {!loading && children}
    </Ctx.Provider>
  );
}

export const useAdminAuth = () => useContext(Ctx);
