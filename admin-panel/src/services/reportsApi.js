import api from './api';

export const reportsApi = {
  async getReport({ type = 'sales', startDate, endDate } = {}, signal) {
    const params = { type };
    if (startDate && endDate) {
      params.start_date = startDate;
      params.end_date = endDate;
    }
    const response = await api.get('/admin-portal/reports/', { params, signal });
    return response.data;
  },

  async downloadExport({ type = 'sales', format = 'csv', startDate, endDate } = {}) {
    const params = { type, format };
    if (startDate && endDate) {
      params.start_date = startDate;
      params.end_date = endDate;
    }
    const response = await api.get('/admin-portal/reports/export/', {
      params,
      responseType: 'blob',
    });

    const mimeMap = {
      csv: 'text/csv;charset=utf-8;',
      xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      pdf: 'application/pdf',
    };

    const blob = new Blob([response.data], { type: mimeMap[format] || 'application/octet-stream' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    const dateStamp = new Date().toISOString().slice(0, 10);
    link.setAttribute('download', `peekpage_${type}_report_${dateStamp}.${format}`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  },
};

export default reportsApi;
