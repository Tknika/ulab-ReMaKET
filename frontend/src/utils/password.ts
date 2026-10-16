const PASSWORD_RE = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^\w\s]).{8,}$/

export function validatePassword(value: string): string | null {
  if (value.length < 8) return 'password_policy.min_length'
  if (!/[a-z]/.test(value)) return 'password_policy.needs_lowercase'
  if (!/[A-Z]/.test(value)) return 'password_policy.needs_uppercase'
  if (!/\d/.test(value)) return 'password_policy.needs_number'
  if (!/[^\w\s]/.test(value)) return 'password_policy.needs_special'
  if (!PASSWORD_RE.test(value)) return 'password_policy.invalid'
  return null
}
