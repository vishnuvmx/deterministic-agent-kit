export type UserId = string & { readonly __brand: "UserId" };

export type LookupResult<T> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly reason: "not_found" | "invalid_id" };

export function parseUserId(raw: string): LookupResult<UserId> {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { ok: false, reason: "invalid_id" };
  }
  return { ok: true, value: trimmed as UserId };
}
