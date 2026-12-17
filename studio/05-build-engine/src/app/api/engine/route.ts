import { errorResponse, runEngine } from "@/lib/engine";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const ALLOWED = new Set(["simulate", "sensitivity", "synthetic", "optimize"]);

/** Generic engine endpoint for the synthetic laboratory. */
export async function POST(request: Request) {
  try {
    const body = (await request.json()) as { cmd?: string; payload?: unknown };
    if (!body.cmd || !ALLOWED.has(body.cmd)) {
      return Response.json({ error: `Unsupported command '${body.cmd}'` }, { status: 400 });
    }
    const result = await runEngine(body.cmd, body.payload ?? {});
    return Response.json(result);
  } catch (err) {
    return errorResponse(err);
  }
}
