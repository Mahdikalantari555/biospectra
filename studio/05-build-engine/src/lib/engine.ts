import { spawn, type ChildProcessWithoutNullStreams } from "node:child_process";
import path from "node:path";

/**
 * Bridge to the Python scientific engine (python/engine/cli.py).
 *
 * Two persistent worker processes keep the NumPy/SciPy runtime warm:
 *   - "fast"  : interactive calls (simulate, sensitivity, optimize, preview, inspect)
 *   - "heavy" : long jobs (LUT benchmarks, satellite runs, demo generation)
 * Requests and replies are line-delimited JSON. The same contract can be served
 * by a bundled sidecar binary when the app is packaged with Tauri.
 */
export class EngineError extends Error {
  status: number;
  constructor(message: string, status = 422) {
    super(message);
    this.status = status;
  }
}

export const PROJECT_ROOT = process.cwd();
export const DATA_DIR = path.join(PROJECT_ROOT, "data");
export const RESULTS_DIR = path.join(DATA_DIR, "results");
export const SCENES_DIR = path.join(DATA_DIR, "scenes");

const HEAVY = new Set(["synthetic", "satellite", "make_demo"]);

interface Pending {
  resolve: (v: unknown) => void;
  reject: (e: Error) => void;
  timer: ReturnType<typeof setTimeout>;
}

class EngineWorker {
  private child: ChildProcessWithoutNullStreams | null = null;
  private pending = new Map<number, Pending>();
  private buffer = "";
  private stderrTail = "";
  private seq = 0;

  constructor(readonly name: string) {}

  private start(): ChildProcessWithoutNullStreams {
    const python = process.env.PYTHON_BIN || "python3";
    const script = path.join(PROJECT_ROOT, "python", "engine", "cli.py");
    const child = spawn(/* turbopackIgnore: true */ python, [script, "serve"], {
      cwd: path.join(PROJECT_ROOT, "python", "engine"),
      env: { ...process.env, DATA_DIR, PYTHONUNBUFFERED: "1", PYTHONDONTWRITEBYTECODE: "1" },
      stdio: ["pipe", "pipe", "pipe"],
    });
    child.stdout.setEncoding("utf8");
    child.stderr.setEncoding("utf8");
    child.stdout.on("data", (chunk: string) => this.onData(chunk));
    child.stderr.on("data", (chunk: string) => {
      this.stderrTail = (this.stderrTail + chunk).slice(-2000);
    });
    child.on("error", (err) => this.failAll(new EngineError(`Could not start Python engine (${python}): ${err.message}`, 500)));
    child.on("close", () => {
      if (this.child === child) this.child = null;
      this.failAll(new EngineError(`Engine worker '${this.name}' exited. ${this.stderrTail.slice(-600)}`, 500));
    });
    this.child = child;
    return child;
  }

  private onData(chunk: string) {
    this.buffer += chunk;
    let idx: number;
    while ((idx = this.buffer.indexOf("\n")) >= 0) {
      const line = this.buffer.slice(0, idx).trim();
      this.buffer = this.buffer.slice(idx + 1);
      if (!line) continue;
      let msg: { id: number; result?: unknown; error?: string; trace?: string };
      try {
        msg = JSON.parse(line);
      } catch {
        continue;
      }
      const p = this.pending.get(msg.id);
      if (!p) continue;
      this.pending.delete(msg.id);
      clearTimeout(p.timer);
      if (msg.error !== undefined) p.reject(new EngineError(msg.error, 422));
      else p.resolve(msg.result);
    }
  }

  private failAll(err: Error) {
    for (const [id, p] of this.pending) {
      clearTimeout(p.timer);
      p.reject(err);
      this.pending.delete(id);
    }
    this.buffer = "";
  }

  call<T>(cmd: string, payload: unknown, timeoutMs: number): Promise<T> {
    return new Promise<T>((resolve, reject) => {
      const child = this.child ?? this.start();
      const id = ++this.seq;
      const timer = setTimeout(() => {
        // A timed-out computation cannot be cancelled inside Python; restart the worker.
        this.pending.delete(id);
        reject(new EngineError(`Engine timed out after ${Math.round(timeoutMs / 1000)} s`, 504));
        if (this.child) {
          const c = this.child;
          this.child = null;
          c.kill("SIGKILL");
          this.failAll(new EngineError("Engine worker restarted after a timeout", 504));
        }
      }, timeoutMs);
      this.pending.set(id, { resolve: resolve as (v: unknown) => void, reject, timer });
      child.stdin.write(JSON.stringify({ id, cmd, payload }) + "\n");
    });
  }
}

const g = globalThis as typeof globalThis & { __pisEngineWorkers?: Record<string, EngineWorker> };
function worker(name: string): EngineWorker {
  g.__pisEngineWorkers ??= {};
  if (!g.__pisEngineWorkers[name]) g.__pisEngineWorkers[name] = new EngineWorker(name);
  return g.__pisEngineWorkers[name];
}

export async function runEngine<T = unknown>(cmd: string, payload: unknown, timeoutMs = 280_000): Promise<T> {
  const name = HEAVY.has(cmd) ? "heavy" : "fast";
  const effective = name === "heavy" ? Math.max(timeoutMs, 300_000) : timeoutMs;
  return worker(name).call<T>(cmd, payload, effective);
}

export function errorResponse(err: unknown) {
  const status = err instanceof EngineError ? err.status : 500;
  const message = err instanceof Error ? err.message : "Unexpected error";
  return Response.json({ error: message }, { status });
}
