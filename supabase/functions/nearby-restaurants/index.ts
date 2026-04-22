type Brand = {
  slug: string;
  name: string;
};

type NearbyRequest = {
  latitude?: number;
  longitude?: number;
  radius_m?: number;
  limit?: number;
  keyword?: string;
  brand_slugs?: string[];
};

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

function normalize(value: string): string {
  return value
    .toLowerCase()
    .replace(/&/g, "and")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function distanceSort(a: Record<string, unknown>, b: Record<string, unknown>) {
  return Number(a.distance_m ?? 0) - Number(b.distance_m ?? 0);
}

async function fetchBrands(authHeader: string | null): Promise<Brand[]> {
  const supabaseUrl = Deno.env.get("SUPABASE_URL");
  const anonKey = Deno.env.get("SUPABASE_ANON_KEY");
  if (!supabaseUrl || !anonKey) return [];

  const response = await fetch(`${supabaseUrl}/rest/v1/brands?select=slug,name`, {
    headers: {
      apikey: anonKey,
      Authorization: authHeader ?? `Bearer ${anonKey}`,
    },
  });

  if (!response.ok) return [];
  const brands = (await response.json()) as Brand[];
  return brands.sort((a, b) => b.name.length - a.name.length);
}

function matchBrand(name: string, brands: Brand[]): Brand | null {
  const normalizedName = normalize(name);
  for (const brand of brands) {
    const normalizedBrand = normalize(brand.name);
    if (
      normalizedName === normalizedBrand ||
      normalizedName.includes(normalizedBrand) ||
      normalizedBrand.includes(normalizedName)
    ) {
      return brand;
    }
  }
  return null;
}

async function queryOverpass(query: string): Promise<Record<string, unknown>> {
  const body = new URLSearchParams({ data: query });
  const endpoints = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
  ];

  let lastStatus = 0;
  for (const endpoint of endpoints) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 7000);
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
          "User-Agent": "foodeals-supabase-nearby/1.0",
        },
        body,
        signal: controller.signal,
      });
      lastStatus = response.status;
      if (response.ok) return await response.json();
    } catch (_error) {
      lastStatus = 0;
    } finally {
      clearTimeout(timeout);
    }
  }

  throw new Error(`Nearby provider failed with HTTP ${lastStatus}`);
}

Deno.serve(async (request) => {
  if (request.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }

  if (request.method !== "POST") {
    return new Response(JSON.stringify({ error: "Method not allowed" }), {
      status: 405,
      headers: { ...corsHeaders, "Content-Type": "application/json" },
    });
  }

  try {
    const payload = (await request.json()) as NearbyRequest;
    const latitude = Number(payload.latitude);
    const longitude = Number(payload.longitude);

    if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
      return new Response(JSON.stringify({ error: "latitude and longitude are required" }), {
        status: 400,
        headers: { ...corsHeaders, "Content-Type": "application/json" },
      });
    }

    const radiusM = clamp(Number(payload.radius_m ?? 4000), 250, 20000);
    const limit = clamp(Number(payload.limit ?? 25), 1, 100);
    const keyword = normalize(payload.keyword ?? "");
    const requestedSlugs = new Set((payload.brand_slugs ?? []).map((slug) => slug.trim()).filter(Boolean));
    const brands = await fetchBrands(request.headers.get("Authorization"));

    const overpassLimit = clamp(limit * 5, 25, 250);
    const query = `
[out:json][timeout:25];
(
  node["amenity"~"fast_food|restaurant"](around:${radiusM},${latitude},${longitude});
  way["amenity"~"fast_food|restaurant"](around:${radiusM},${latitude},${longitude});
  relation["amenity"~"fast_food|restaurant"](around:${radiusM},${latitude},${longitude});
);
out center ${overpassLimit};
`.trim();

    const data = await queryOverpass(query);
    const elements = Array.isArray(data.elements) ? data.elements : [];
    const results: Record<string, unknown>[] = [];
    const seen = new Set<string>();

    for (const element of elements) {
      const tags = element.tags ?? {};
      const name = String(tags.name ?? "").trim();
      if (!name) continue;

      const brand = matchBrand(name, brands);
      if (!brand) continue;
      if (requestedSlugs.size > 0 && !requestedSlugs.has(brand.slug)) continue;
      if (keyword && !normalize(`${name} ${brand.name}`).includes(keyword)) continue;

      const lat = Number(element.lat ?? element.center?.lat);
      const lon = Number(element.lon ?? element.center?.lon);
      if (!Number.isFinite(lat) || !Number.isFinite(lon)) continue;

      const key = `${brand.slug}:${lat.toFixed(4)}:${lon.toFixed(4)}`;
      if (seen.has(key)) continue;
      seen.add(key);

      const address = [
        tags["addr:housenumber"],
        tags["addr:street"],
        tags["addr:city"],
        tags["addr:state"],
        tags["addr:postcode"],
      ]
        .filter(Boolean)
        .join(", ");

      results.push({
        name,
        brand: brand.name,
        brand_slug: brand.slug,
        has_deals: true,
        address: address || null,
        latitude: lat,
        longitude: lon,
        distance_m: null,
      });

      if (results.length >= limit) break;
    }

    return new Response(JSON.stringify({ restaurants: results.sort(distanceSort).slice(0, limit) }), {
      headers: { ...corsHeaders, "Content-Type": "application/json" },
    });
  } catch (error) {
    return new Response(JSON.stringify({ error: error instanceof Error ? error.message : String(error) }), {
      status: 502,
      headers: { ...corsHeaders, "Content-Type": "application/json" },
    });
  }
});
