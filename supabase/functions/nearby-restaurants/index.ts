import { createClient } from "npm:@supabase/supabase-js@2";

type BrandRow = {
  id: number;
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

type NearbyRestaurant = {
  name: string;
  brand: string;
  brand_slug: string;
  has_deals: boolean;
  address: string | null;
  latitude: number;
  longitude: number;
  distance_m?: number | null;
};

type PostpassFeature = {
  geometry?: {
    coordinates?: unknown[];
  };
  properties?: {
    osm_id?: string | number;
    osm_type?: string;
    tags?: Record<string, unknown>;
  };
};

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers":
    "authorization, x-client-info, apikey, content-type",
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

function firstNonEmpty(...values: unknown[]): string {
  for (const value of values) {
    const text = String(value ?? "").trim();
    if (text) return text;
  }
  return "";
}

function buildAddress(tags: Record<string, unknown>): string | null {
  const full = firstNonEmpty(tags["addr:full"]);
  if (full) return full;

  const line1 = firstNonEmpty(
    [firstNonEmpty(tags["addr:housenumber"]), firstNonEmpty(tags["addr:street"])]
      .filter(Boolean)
      .join(" "),
  );
  const line2 = [
    firstNonEmpty(tags["addr:city"], tags["addr:town"], tags["addr:village"]),
    firstNonEmpty(tags["addr:state"]),
    firstNonEmpty(tags["addr:postcode"]),
  ]
    .filter(Boolean)
    .join(", ");

  const parts = [line1, line2].filter(Boolean);
  return parts.length > 0 ? parts.join(", ") : null;
}

function parseBool(value: unknown): boolean | null {
  const normalized = String(value ?? "").trim().toLowerCase();
  if (!normalized) return null;
  if (["yes", "true", "1", "only"].includes(normalized)) return true;
  if (["no", "false", "0"].includes(normalized)) return false;
  return null;
}

function bboxFromRadius(
  latitude: number,
  longitude: number,
  radiusM: number,
): [number, number, number, number] {
  const latDelta = radiusM / 111320.0;
  const lonDivisor = Math.max(
    111320.0 * Math.cos((latitude * Math.PI) / 180),
    1e-6,
  );
  const lonDelta = radiusM / lonDivisor;
  return [
    longitude - lonDelta,
    latitude - latDelta,
    longitude + lonDelta,
    latitude + latDelta,
  ];
}

function postpassQuery(
  minLon: number,
  minLat: number,
  maxLon: number,
  maxLat: number,
): string {
  return `
SELECT osm_id, osm_type, tags, st_centroid(geom)
FROM postpass_pointpolygon
WHERE tags->>'amenity' IN ('restaurant', 'fast_food')
  AND geom && st_makeenvelope(${minLon}, ${minLat}, ${maxLon}, ${maxLat}, 4326)
`.trim();
}

async function queryPostpass(sql: string): Promise<PostpassFeature[]> {
  const endpoint =
    Deno.env.get("POSTPASS_API_URL") ??
    "https://postpass.geofabrik.de/api/0.2/interpreter";
  const response = await fetch(
    `${endpoint}?${new URLSearchParams({
      data: sql,
      "options[pretty]": "false",
    }).toString()}`,
    { method: "GET" },
  );

  if (!response.ok) {
    throw new Error(`Nearby provider failed with HTTP ${response.status}`);
  }

  const payload = await response.json();
  return Array.isArray(payload.features) ? payload.features : [];
}

function matchBrand(
  tags: Record<string, unknown>,
  brands: BrandRow[],
): BrandRow | null {
  const candidates = new Set(
    [
      firstNonEmpty(tags.name),
      firstNonEmpty(tags.brand),
      firstNonEmpty(tags.operator),
      [
        firstNonEmpty(tags.name),
        firstNonEmpty(tags.brand),
        firstNonEmpty(tags.operator),
      ]
        .filter(Boolean)
        .join(" "),
    ]
      .map((value) => normalize(value))
      .filter(Boolean),
  );

  for (const brand of brands) {
    const normalizedBrand = normalize(brand.name);
    if (!normalizedBrand) continue;

    for (const candidate of candidates) {
      if (candidate.includes(normalizedBrand)) {
        return brand;
      }
      if (candidate.length >= 5 && normalizedBrand.includes(candidate)) {
        return brand;
      }
    }
  }

  return null;
}

function featureToLocationRow(
  feature: PostpassFeature,
  brands: BrandRow[],
): Record<string, unknown> | null {
  const tags = feature.properties?.tags ?? {};
  const coordinates = feature.geometry?.coordinates ?? [];
  const latitude = Number(coordinates[1]);
  const longitude = Number(coordinates[0]);
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
    return null;
  }

  const osmId = feature.properties?.osm_id;
  const osmType = feature.properties?.osm_type;
  if (!osmId || !osmType) {
    return null;
  }

  const brand = matchBrand(tags, brands);
  if (!brand) {
    return null;
  }

  const storeName = firstNonEmpty(tags.name, tags.brand, brand.name);
  const addressLine1 = firstNonEmpty(
    [firstNonEmpty(tags["addr:housenumber"]), firstNonEmpty(tags["addr:street"])]
      .filter(Boolean)
      .join(" "),
    tags["addr:full"],
    storeName,
    brand.name,
  );
  const city = firstNonEmpty(
    tags["addr:city"],
    tags["addr:town"],
    tags["addr:village"],
    tags["addr:hamlet"],
    tags["is_in:city"],
  );

  const takeaway = parseBool(tags.takeaway);
  const driveThru = parseBool(tags.drive_through);
  const delivery = parseBool(tags.delivery);
  let dineIn = parseBool(tags.indoor_seating);
  if (
    dineIn === null &&
    takeaway === true &&
    String(tags.takeaway ?? "").trim().toLowerCase() === "only"
  ) {
    dineIn = false;
  }

  return {
    brand_id: brand.id,
    external_location_id: `${osmType}:${osmId}`,
    store_name: storeName,
    address_line_1: addressLine1,
    address_line_2: null,
    city,
    state_code: firstNonEmpty(tags["addr:state"]).toUpperCase() || null,
    postal_code: firstNonEmpty(tags["addr:postcode"]) || null,
    country_code: (firstNonEmpty(tags["addr:country"]).toUpperCase() || "US")
      .slice(0, 2),
    phone: firstNonEmpty(tags.phone, tags["contact:phone"]) || null,
    timezone_name: null,
    latitude,
    longitude,
    supports_drive_thru: driveThru,
    supports_pickup: takeaway,
    supports_delivery: delivery,
    supports_dine_in: dineIn,
    location_status: "active",
    last_verified_at: new Date().toISOString(),
  };
}

function normalizeNearbyRows(data: unknown): NearbyRestaurant[] {
  if (!Array.isArray(data)) return [];
  return data.filter((row): row is NearbyRestaurant => {
    if (!row || typeof row !== "object") return false;
    const record = row as Record<string, unknown>;
    return (
      typeof record.name === "string" &&
      typeof record.brand === "string" &&
      typeof record.brand_slug === "string"
    );
  });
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
    const supabaseUrl = Deno.env.get("SUPABASE_URL");
    const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
    if (!supabaseUrl || !serviceRoleKey) {
      throw new Error("Supabase function environment is missing admin credentials.");
    }

    const payload = (await request.json()) as NearbyRequest;
    const latitude = Number(payload.latitude);
    const longitude = Number(payload.longitude);
    if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
      return new Response(
        JSON.stringify({ error: "latitude and longitude are required" }),
        {
          status: 400,
          headers: { ...corsHeaders, "Content-Type": "application/json" },
        },
      );
    }

    const radiusM = clamp(Number(payload.radius_m ?? 4000), 250, 20000);
    const limit = clamp(Number(payload.limit ?? 25), 1, 100);
    const keyword = firstNonEmpty(payload.keyword);
    const brandSlugs = (payload.brand_slugs ?? [])
      .map((slug) => slug.trim())
      .filter(Boolean);

    const supabaseAdmin = createClient(supabaseUrl, serviceRoleKey, {
      auth: { persistSession: false, autoRefreshToken: false },
    });

    const rpcParams: Record<string, unknown> = {
      p_latitude: latitude,
      p_longitude: longitude,
      p_radius_m: radiusM,
      p_limit: limit,
    };
    if (keyword.trim()) rpcParams.p_keyword = keyword.trim();
    if (brandSlugs.length > 0) rpcParams.p_brand_slugs = brandSlugs;

    const existing = await supabaseAdmin.rpc("get_nearby_restaurants", rpcParams);
    if (existing.error) {
      throw new Error(existing.error.message);
    }
    const existingRows = normalizeNearbyRows(existing.data);
    if (existingRows.length > 0) {
      return new Response(
        JSON.stringify({
          source: "database",
          seeded_count: 0,
          restaurants: existingRows,
        }),
        {
          headers: { ...corsHeaders, "Content-Type": "application/json" },
        },
      );
    }

    let brandsQuery = supabaseAdmin.from("brands").select("id,slug,name").order(
      "name",
    );
    if (brandSlugs.length > 0) {
      brandsQuery = brandsQuery.in("slug", brandSlugs);
    }
    const brandsResult = await brandsQuery;
    if (brandsResult.error) {
      throw new Error(brandsResult.error.message);
    }
    const brands = ((brandsResult.data ?? []) as BrandRow[]).sort(
      (a, b) => b.name.length - a.name.length,
    );
    if (brands.length === 0) {
      return new Response(JSON.stringify({ source: "database", restaurants: [] }), {
        headers: { ...corsHeaders, "Content-Type": "application/json" },
      });
    }

    const [minLon, minLat, maxLon, maxLat] = bboxFromRadius(
      latitude,
      longitude,
      radiusM,
    );
    const features = await queryPostpass(postpassQuery(minLon, minLat, maxLon, maxLat));

    const deduped = new Map<string, Record<string, unknown>>();
    for (const feature of features) {
      const row = featureToLocationRow(feature, brands);
      if (!row) continue;
      const key = `${row.brand_id}:${row.external_location_id}`;
      if (!deduped.has(key)) {
        deduped.set(key, row);
      }
      if (deduped.size >= Math.max(limit * 10, 200)) {
        break;
      }
    }

    const locationRows = [...deduped.values()];
    if (locationRows.length > 0) {
      const upsertResult = await supabaseAdmin
        .from("brand_locations")
        .upsert(locationRows, { onConflict: "brand_id,external_location_id" });
      if (upsertResult.error) {
        throw new Error(upsertResult.error.message);
      }
    }

    const refreshed = await supabaseAdmin.rpc("get_nearby_restaurants", rpcParams);
    if (refreshed.error) {
      throw new Error(refreshed.error.message);
    }

    return new Response(
      JSON.stringify({
        source: "seeded",
        seeded_count: locationRows.length,
        restaurants: normalizeNearbyRows(refreshed.data),
      }),
      {
        headers: { ...corsHeaders, "Content-Type": "application/json" },
      },
    );
  } catch (error) {
    return new Response(
      JSON.stringify({
        error: error instanceof Error ? error.message : String(error),
      }),
      {
        status: 502,
        headers: { ...corsHeaders, "Content-Type": "application/json" },
      },
    );
  }
});
