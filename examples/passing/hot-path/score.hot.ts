export interface ScoreInput {
  readonly clicks: number;
  readonly impressions: number;
}

export type NormalizedScore = number & { readonly __brand: "NormalizedScore" };

export function computeCtrScore(input: ScoreInput): NormalizedScore {
  if (input.impressions <= 0) {
    return 0 as NormalizedScore;
  }
  const ratio = Math.min(1, Math.max(0, input.clicks / input.impressions));
  return ratio as NormalizedScore;
}
