// rea-proxy-shim.js — local loopback forward proxy for REA/Chrome in this sandbox.
//
// Why: Chrome on Linux ignores proxy credentials from env vars
// (Chromium bug 16709) and the sandbox egress proxy requires auth, so a
// stock Chrome gets net::ERR_TUNNEL_CONNECTION_FAILED for every page.
// This shim listens on 127.0.0.1:18080 with NO auth of its own and adds
// Proxy-Authorization (read from the live env at startup, never logged
// or hardcoded) when forwarding to the runtime egress proxy.
// Bind is loopback-only. Start: node rea-proxy-shim.js
// Use: chrome --proxy-server="http://127.0.0.1:18080"
const http = require('http');
const net = require('net');

const upstream = new URL(process.env.https_proxy || process.env.HTTPS_PROXY || '');
if (!upstream.hostname) { console.error('no https_proxy in env'); process.exit(1); }
const auth = 'Basic ' + Buffer.from(decodeURIComponent(upstream.username) + ':' + decodeURIComponent(upstream.password)).toString('base64');
const UP_HOST = upstream.hostname, UP_PORT = Number(upstream.port) || 3128;

const server = http.createServer((req, res) => {
  // Plain-HTTP forward: req.url is an absolute URI when using a proxy.
  // Drop the client's Host header: Node requires it to match the proxy
  // authority, and the upstream proxy routes off the absolute URI.
  const headers = { ...req.headers };
  delete headers.host;
  headers['proxy-authorization'] = auth;
  headers.connection = 'close';
  let fwd;
  try {
    fwd = http.request({ host: UP_HOST, port: UP_PORT, method: req.method, path: req.url, headers });
  } catch (e) { res.writeHead(502); res.end('proxy error'); return; }
  fwd.on('error', (e) => { try { res.writeHead(502); res.end('proxy error: ' + e.code); } catch {} });
  fwd.on('response', (upRes) => { res.writeHead(upRes.statusCode, upRes.headers); upRes.pipe(res); });
  req.pipe(fwd);
});
server.on('clientError', (err, sock) => { try { sock.end('HTTP/1.1 400 Bad Request\r\n\r\n'); } catch {} });

server.on('connect', (req, cltSocket, head) => {
  // HTTPS tunnel: CONNECT host:443 -> upstream, then pipe raw sockets.
  const upstreamSock = net.connect(UP_PORT, UP_HOST, () => {
    upstreamSock.write(
      `CONNECT ${req.url} HTTP/1.1\r\nHost: ${req.url}\r\nProxy-Authorization: ${auth}\r\n\r\n`);
  });
  let established = false;
  upstreamSock.once('data', (chunk) => {
    const line = chunk.toString().split('\r\n')[0];
    if (!/^HTTP\/1\.[01] 200/.test(line)) {
      cltSocket.end(`HTTP/1.1 502 Bad Gateway\r\n\r\n`);
      upstreamSock.destroy();
      return;
    }
    established = true;
    cltSocket.write('HTTP/1.1 200 Connection Established\r\n\r\n');
    if (head && head.length) upstreamSock.write(head);
    upstreamSock.pipe(cltSocket); cltSocket.pipe(upstreamSock);
  });
  upstreamSock.on('error', () => { if (!established) cltSocket.end('HTTP/1.1 502 Bad Gateway\r\n\r\n'); });
  cltSocket.on('error', () => upstreamSock.destroy());
});

server.listen(18080, '127.0.0.1', () => console.log('rea-proxy-shim listening on 127.0.0.1:18080'));
