export const isValidEmail = (value) => (
  typeof value === 'string' && value.length <= 254 && /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(value.trim())
);

export const isValidPhone = (value) => {
  if (typeof value !== 'string') return false;
  const compact = value.trim().replace(/[\s().-]/g, '');
  if (!/^\+?\d{7,15}$/.test(compact)) return false;
  const digits = compact.replace(/^\+/, '');
  if (digits.length === 10) return /^[6-9]/.test(digits);
  if (digits.length === 11 && digits.startsWith('0')) return /^[6-9]/.test(digits.slice(1));
  if (digits.length === 12 && digits.startsWith('91')) return /^[6-9]/.test(digits.slice(2));
  return true;
};

export const isValidPincode = (value) => (
  typeof value === 'string' && /^[1-9]\d{5}$/.test(value.trim())
);

export const isValidPrice = (value) => {
  const num = Number(value);
  return !Number.isNaN(num) && num > 0 && num <= 1000000;
};

export const isValidQuantity = (value) => {
  const num = Number(value);
  return Number.isInteger(num) && num >= 1 && num <= 50;
};

export const sanitizeString = (value) => {
  if (typeof value !== 'string') return '';
  return value.trim().replace(/<[^>]*>/g, '');
};

