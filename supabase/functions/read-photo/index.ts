// read-photo: a menu or receipt photo in, structured lines out.
//
// The walk-in page (website/here.js) sends a downscaled JPEG plus the
// chain's menu names; this asks a vision model on OpenRouter for JSON that
// fits a strict schema, and returns it. Matching, arithmetic checks and
// ranking happen in the browser (website/photo.js), where they are tested.
//
// The photo is not stored. Requests are counted per hashed IP in
// photo_reads (service role only) to bound cost.
//
// Secrets: OPENROUTER_API_KEY (required), OPENROUTER_MODELS (optional,
// comma-separated, tried in order).
//
// Free models only: any model id not ending in ":free" is dropped, even
// when set through OPENROUTER_MODELS, so a call can never be billed.
import { createClient } from "npm:@supabase/supabase-js@2";

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers":
    "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

// Free vision models that support strict JSON-schema output, tried in order.
const DEFAULT_MODELS = [
  "nvidia/nemotron-3.5-super-vl:free",
  "particle-ai/particle-1:free",
];
const MAX_IMAGE_CHARS = 6_000_000; // ~4.5 MB of JPEG as base64
const MAX_MENU_NAMES = 400;
const MAX_LINES = 80;
const PER_IP_PER_HOUR = 20;
const ALL_PER_DAY = 500;

type Kind = "menu" | "receipt";

const nullableNumber = { type: ["number", "null"] };
const nullableString = { type: ["string", "null"] };

const SCHEMAS: Record<Kind, Record<string, unknown>> = {
  menu: {
    type: "object",
    additionalProperties: false,
    required: ["is_menu", "restaurant", "items"],
    properties: {
      is_menu: { type: "boolean" },
      restaurant: nullableString,
      items: {
        type: "array",
        items: {
          type: "object",
          additionalProperties: false,
          required: ["name", "menu_name", "price", "calories", "section"],
          properties: {
            name: { type: "string" },
            menu_name: nullableString,
            price: nullableNumber,
            calories: nullableNumber,
            section: nullableString,
          },
        },
      },
    },
  },
  receipt: {
    type: "object",
    additionalProperties: false,
    required: ["is_receipt", "store", "date", "items", "subtotal", "total"],
    properties: {
      is_receipt: { type: "boolean" },
      store: nullableString,
      date: nullableString,
      subtotal: nullableNumber,
      total: nullableNumber,
      items: {
        type: "array",
        items: {
          type: "object",
          additionalProperties: false,
          required: ["name", "menu_name", "qty", "unit_price", "line_total"],
          properties: {
            name: { type: "string" },
            menu_name: nullableString,
            qty: { type: "number" },
            unit_price: nullableNumber,
            line_total: nullableNumber,
          },
        },
      },
    },
  },
};

function prompt(kind: Kind, brand: string, names: string[]): string {
  const common =
    `The restaurant is ${brand || "unknown"}.\n` +
    "For menu_name: if a line is clearly one of the menu items listed " +
    "below, copy that name exactly; otherwise null. Never guess.\n" +
    "Read only what is printed. Do not invent items, prices or calories.\n";
  const menu = names.length
    ? "Menu items we know:\n" + names.map((n) => "- " + n).join("\n")
    : "";
  if (kind === "menu") {
    return "You read photos of restaurant menus and menu boards.\n" +
      "Return every item that has a printed price. An item sold in " +
      "several sizes or piece counts is one entry per size, with the size " +
      "in name (\"Chicken Nuggets 10 pc\"). Combos and meals are entries " +
      "too. calories only if printed next to that item. Set is_menu false " +
      "and items empty if the photo is not a menu.\n" + common + menu;
  }
  return "You read photos of restaurant receipts.\n" +
    "Return each purchased line: name as printed, qty, unit_price and " +
    "line_total. Skip $0.00 modifier lines (\"NO PICKLES\"). Discounts and " +
    "coupons are lines with a negative line_total. subtotal is before tax. " +
    "date as YYYY-MM-DD. Do not return card numbers, names or any other " +
    "personal details. Set is_receipt false and items empty if the photo " +
    "is not a receipt.\n" + common + menu;
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json" },
  });
}

async function sha256(text: string): Promise<string> {
  const data = new TextEncoder().encode(text);
  const hash = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(hash))
    .map((b) => b.toString(16).padStart(2, "0")).join("");
}

function num(v: unknown): number | null {
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? Math.round(n * 100) / 100 : null;
}

function str(v: unknown, max = 120): string | null {
  return typeof v === "string" && v.trim() ? v.trim().slice(0, max) : null;
}

// Whatever came back, only the fields the page uses, in range.
function clean(kind: Kind, raw: Record<string, unknown>) {
  const items = Array.isArray(raw.items) ? raw.items.slice(0, MAX_LINES) : [];
  if (kind === "menu") {
    return {
      kind,
      ok: raw.is_menu !== false,
      restaurant: str(raw.restaurant),
      items: items.map((it: Record<string, unknown>) => ({
        name: str(it.name) ?? "",
        menu_name: str(it.menu_name),
        price: num(it.price),
        calories: num(it.calories),
        section: str(it.section, 60),
      })).filter((it) => it.name),
    };
  }
  const date = str(raw.date, 10);
  return {
    kind,
    ok: raw.is_receipt !== false,
    store: str(raw.store),
    date: date && /^\d{4}-\d{2}-\d{2}$/.test(date) ? date : null,
    subtotal: num(raw.subtotal),
    total: num(raw.total),
    items: items.map((it: Record<string, unknown>) => ({
      name: str(it.name) ?? "",
      menu_name: str(it.menu_name),
      qty: num(it.qty) && num(it.qty)! > 0 ? num(it.qty) : 1,
      unit_price: num(it.unit_price),
      line_total: num(it.line_total),
    })).filter((it) => it.name),
  };
}

Deno.serve(async (request) => {
  if (request.method === "OPTIONS") return new Response("ok", { headers: corsHeaders });
  if (request.method !== "POST") return json({ error: "POST only" }, 405);

  const apiKey = Deno.env.get("OPENROUTER_API_KEY");
  const supabaseUrl = Deno.env.get("SUPABASE_URL");
  const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!apiKey || !supabaseUrl || !serviceRoleKey) {
    return json({ error: "Photo reading isn't set up yet." }, 503);
  }

  let body: Record<string, unknown>;
  try {
    body = await request.json();
  } catch {
    return json({ error: "Bad request" }, 400);
  }
  const kind = body.kind === "receipt" ? "receipt" : body.kind === "menu" ? "menu" : null;
  const image = typeof body.image === "string" ? body.image : "";
  if (!kind) return json({ error: "kind must be menu or receipt" }, 400);
  if (!/^data:image\/(jpeg|png|webp);base64,/.test(image) || image.length > MAX_IMAGE_CHARS) {
    return json({ error: "Send one JPEG, PNG or WebP under 4 MB." }, 400);
  }
  const brand = str(body.brand_name, 60) ?? "";
  const names = (Array.isArray(body.menu_names) ? body.menu_names : [])
    .map((n: unknown) => str(n, 80)).filter(Boolean).slice(0, MAX_MENU_NAMES) as string[];

  // Rate limit: per IP per hour, and everyone per day.
  const db = createClient(supabaseUrl, serviceRoleKey, { auth: { persistSession: false } });
  const ip = (request.headers.get("x-forwarded-for") ?? "").split(",")[0].trim() || "unknown";
  const ipHash = await sha256(ip + "|eatry-photo");
  const hourAgo = new Date(Date.now() - 3600_000).toISOString();
  const dayAgo = new Date(Date.now() - 86400_000).toISOString();
  const [mine, all] = await Promise.all([
    db.from("photo_reads").select("id", { count: "exact", head: true })
      .eq("ip_hash", ipHash).gte("read_at", hourAgo),
    db.from("photo_reads").select("id", { count: "exact", head: true })
      .gte("read_at", dayAgo),
  ]);
  if (mine.error || all.error) return json({ error: "Try again in a minute." }, 503);
  if ((mine.count ?? 0) >= PER_IP_PER_HOUR) {
    return json({ error: "That's a lot of photos. Try again in an hour." }, 429);
  }
  if ((all.count ?? 0) >= ALL_PER_DAY) {
    return json({ error: "Photo reading is at its daily limit. Try again tomorrow." }, 429);
  }
  await db.from("photo_reads").insert({ ip_hash: ipHash, kind });

  const models = (Deno.env.get("OPENROUTER_MODELS") ?? "")
    .split(",").map((m) => m.trim()).filter((m) => m.endsWith(":free"));
  const res = await fetch("https://openrouter.ai/api/v1/chat/completions", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${apiKey}`,
      "Content-Type": "application/json",
      "HTTP-Referer": "https://eatry-web.onrender.com",
      "X-Title": "Eatry",
    },
    body: JSON.stringify({
      models: models.length ? models : DEFAULT_MODELS,
      temperature: 0,
      // Only route to providers that honour the JSON schema.
      provider: { require_parameters: true },
      response_format: {
        type: "json_schema",
        json_schema: { name: kind, strict: true, schema: SCHEMAS[kind] },
      },
      messages: [
        { role: "system", content: prompt(kind, brand, names) },
        {
          role: "user",
          content: [
            { type: "text", text: `Read this ${kind} photo.` },
            { type: "image_url", image_url: { url: image } },
          ],
        },
      ],
    }),
  });
  if (!res.ok) {
    const text = await res.text();
    console.error("openrouter", res.status, text.slice(0, 500));
    // The upstream status and message say which side failed (401 key, 402
    // credits, 403 key limit or guardrail, 429 rate limit); neither holds
    // anything secret.
    let reason = "";
    try { reason = String(JSON.parse(text)?.error?.message ?? "").replace(/https?:\/\/\S+/g, "").slice(0, 120); } catch { /* not JSON */ }
    return json({ error: "Couldn't read the photo. Try again.", upstream: res.status, reason }, 502);
  }
  const data = await res.json();
  const content = data?.choices?.[0]?.message?.content;
  let parsed: Record<string, unknown>;
  try {
    parsed = typeof content === "string" ? JSON.parse(content) : content;
    if (!parsed || typeof parsed !== "object") throw new Error("empty");
  } catch {
    console.error("unparseable", data?.model, String(content).slice(0, 300));
    return json({ error: "Couldn't read the photo. Try again." }, 502);
  }
  return json({ ...clean(kind, parsed), model: data?.model ?? null });
});
