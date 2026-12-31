import api from './api';

export const adminAuthApi = {
  async getCaptchaChallenge(previousChallengeId = '') {
    const params = previousChallengeId ? { previous_challenge_id: previousChallengeId } : {};
    const response = await api.get('/admin-portal/captcha/', { params });
    return response.data;
  },

  async login(username, password, captcha = null) {
    const payload = { username, password };
    if (captcha?.challengeId) {
      payload.captcha_id = captcha.challengeId;
      payload.captcha_answer = captcha.answer ?? '';
    }
    const response = await api.post('/admin-portal/login/', payload);
    return response.data;
  },

  async verifyToken() {
    const response = await api.get('/admin-portal/verify/');
    return response.data;
  },

  async recordActivity() {
    const response = await api.post('/admin-portal/session/activity/');
    return response.data;
  },

  async logout() {
    await api.post('/admin-portal/logout/');
  },
};
