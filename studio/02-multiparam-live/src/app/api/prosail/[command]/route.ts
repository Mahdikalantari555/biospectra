import { NextResponse } from "next/server";
import { getPythonEngine } from "@/lib/python-engine";

export async function POST(
  req: Request,
  { params }: { params: Promise<{ command: string }> }
) {
  const { command } = await params;
  const engine = getPythonEngine();
  let body: any = {};
  try {
    body = await req.json();
  } catch {
    // empty body ok
  }
  try {
    switch (command) {
      case "forward": {
        const r = await engine.forward(body.params || {});
        return NextResponse.json(r);
      }
      case "invert": {
        const r = await engine.invert(body.y_obs, body.method || "lut", body.kwargs || {});
        return NextResponse.json(r);
      }
      case "batch-invert": {
        const r = await engine.batchInvert(body.pixels, body.method || "lut", body.kwargs || {});
        return NextResponse.json(r);
      }
      case "build-lut": {
        const r = await engine.buildLut(body.n || 3000);
        return NextResponse.json(r);
      }
      case "sensitivity": {
        const r = await engine.sensitivity(body.n || 2000);
        return NextResponse.json(r);
      }
      case "evaluate": {
        const r = await engine.evaluate(body.method || "lut", body.n || 40, body.kwargs || {});
        return NextResponse.json(r);
      }
      case "health": {
        const r = await engine.health();
        return NextResponse.json(r);
      }
      default:
        return NextResponse.json({ ok: false, error: `Unknown command: ${command}` }, { status: 400 });
    }
  } catch (err: any) {
    return NextResponse.json({ ok: false, error: err?.message || String(err) }, { status: 500 });
  }
}

export async function GET(
  _req: Request,
  { params }: { params: Promise<{ command: string }> }
) {
  const { command } = await params;
  if (command === "health") {
    try {
      const r = await getPythonEngine().health();
      return NextResponse.json(r);
    } catch (err: any) {
      return NextResponse.json({ ok: false, error: err?.message }, { status: 500 });
    }
  }
  return NextResponse.json({ ok: false, error: "Use POST for this command" }, { status: 405 });
}
