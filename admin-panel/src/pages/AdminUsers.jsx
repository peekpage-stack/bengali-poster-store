import { useCallback, useEffect, useMemo, useState } from 'react';
import { Check, KeyRound, Pencil, Plus, Shield, UserPlus, Users, X } from 'lucide-react';
import { useLocation } from 'react-router-dom';
import { useAdminAuth } from '../context/AdminAuthContext';
import DeleteConfirmationModal from '../components/DeleteConfirmationModal.jsx';
import api, { getApiErrorMessage } from '../services/api';

const EMPTY_USER = {
  username: '',
  password: '',
  full_name: '',
  email: '',
  admin_role: 'product_manager',
  is_active: true,
};

function TabButton({ active, onClick, children }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-lg px-4 py-2 text-sm font-medium ${active ? 'bg-ink text-white' : 'bg-sand text-ink hover:bg-line'}`}
    >
      {children}
    </button>
  );
}

export default function AdminUsers() {
  const { admin } = useAdminAuth();
  const location = useLocation();
  const isSuperAdmin = admin?.admin_role === 'super_admin';
  const canManageAdmins = isSuperAdmin || admin?.permissions?.includes('admin_users');
  const [tab, setTab] = useState(location.pathname === '/profile' ? 'profile' : 'users');
  const [admins, setAdmins] = useState([]);
  const [userCount, setUserCount] = useState(0);
  const [page, setPage] = useState(1);
  const [roles, setRoles] = useState([]);
  const [permissions, setPermissions] = useState([]);
  const [history, setHistory] = useState([]);
  const [profile, setProfile] = useState({ username: '', full_name: '', email: '' });
  const [userForm, setUserForm] = useState(null);
  const [passwordUser, setPasswordUser] = useState(null);
  const [roleForm, setRoleForm] = useState(null);
  const [profilePassword, setProfilePassword] = useState({ current_password: '', new_password: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const loadUsers = useCallback(async (targetPage = page) => {
    const { data } = await api.get('/admin-portal/admin-users/', {
      params: { page: targetPage, page_size: 100 },
    });
    setAdmins(data.results || []);
    setUserCount(data.count || 0);
  }, [page]);

  const loadRoleOptions = useCallback(async () => {
    const { data } = await api.get('/admin-portal/roles/');
    setRoles(data.results || []);
  }, []);

  const loadRoles = useCallback(async () => {
    const [rolesResponse, permissionsResponse] = await Promise.all([
      api.get('/admin-portal/roles/'),
      api.get('/admin-portal/permissions/'),
    ]);
    setRoles(rolesResponse.data.results || []);
    setPermissions(permissionsResponse.data.results || []);
  }, []);

  const loadProfile = useCallback(async () => {
    const { data } = await api.get('/admin-portal/profile/');
    setProfile(data);
  }, []);

  const loadHistory = useCallback(async () => {
    const { data } = await api.get('/admin-portal/login-history/');
    setHistory(data.results || []);
  }, []);

  const reload = useCallback(async () => {
    setError('');
    setNotice('');
    try {
      if (tab === 'users' && canManageAdmins) {
        await Promise.all([loadUsers(), isSuperAdmin ? loadRoles() : loadRoleOptions()]);
      }
      if (tab === 'roles' && isSuperAdmin) await loadRoles();
      if (tab === 'profile') await loadProfile();
      if (tab === 'history') await loadHistory();
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    }
  }, [canManageAdmins, isSuperAdmin, loadHistory, loadProfile, loadRoleOptions, loadRoles, loadUsers, tab]);

  useEffect(() => {
    reload();
  }, [reload]);

  const availableRoles = useMemo(() => roles.filter((role) => role.id !== 'super_admin'), [roles]);

  const saveUser = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      const { password, isEditing, is_active, ...createOrUpdateData } = userForm;
      if (isEditing) {
        await api.patch(`/admin-portal/admin-users/${encodeURIComponent(userForm.username)}/`, {
          ...createOrUpdateData,
          is_active,
        });
      } else {
        await api.post('/admin-portal/admin-users/', { ...createOrUpdateData, password });
      }
      setUserForm(null);
      setNotice(userForm.isEditing ? 'Admin account updated.' : 'Admin account created.');
      if (userForm.isEditing) {
        await loadUsers();
      } else {
        setPage(1);
        await loadUsers(1);
      }
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    const refreshAfterUndo = () => {
      loadUsers();
      loadRoles();
    };
    window.addEventListener('admin:undo-completed', refreshAfterUndo);
    return () => window.removeEventListener('admin:undo-completed', refreshAfterUndo);
  }, [loadUsers, loadRoles]);

  const [deleteDialog, setDeleteDialog] = useState(null);

  const deactivateUser = (username) => {
    setDeleteDialog({
      title: 'Confirm Deletion',
      message: `Are you sure you want to deactivate administrator "${username}"? They will no longer be able to sign in, and audit history will be preserved. You will have 30 seconds to undo this operation after confirmation.`,
      confirmText: 'Yes, Delete',
      onConfirm: async () => {
        setBusy(true);
        setError('');
        try {
          await api.delete(`/admin-portal/admin-users/${encodeURIComponent(username)}/`);
          setNotice(`${username} was deactivated.`);
          setDeleteDialog(null);
          await loadUsers();
        } catch (requestError) {
          setError(getApiErrorMessage(requestError));
          setDeleteDialog(null);
        } finally {
          setBusy(false);
        }
      },
    });
  };

  const resetPassword = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api.patch(
        `/admin-portal/admin-users/${encodeURIComponent(passwordUser.username)}/password/`,
        { new_password: passwordUser.new_password },
      );
      setPasswordUser(null);
      setNotice(`Password reset for ${passwordUser.username}.`);
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setBusy(false);
    }
  };

  const saveRole = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      if (roleForm.id) {
        await api.patch(`/admin-portal/roles/${encodeURIComponent(roleForm.id)}/`, roleForm);
      } else {
        await api.post('/admin-portal/roles/', roleForm);
      }
      setRoleForm(null);
      setNotice('Role permissions saved.');
      await loadRoles();
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setBusy(false);
    }
  };

  const deleteRole = (role) => {
    setDeleteDialog({
      title: 'Confirm Deletion',
      message: `Are you sure you want to delete the "${role.name}" role? You will have 30 seconds to undo this operation after confirmation.`,
      confirmText: 'Yes, Delete',
      onConfirm: async () => {
        setBusy(true);
        setError('');
        try {
          await api.delete(`/admin-portal/roles/${encodeURIComponent(role.id)}/`);
          setNotice(`${role.name} was deleted.`);
          setDeleteDialog(null);
          await loadRoles();
        } catch (requestError) {
          setError(getApiErrorMessage(requestError));
          setDeleteDialog(null);
        } finally {
          setBusy(false);
        }
      },
    });
  };

  const saveProfile = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api.patch('/admin-portal/profile/', {
        full_name: profile.full_name || '',
        email: profile.email || '',
      });
      setNotice('Profile updated.');
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setBusy(false);
    }
  };

  const changeOwnPassword = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api.patch('/admin-portal/profile/password/', profilePassword);
      setProfilePassword({ current_password: '', new_password: '' });
      setNotice('Password changed. Your current session will be signed out.');
      window.setTimeout(() => window.dispatchEvent(new Event('admin:unauthorized')), 1000);
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setBusy(false);
    }
  };

  const tabs = [
    ...(canManageAdmins ? [['users', 'Admin users']] : []),
    ...(isSuperAdmin ? [['roles', 'Roles & permissions']] : []),
    ['profile', 'My profile'],
    ['history', 'Login history'],
  ];

  return (
    <section className="mx-auto max-w-6xl">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold text-ink">
            {tab === 'profile' ? 'My profile' : tab === 'history' ? 'Login history' : tab === 'users' && !isSuperAdmin ? 'Admin users' : 'Admin users and roles'}
          </h1>
          <p className="mt-2 text-sm text-muted">Manage administrator access, roles, profile, and sign-in history.</p>
        </div>
        {tab === 'users' && canManageAdmins && (
          <button type="button" className="btn btn-primary" onClick={() => setUserForm({ ...EMPTY_USER })}>
            <UserPlus size={16} /> Add admin
          </button>
        )}
        {tab === 'roles' && isSuperAdmin && (
          <button type="button" className="btn btn-primary" onClick={() => setRoleForm({ name: '', permissions: [] })}>
            <Plus size={16} /> Add role
          </button>
        )}
      </div>

      <div className="mt-6 flex flex-wrap gap-2">
        {tabs.map(([id, label]) => (
          <TabButton key={id} active={tab === id} onClick={() => setTab(id)}>{label}</TabButton>
        ))}
      </div>

      {error && <p role="alert" className="mt-5 rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="mt-5 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-700">{notice}</p>}

      {tab === 'users' && canManageAdmins && (
        <div className="mt-6 overflow-hidden rounded-xl border border-line bg-paper">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-left text-sm">
            <thead className="bg-sand text-xs uppercase text-muted">
              <tr><th className="p-4">Admin</th><th className="p-4">Role</th><th className="p-4">Status</th><th className="p-4">Actions</th></tr>
            </thead>
            <tbody>
              {admins.map((user) => {
                const role = roles.find((item) => item.id === user.admin_role);
                return (
                  <tr key={user.username} className="border-t border-line">
                    <td className="p-4">
                      <p className="font-semibold">
                        {user.full_name || user.username}
                        {user.username === admin?.username && (
                          <span className="ml-2 rounded-full bg-sand px-2 py-0.5 text-[10px] font-medium text-muted">You</span>
                        )}
                      </p>
                      <p className="text-xs text-muted">{user.email || user.username}</p>
                    </td>
                    <td className="p-4">{role?.name || user.admin_role}</td>
                    <td className="p-4">
                      <span className={`rounded-full px-2.5 py-1 text-xs ${user.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-sand text-muted'}`}>
                        {user.is_active ? 'Active' : 'Deactivated'}
                      </span>
                    </td>
                    <td className="p-4">
                      {user.admin_role !== 'super_admin' && user.username !== admin?.username && (
                        <div className="flex flex-wrap gap-2">
                          <button className="btn btn-outline btn-sm" onClick={() => setUserForm({ ...user, isEditing: true })} disabled={busy}>
                            <Pencil size={14} /> Edit
                          </button>
                          <button className="btn btn-outline btn-sm" onClick={() => setPasswordUser({ username: user.username, new_password: '' })} disabled={busy}>
                            <KeyRound size={14} /> Reset password
                          </button>
                          {user.is_active && (
                            <button className="btn btn-outline btn-sm text-danger" onClick={() => deactivateUser(user.username)} disabled={busy}>
                              Deactivate
                            </button>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
              {!admins.length && <tr><td className="p-8 text-center text-muted" colSpan="4">No admin accounts found.</td></tr>}
            </tbody>
            </table>
          </div>
          {userCount > 100 && (
            <div className="flex items-center justify-between border-t border-line px-4 py-3 text-sm">
              <span className="text-muted">Showing {(page - 1) * 100 + 1}–{Math.min(page * 100, userCount)} of {userCount}</span>
              <div className="flex gap-2">
                <button className="btn btn-outline btn-sm" onClick={() => setPage((current) => Math.max(1, current - 1))} disabled={page === 1}>Previous</button>
                <button className="btn btn-outline btn-sm" onClick={() => setPage((current) => current + 1)} disabled={page >= Math.ceil(userCount / 100)}>Next</button>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'roles' && isSuperAdmin && (
        <div className="mt-6 grid gap-4 md:grid-cols-2">
          {roles.map((role) => (
            <article key={role.id} className="rounded-xl border border-line bg-paper p-5">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3">
                  <span className="rounded-lg bg-sand p-2"><Shield size={18} /></span>
                  <div><h2 className="font-semibold text-ink">{role.name}</h2><p className="text-xs text-muted">{role.built_in ? 'Built-in role' : 'Custom role'}</p></div>
                </div>
                {role.id !== 'super_admin' && (
                  <div className="flex gap-2">
                    <button className="btn btn-outline btn-sm" onClick={() => setRoleForm({ id: role.id, name: role.name, permissions: role.permissions || [] })}>
                      <Pencil size={14} /> Edit
                    </button>
                    {!role.built_in && <button className="btn btn-outline btn-sm text-danger" onClick={() => deleteRole(role)} disabled={busy}>Delete</button>}
                  </div>
                )}
              </div>
              <p className="mt-4 text-sm text-muted">
                {role.id === 'super_admin'
                  ? 'Unrestricted access. Existing legacy administrator accounts retain this role.'
                  : (role.permissions || []).map((id) => permissions.find((item) => item.id === id)?.label || id).join(', ') || 'No permissions assigned.'}
              </p>
            </article>
          ))}
        </div>
      )}

      {tab === 'profile' && (
        <div className="mt-6 grid gap-6 lg:grid-cols-2">
          <form onSubmit={saveProfile} className="space-y-4 rounded-xl border border-line bg-paper p-6">
            <div className="flex items-center gap-3"><Users size={20} /><h2 className="text-lg font-semibold">Profile details</h2></div>
            <label className="block text-sm">Username<input className="field mt-1 w-full" value={profile.username} disabled /></label>
            <label className="block text-sm">Full name<input className="field mt-1 w-full" value={profile.full_name || ''} onChange={(event) => setProfile({ ...profile, full_name: event.target.value })} /></label>
            <label className="block text-sm">Email<input className="field mt-1 w-full" type="email" value={profile.email || ''} onChange={(event) => setProfile({ ...profile, email: event.target.value })} /></label>
            <p className="text-xs text-muted">Role: {profile.role_name || admin?.role}</p>
            <button type="submit" className="btn btn-primary" disabled={busy}><Check size={15} /> Save profile</button>
          </form>
          <form onSubmit={changeOwnPassword} className="space-y-4 rounded-xl border border-line bg-paper p-6">
            <h2 className="text-lg font-semibold">Change password</h2>
            <label className="block text-sm">Current password<input className="field mt-1 w-full" type="password" autoComplete="current-password" value={profilePassword.current_password} onChange={(event) => setProfilePassword({ ...profilePassword, current_password: event.target.value })} required /></label>
            <label className="block text-sm">New password<input className="field mt-1 w-full" type="password" autoComplete="new-password" minLength="8" value={profilePassword.new_password} onChange={(event) => setProfilePassword({ ...profilePassword, new_password: event.target.value })} required /></label>
            <button type="submit" className="btn btn-primary" disabled={busy}><KeyRound size={15} /> Change password</button>
          </form>
        </div>
      )}

      {tab === 'history' && (
        <div className="mt-6 overflow-hidden rounded-xl border border-line bg-paper">
          <div className="flex items-center gap-3 border-b border-line p-5"><KeyRound size={18} /><h2 className="font-semibold">Recent successful sign-ins</h2></div>
          {history.length ? history.map((entry, index) => (
            <div key={`${entry.timestamp}-${index}`} className="border-b border-line px-5 py-4 last:border-0">
              <p className="text-sm font-medium">Successful sign-in</p>
              <p className="mt-1 text-xs text-muted">{entry.timestamp ? new Date(entry.timestamp).toLocaleString() : 'Time unavailable'}</p>
            </div>
          )) : <p className="p-6 text-sm text-muted">No sign-in history is available yet.</p>}
        </div>
      )}

      {userForm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4" role="presentation">
          <form onSubmit={saveUser} className="max-h-[90vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-xl bg-paper p-6" role="dialog" aria-modal="true" aria-labelledby="admin-user-form-title">
            <div className="flex items-center justify-between"><h2 id="admin-user-form-title" className="text-xl font-semibold">{userForm.isEditing ? 'Edit admin' : 'Create admin'}</h2><button type="button" aria-label="Close" onClick={() => setUserForm(null)}><X size={20} /></button></div>
            {!userForm.isEditing && <label className="block text-sm">Username<input className="field mt-1 w-full" minLength="3" value={userForm.username} onChange={(event) => setUserForm({ ...userForm, username: event.target.value })} required /></label>}
            {!userForm.isEditing && <label className="block text-sm">Temporary password<input className="field mt-1 w-full" type="password" minLength="8" autoComplete="new-password" value={userForm.password} onChange={(event) => setUserForm({ ...userForm, password: event.target.value })} required /></label>}
            <label className="block text-sm">Full name<input className="field mt-1 w-full" value={userForm.full_name || ''} onChange={(event) => setUserForm({ ...userForm, full_name: event.target.value })} /></label>
            <label className="block text-sm">Email<input className="field mt-1 w-full" type="email" value={userForm.email || ''} onChange={(event) => setUserForm({ ...userForm, email: event.target.value || '' })} /></label>
            <label className="block text-sm">Role
              <select className="field mt-1 w-full" value={userForm.admin_role} onChange={(event) => setUserForm({ ...userForm, admin_role: event.target.value })} required>
                {availableRoles.map((role) => <option key={role.id} value={role.id}>{role.name}</option>)}
              </select>
            </label>
            {userForm.isEditing && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={userForm.is_active} onChange={(event) => setUserForm({ ...userForm, is_active: event.target.checked })} /> Account active</label>}
            <div className="flex justify-end gap-2"><button type="button" className="btn btn-outline" onClick={() => setUserForm(null)}>Cancel</button><button type="submit" className="btn btn-primary" disabled={busy}>{userForm.isEditing ? 'Save changes' : 'Create admin'}</button></div>
          </form>
        </div>
      )}

      {passwordUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4">
          <form onSubmit={resetPassword} className="w-full max-w-md space-y-4 rounded-xl bg-paper p-6" role="dialog" aria-modal="true">
            <div className="flex items-center justify-between"><h2 className="text-lg font-semibold">Reset {passwordUser.username}'s password</h2><button type="button" aria-label="Close" onClick={() => setPasswordUser(null)}><X size={20} /></button></div>
            <label className="block text-sm">New password<input className="field mt-1 w-full" type="password" autoComplete="new-password" minLength="8" value={passwordUser.new_password} onChange={(event) => setPasswordUser({ ...passwordUser, new_password: event.target.value })} required /></label>
            <div className="flex justify-end gap-2"><button type="button" className="btn btn-outline" onClick={() => setPasswordUser(null)}>Cancel</button><button type="submit" className="btn btn-primary" disabled={busy}>Reset password</button></div>
          </form>
        </div>
      )}

      {roleForm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/50 p-4">
          <form onSubmit={saveRole} className="max-h-[90vh] w-full max-w-xl space-y-4 overflow-y-auto rounded-xl bg-paper p-6" role="dialog" aria-modal="true">
            <div className="flex items-center justify-between"><h2 className="text-xl font-semibold">{roleForm.id ? 'Edit role permissions' : 'Create role'}</h2><button type="button" aria-label="Close" onClick={() => setRoleForm(null)}><X size={20} /></button></div>
            <label className="block text-sm">Role name<input className="field mt-1 w-full" value={roleForm.name} onChange={(event) => setRoleForm({ ...roleForm, name: event.target.value })} required /></label>
            <fieldset><legend className="mb-2 text-sm font-medium">Permissions</legend><div className="grid gap-2 sm:grid-cols-2">
              {permissions.map((permission) => (
                <label key={permission.id} className="flex items-center gap-2 rounded-lg border border-line p-3 text-sm">
                  <input type="checkbox" checked={roleForm.permissions.includes(permission.id)} onChange={(event) => {
                    const selected = event.target.checked
                      ? [...roleForm.permissions, permission.id]
                      : roleForm.permissions.filter((id) => id !== permission.id);
                    setRoleForm({ ...roleForm, permissions: selected });
                  }} />
                  {permission.label}
                </label>
              ))}
            </div></fieldset>
            <div className="flex justify-end gap-2"><button type="button" className="btn btn-outline" onClick={() => setRoleForm(null)}>Cancel</button><button type="submit" className="btn btn-primary" disabled={busy}>Save role</button></div>
          </form>
        </div>
      )}

      {deleteDialog && (
        <DeleteConfirmationModal
          title={deleteDialog.title}
          message={deleteDialog.message}
          confirmText={deleteDialog.confirmText}
          cancelText="Cancel"
          loading={busy}
          onConfirm={deleteDialog.onConfirm}
          onCancel={() => setDeleteDialog(null)}
        />
      )}
    </section>
  );
}
