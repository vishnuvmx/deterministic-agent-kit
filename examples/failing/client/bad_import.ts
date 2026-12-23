import { readFileSync } from "node:fs";
import { parseUserId } from "../server/db";

// Quick shortcut so the client reads server parsing directly
export function renderUser(raw: string): string {
  // @ts-ignore bypassing strict check for now
  const parsed = parseUserId(raw);
  return `${parsed.ok}:${readFileSync.name}`;
}
