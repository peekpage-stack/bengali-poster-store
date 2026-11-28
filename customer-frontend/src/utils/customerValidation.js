export const isValidEmail = (value) => (
  value.length <= 254 && /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(value)
);

export const isValidPhone = (value) => {
  const compact = value.trim().replace(/[\s().-]/g, '');
  if (!/^\+?\d{7,15}$/.test(compact)) return false;
  const digits = compact.replace(/^\+/, '');
  if (digits.length === 10) return /^[6-9]/.test(digits);
  if (digits.length === 11 && digits.startsWith('0')) return /^[6-9]/.test(digits.slice(1));
  if (digits.length === 12 && digits.startsWith('91')) return /^[6-9]/.test(digits.slice(2));
  return true;
};
