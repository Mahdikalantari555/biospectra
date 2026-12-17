import { NextRequest } from "next/server";
import { forwardSpectrum } from "@/lib/prosail/srf";
import { DEFAULT_PARAMS } from "@/lib/prosail/types";

export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  const params = { ...DEFAULT_PARAMS, ...(body.params ?? {}) };
  const { wl, refl, bands } = forwardSpectrum(params);
  return Response.json({ params, wl, refl, bands });
}
