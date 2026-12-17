import { NextResponse } from "next/server";
import { desc } from "drizzle-orm";
import { db } from "@/db";
import { srfSets } from "@/db/schema";
import { getStorageMode, setSetting } from "@/lib/storage";
import { MODEL_VERSION } from "@/lib/prosail/params";
import { builtinSrf, parseSrfCsv } from "@/lib/prosail/srf";
import { runSelfTests } from "@/lib/prosail/selftest";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(req: Request) {
  const u = new URL(req.url);
  if (u.searchParams.get("selftest")) {
    const t0 = Date.now();
    const tests = await runSelfTests();
    return NextResponse.json({ tests, seconds: (Date.now() - t0) / 1000, passed: tests.filter((t) => t.pass).length, total: tests.length });
  }
  const rows = await db.select({ id: srfSets.id, name: srfSets.name, source: srfSets.source }).from(srfSets).orderBy(desc(srfSets.id));
  const b = builtinSrf();
  return NextResponse.json({
    storageMode: await getStorageMode(),
    modelVersion: MODEL_VERSION,
    srf: [{ id: "builtin-approx", name: b.name, source: b.source }, ...rows.map((r) => ({ id: `db:${r.id}`, name: r.name, source: r.source }))],
    bands: b.bands.map((x) => ({ id: x.id, center: x.center, fwhm: x.fwhm, res: x.res })),
  });
}

export async function POST(req: Request) {
  try {
    const ct = req.headers.get("content-type") ?? "";
    if (ct.includes("multipart/form-data")) {
      const fd = await req.formData();
      const f = fd.get("file") as File;
      const set = parseSrfCsv(await f.text(), (fd.get("name") as string) || f.name);
      const [row] = await db.insert(srfSets).values({ name: set.name, source: "uploaded", data: set }).returning();
      return NextResponse.json({ id: `db:${row.id}` });
    }
    const b = (await req.json()) as { storageMode?: string };
    if (b.storageMode && ["project", "database", "hybrid"].includes(b.storageMode)) await setSetting("storageMode", b.storageMode);
    return NextResponse.json({ ok: true });
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 400 });
  }
}
