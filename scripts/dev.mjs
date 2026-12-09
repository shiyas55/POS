import { spawn, execSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import readline from 'node:readline';
import path from 'node:path';

const root = process.cwd();
const data = process.env.POS_DATA_DIR || path.join(root, '.dev-data');
const uiPort = Number(process.env.POS_UI_PORT || 1420);
const apiPort = Number(process.env.POS_API_PORT || 1421);

const env = { ...process.env };
if (process.platform === 'darwin' && !env.SDKROOT) {
  const cltSdk = '/Library/Developer/CommandLineTools/SDKs/MacOSX.sdk';
  if (fs.existsSync(cltSdk)) {
    env.SDKROOT = fs.realpathSync(cltSdk);
  } else {
    try {
      env.SDKROOT = execSync('xcrun --show-sdk-path', { encoding: 'utf8' }).trim();
    } catch {
      // Fall back to default toolchain environment
    }
  }
}

const build = spawn(
  'cargo',
  ['build', '--manifest-path', 'src-tauri/Cargo.toml', '--bin', 'pos-bridge'],
  { stdio: 'inherit', env }
);

build.on('exit', (code) => {
  if (code) process.exit(code);
  start();
});

function start() {
  const bridge = spawn(
    path.join(
      root,
      'src-tauri/target/debug/pos-bridge' + (process.platform === 'win32' ? '.exe' : '')
    ),
    [data],
    { stdio: ['pipe', 'pipe', 'inherit'] }
  );

  const pending = [];
  readline.createInterface({ input: bridge.stdout }).on('line', (line) => {
    const response = pending.shift();
    if (response) {
      response.writeHead(200, { 'Content-Type': 'application/json' });
      response.end(line);
    }
  });

  const allowedOrigins = new Set([
    `http://127.0.0.1:${uiPort}`,
    `http://localhost:${uiPort}`,
  ]);

  const server = http.createServer((req, res) => {
    if (req.url !== '/api/command' || req.method !== 'POST') {
      res.writeHead(404);
      res.end();
      return;
    }
    const origin = req.headers.origin;
    if (origin && !allowedOrigins.has(origin)) {
      res.writeHead(403);
      res.end();
      return;
    }
    if (!req.headers['content-type']?.startsWith('application/json')) {
      res.writeHead(415);
      res.end();
      return;
    }
    let body = '';
    let size = 0;
    req.on('data', (chunk) => {
      size += chunk.length;
      if (size > 5_000_000) {
        req.destroy();
        return;
      }
      body += chunk;
    });
    req.on('end', () => {
      try {
        const message = JSON.parse(body);
        pending.push(res);
        bridge.stdin.write(JSON.stringify(message) + '\n');
      } catch {
        res.writeHead(400);
        res.end();
      }
    });
  });

  server.listen(apiPort, '127.0.0.1', () =>
    console.log(`Local Rust backend ready on 127.0.0.1:${apiPort}`)
  );

  const vite = spawn(
    process.platform === 'win32' ? 'npm.cmd' : 'npm',
    ['run', 'dev:ui', '--', '--port', String(uiPort)],
    { stdio: 'inherit', env }
  );

  let closing = false;
  const close = () => {
    if (closing) return;
    closing = true;
    server.close();
    bridge.kill();
    vite.kill();
    process.exit();
  };

  process.on('SIGINT', close);
  process.on('SIGTERM', close);
  bridge.on('exit', close);
  vite.on('exit', close);
}
