export type PositiveCents = number & { readonly __brand: "PositiveCents" };

export function toPositiveCents(value: number): PositiveCents {
  if (!Number.isInteger(value) || value <= 0) {
    throw new RangeError(`Expected positive integer cents, received ${value}`);
  }
  return value as PositiveCents;
}

export function formatPrice(amount: PositiveCents): string {
  return `$${(amount / 100).toFixed(2)}`;
}
