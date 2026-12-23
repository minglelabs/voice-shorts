// Static server + frame sink. Frames arrive as raw RGBA and go straight into ffmpeg.
import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import { spawn } from 'node:child_process'; import { fileURLToPath } from 'node:url';
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..'); const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.bin': 'application/octet-stream', '.png': 'image/png', '.jpg': 'image/jpeg', '.wav': 'audio/wav', '.glb': 'model/gltf-binary', '.mp4': 'video/mp4', '.css': 'text/css' };
export function serve(port = 0, { onLog = console.log } = {}) {
  const jobs = new Map();
  const srv = http.createServer((q, r) => {
    const u = new URL(q.url, 'http://x'); const body = () => new Promise(ok => { const c = []; q.on('data', d => c.push(d)); q.on('end', () => ok(Buffer.concat(c))); });
    if (q.method === 'POST') return body().then(b => {
      if (u.pathname === '/log') { onLog(b.toString()); return r.end('ok'); }
      if (u.pathname === '/png') { const f = path.join(ROOT, 'out', path.normalize(u.searchParams.get('f')).replace(/^(\.\.[/\\])+/, '')); fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f, b); return r.end('ok'); }
      if (u.pathname === '/open') { const { id, w, h, fps, out } = JSON.parse(b); const f = path.join(ROOT, 'out', out); fs.mkdirSync(path.dirname(f), { recursive: true }); const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', `${w}x${h}`, '-r', String(fps), '-i', '-', '-vf', 'vflip', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '11', '-pix_fmt', 'yuv420p', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', f]); ff.stderr.on('data', d => onLog('ffmpeg ' + d)); jobs.set(id, ff); return r.end('ok'); }
      if (u.pathname === '/frame') { const ff = jobs.get(u.searchParams.get('id')); if (!ff.stdin.write(b)) return ff.stdin.once('drain', () => r.end('ok')); return r.end('ok'); }
      if (u.pathname === '/close') { const id = u.searchParams.get('id'), ff = jobs.get(id); ff.on('close', () => { jobs.delete(id); r.end('ok'); }); ff.stdin.end(); return; }
      r.statusCode = 404; r.end();
    });
    let p = decodeURIComponent(u.pathname); if (p === '/') p = '/index.html'; const f = path.join(ROOT, path.normalize(p)); if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.statusCode = 404; return r.end('no'); } r.setHeader('content-type', MIME[path.extname(f)] || 'application/octet-stream'); r.setHeader('cache-control', 'no-store'); fs.createReadStream(f).pipe(r);
  });
  return new Promise(ok => srv.listen(port, '127.0.0.1', () => ok({ srv, port: srv.address().port })));
}
if (process.argv[1] === fileURLToPath(import.meta.url)) { const { port } = await serve(+(process.env.PORT || 8123)); console.log(`LOOSE THREAD viewer: http://127.0.0.1:${port}/`); }
