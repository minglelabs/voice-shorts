// Headless Chrome on the GPU with a throw-away profile. Resolves when the page posts "DONE".
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { fileURLToPath } from 'node:url'; import { serve } from './server.mjs';
const BIN = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
export async function run(pageUrl, { timeout = 60000, quiet = false } = {}) {
  let done; const fin = new Promise(ok => done = ok); let ok = false;
  const { srv, port } = await serve(0, { onLog: m => { if (m.startsWith('DONE')) { ok = true; if (m.length > 4) console.log(m.slice(5)); done(); } else if (m.startsWith('FAIL')) { console.error(m); done(); } else if (!quiet) console.log(m); } });
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'lt-chrome-')); const c = spawn(BIN, ['--headless=new', '--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--mute-audio', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-frame-rate-limit', '--disable-gpu-vsync', '--js-flags=--max-old-space-size=4096', `--user-data-dir=${prof}`, '--window-size=1280,720', `http://127.0.0.1:${port}${pageUrl}`], { stdio: ['ignore', 'ignore', 'pipe'] });
  let err = ''; c.stderr.on('data', d => { err += d; if (err.length > 20000) err = err.slice(-20000); }); const tm = setTimeout(() => { console.error('TIMEOUT after', timeout, 'ms'); done(); }, timeout); c.on('exit', () => done()); await fin; clearTimeout(tm); c.kill('SIGKILL'); srv.close(); srv.closeAllConnections?.(); await new Promise(r => setTimeout(r, 150)); fs.rmSync(prof, { recursive: true, force: true, maxRetries: 5 }); if (!ok) process.exitCode = 1; return ok;
}
if (process.argv[1] === fileURLToPath(import.meta.url) && process.argv[2]) { await run(process.argv[2], { timeout: +(process.argv[3] || 60000) }); process.exit(process.exitCode || 0); }
