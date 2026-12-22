import api from './api';

/**
 * Trusted Django-proxied client for the Windows 11 Backup Agent.
 * NO permanent or session agent token is ever stored in browser JavaScript,
 * localStorage, sessionStorage, or URLs.
 */
export const windowsAgentApi = {
  async getStatus() {
    const response = await api.get('/admin-portal/backups/agent/status/');
    return response.data;
  },

  async pair(pairingToken) {
    const response = await api.post('/admin-portal/backups/agent/pair/', {
      pairing_token: String(pairingToken || '').trim(),
    });
    return response.data;
  },

  async disconnect() {
    const response = await api.post('/admin-portal/backups/agent/disconnect/', {});
    return response.data;
  },

  async selectLocalFolder() {
    const response = await api.post('/admin-portal/backups/agent/folder/select/', {}, { timeout: 125000 });
    return response.data;
  },

  async testLocalFolder(path = '', createIfMissing = false) {
    const response = await api.post('/admin-portal/backups/agent/folder/test/', {
      path,
      create_if_missing: createIfMissing,
    });
    return response.data;
  },

  async detectUsbDrives() {
    const response = await api.get('/admin-portal/backups/agent/usb/drives/');
    return response.data;
  },

  async selectUsbDrive(payload) {
    const response = await api.post('/admin-portal/backups/agent/usb/select/', payload);
    return response.data;
  },

  async testUsbDrive() {
    const response = await api.post('/admin-portal/backups/agent/usb/test/', {});
    return response.data;
  },
};

export default windowsAgentApi;
