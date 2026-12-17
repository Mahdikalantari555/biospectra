import { readFile } from "node:fs/promises";
import path from "node:path";
import { errorResponse, RESULTS_DIR } from "@/lib/engine";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

/** Streams a georeferenced result GeoTIFF (EWT, LAI, Cab, Cm, N, ALA, RMSE, UNC). */
export async function GET(_req: Request, { params }: { params: Promise<{ file: string }> }) {
  try {
    const { file } = await params;
    if (!/^[a-zA-Z0-9_-]+\.tif$/.test(file)) {
      return Response.json({ error: "Invalid result name" }, { status: 400 });
    }
    const data = await readFile(path.join(RESULTS_DIR, file));
    return new Response(new Uint8Array(data), {
      headers: {
        "Content-Type": "image/tiff",
        "Content-Disposition": `attachment; filename="${file}"`,
        "Cache-Control": "no-store",
      },
    });
  } catch (err) {
    return errorResponse(err);
  }
}
