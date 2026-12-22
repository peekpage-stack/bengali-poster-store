import { createContext, useContext, useEffect, useState } from 'react';
import { clearLegacyAdminStorage } from '../services/api';
import { adminAuthApi } from '../services/adminAuthApi';

const Ctx = createContext(null);

export function AdminAuthProvider({ children }) {
  const [admin, setAdmin] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const handleUnauthorized = () => {
      clearLegacyAdminStorage();
      setAdmin(null);
    };
    window.addEventListener('admin:unauthorized', handleUnauthorized);

    adminAuthApi.verifyToken()
      .then((result) => {
        if (!result.valid || !result.username) {
          throw new Error('Administrator session is invalid.');
        }
        const verifiedUser = {
          username: result.username,
          name: result.full_name || result.username,
          role: result.role_name || 'Administrator',
          admin_role: result.admin_role || 'super_admin',
          permissions: result.permissions || [],
          email: result.email || '',
        };
        setAdmin(verifiedUser);
      })
      .catch(() => {
        handleUnauthorized();
      })
      .finally(() => setLoading(false));

    return () => window.removeEventListener('admin:unauthorized', handleUnauthorized);
  }, []);

  const login = async ({ username, password, captchaId, captchaSelection }) => {
    const result = await adminAuthApi.login(username.trim(), password, {
      challengeId: captchaId,
      selectedIds: captchaSelection,
    });
    if (!result.admin?.username) {
      throw new Error('The login response did not include a valid administrator account.');
    }
    const adminUser = {
      username: result.admin.username,
      name: result.admin.full_name || result.admin.username,
      role: result.admin.role_name || 'Administrator',
      admin_role: result.admin.admin_role || 'super_admin',
      permissions: result.admin.permissions || [],
      email: result.admin.email || '',
    };

    clearLegacyAdminStorage();
    setAdmin(adminUser);
    return adminUser;
  };

  const logout = async () => {
    try {
      await adminAuthApi.logout();
    } catch {
      console.error('Administrator server-side logout failed; local session was cleared.');
    } finally {
      clearLegacyAdminStorage();
      setAdmin(null);
    }
  };

  return (
    <Ctx.Provider value={{ admin, login, logout, loading }}>
      {!loading && children}
    </Ctx.Provider>
  );
}

export const useAdminAuth = () => useContext(Ctx);
