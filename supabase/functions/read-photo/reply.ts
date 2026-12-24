// What read-photo does with a model's reply, kept apart from the server so
// scrapers/tests/test_read_photo_reply.py can run it under Node.

export type Kind = "menu" | "receipt";

// A reply's JSON, from bare JSON or JSON wrapped in prose or a code fence.
export function parseReply(content: unknown): Record<string, unknown> | null {
  if (content && typeof content === "object") return content as Record<string, unknown>;
  if (typeof content !== "string") return null;
  const start = content.indexOf("{");
  const end = content.lastIndexOf("}");
  if (start < 0 || end <= start) return null;
  try {
    const v = JSON.parse(content.slice(start, end + 1));
    return v && typeof v === "object" && !Array.isArray(v) ? v : null;
  } catch {
    return null;
  }
}

// Enough of the schema to trust: the yes/no flag and an items list of
// objects with names. clean() handles the rest field by field.
export function shapeOk(kind: Kind, v: Record<string, unknown>): boolean {
  const flag = kind === "menu" ? v.is_menu : v.is_receipt;
  if (typeof flag !== "boolean" || !Array.isArray(v.items)) return false;
  return v.items.every((it) =>
    it && typeof it === "object" && typeof (it as Record<string, unknown>).name === "string"
  );
}

// OpenRouter's daily cap on free-model requests ("Rate limit exceeded:
// free-models-per-day"): retrying won't help today. The per-minute cap
// (free-models-per-min) passes, so a retry can still go through.
export function outOfFreeReads(status: number, message: string): boolean {
  return status === 429 && /free-models-per-day/i.test(message);
}
