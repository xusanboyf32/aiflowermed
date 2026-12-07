// Backend qoidalari bilan bir xil (app/auth/service.py, passwords.py) — xato darhol, serverga bormasdan
// ko'rinsin. Baribir asosiy tekshiruv backendda: frontend tekshiruvini aylanib o'tish oson.

export const USERNAME_MIN = 3;
export const USERNAME_MAX = 32;
export const PASSWORD_MIN = 8;
export const PASSWORD_MAX = 128;

export function usernameProblem(username: string): string | null {
  const u = username.trim();
  if (u.length < USERNAME_MIN) return `Login kamida ${USERNAME_MIN} belgidan iborat bo'lsin.`;
  if (u.length > USERNAME_MAX) return `Login ${USERNAME_MAX} belgidan oshmasin.`;
  return null;
}

export function passwordProblem(password: string): string | null {
  if (password.length < PASSWORD_MIN) return `Parol kamida ${PASSWORD_MIN} belgidan iborat bo'lsin.`;
  if (password.length > PASSWORD_MAX) return `Parol ${PASSWORD_MAX} belgidan oshmasin.`;
  if (new Set(password).size === 1) return "Parol bir xil belgidan iborat bo'lmasin.";
  return null;
}
