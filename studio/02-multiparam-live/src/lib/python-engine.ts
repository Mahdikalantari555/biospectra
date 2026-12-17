/**
 * Python scientific engine bridge.
 *
 * Manages a persistent Python child process that receives JSON commands on
 * stdin and responds with JSON on stdout. This avoids paying the import
 * overhead for numpy/scipy/sklearn on every request.
 *
 * Works both for server-side API routes and for future Tauri sidecar usage.
 */

import { spawn, ChildProcess } from "child_process";
import path from "path";

const PYTHON_SCRIPT = path.join(process.cwd(), "src/python/engine.py");

type Pending = {
  resolve: (value: any) => void;
  reject: (err: Error) => void;
};

class PythonEngine {
  private proc: ChildProcess | null = null;
  private buffer = "";
  private pending: Pending[] = [];
  private idle = true;
  private commandQueue: Array<{ cmd: string; args: any; pending: Pending }> = [];
  private starting = false;
  private ready = false;

  constructor() {
    this.start();
  }

  private start() {
    if (this.starting) return;
    this.starting = true;
    try {
      this.proc = spawn("python3", [PYTHON_SCRIPT], {
        cwd: process.cwd(),
        env: { ...process.env, PYTHONUNBUFFERED: "1", PYTHONPATH: path.join(process.cwd(), "src/python") },
        stdio: ["pipe", "pipe", "pipe"],
      });

      this.proc.stdout?.on("data", (chunk: Buffer) => {
        this.buffer += chunk.toString("utf8");
        this.processBuffer();
      });

      this.proc.stderr?.on("data", (chunk: Buffer) => {
        const msg = chunk.toString("utf8");
        if (msg.trim()) {
          // eslint-disable-next-line no-console
          console.warn("[python stderr]", msg.slice(0, 500));
        }
      });

      this.proc.on("close", (code) => {
        // eslint-disable-next-line no-console
        console.warn(`[python] child exited with code ${code}; restarting...`);
        this.proc = null;
        this.ready = false;
        this.starting = false;
        setTimeout(() => this.start(), 500);
      });

      this.proc.on("error", (err) => {
        console.error("[python] spawn error:", err);
        this.starting = false;
        this.ready = false;
      });

      this.ready = true;
      this.starting = false;
      // Send a health check to verify
      this.send("health", {}).then(() => {
        // eslint-disable-next-line no-console
        console.log("[python] engine is ready");
      }).catch((e) => {
        console.error("[python] health check failed:", e?.message);
      });
    } catch (e) {
      this.starting = false;
      console.error("[python] failed to start:", e);
    }
  }

  private processBuffer() {
    // Each response is a complete single-line JSON object.
    let nlIdx: number;
    while ((nlIdx = this.buffer.indexOf("\n")) >= 0) {
      const line = this.buffer.slice(0, nlIdx).trim();
      this.buffer = this.buffer.slice(nlIdx + 1);
      if (!line) continue;
      const pending = this.pending.shift();
      if (!pending) continue;
      try {
        const parsed = JSON.parse(line);
        if (parsed.ok === false) {
          pending.reject(new Error(parsed.error || "Python engine error"));
        } else {
          pending.resolve(parsed);
        }
      } catch (e) {
        pending.reject(new Error(`Failed to parse Python response: ${line.slice(0, 200)}`));
      }
    }
  }

  private async send<T = any>(command: string, args: any = {}): Promise<T> {
    if (!this.ready || !this.proc) {
      // Wait briefly
      await new Promise((r) => setTimeout(r, 300));
      if (!this.ready || !this.proc) {
        // Start on demand
        this.start();
        await new Promise((r) => setTimeout(r, 1000));
      }
    }
    return new Promise<T>((resolve, reject) => {
      const payload = JSON.stringify({ command, args }) + "\n";
      const pending: Pending = { resolve: resolve as any, reject };
      this.pending.push(pending);
      try {
        this.proc!.stdin!.write(payload);
      } catch (e) {
        this.pending.pop();
        reject(e as Error);
      }
    });
  }

  async forward(params: Record<string, number>) {
    return this.send("forward", { params });
  }

  async invert(y_obs: number[], method: string = "lut", kwargs: any = {}) {
    return this.send("invert", { y_obs, method, kwargs });
  }

  async batchInvert(pixels: number[][], method: string = "lut", kwargs: any = {}) {
    return this.send("batch-invert", { pixels, method, kwargs });
  }

  async buildLut(n: number = 4000) {
    return this.send("build-lut", { n_samples: n });
  }

  async sensitivity(n: number = 2000) {
    return this.send("sensitivity", { n_samples: n });
  }

  async evaluate(method: string, n: number = 50, kwargs: any = {}) {
    return this.send("evaluate", { method, n_samples: n, kwargs });
  }

  async health() {
    return this.send("health", {});
  }
}

// Singleton
let instance: PythonEngine | null = null;

export function getPythonEngine(): PythonEngine {
  if (!instance) {
    instance = new PythonEngine();
  }
  return instance;
}

export type InversionResult = {
  x: number[];
  x_std?: number[];
  rmse: number;
  rmse_solution?: number;
  y_mod: number[];
  reflectance_full?: number[];
  param_names: string[];
  n_iter?: number;
  elapsed?: number;
};

export type ForwardResult = {
  wavelengths: number[];
  reflectance: number[];
  rho_leaf: number[];
  tau_leaf: number[];
  s2_reflectance: number[];
  s2_bands: string[];
  params: Record<string, number>;
};
