#!/usr/bin/env python3
"""Tiny local receiver: lets JavaScript running in your logged-in browser POST text straight to disk.

    python3 recv.py INBOX_DIR [--origin https://whop.com] [--port 47811]

Then, in the page:
    await fetch('http://127.0.0.1:47811/forum.txt', {method: 'POST', body: txt})

Useful for text too large to pass through tool output, such as a long forum. Listens on this machine
only, and refuses requests from any origin but the one given. Stop it with Ctrl-C when done.
"""
import argparse
import http.server
import os
import re

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('inbox')
ap.add_argument('--origin', default='https://whop.com')
ap.add_argument('--port', type=int, default=47811)
a = ap.parse_args()
INBOX = os.path.abspath(a.inbox)
os.makedirs(INBOX, exist_ok=True)


class H(http.server.BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', a.origin)
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'content-type')
        self.send_header('Access-Control-Allow-Private-Network', 'true')

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        if self.headers.get('origin') != a.origin:
            self.send_error(403, 'wrong origin')
            return
        name = re.sub(r'[^A-Za-z0-9._-]', '_', self.path.strip('/')).lstrip('.')[:120] or 'unnamed'
        n = int(self.headers.get('content-length', 0))
        data = self.rfile.read(n)
        with open(os.path.join(INBOX, name), 'wb') as f:
            f.write(data)
        print(f'saved {name} ({n} bytes)', flush=True)
        self.send_response(200)
        self._cors()
        self.end_headers()
        self.wfile.write(b'ok')

    def log_message(self, *args):
        pass


print(f'listening on http://127.0.0.1:{a.port}/  origin {a.origin}  inbox {INBOX}', flush=True)
http.server.HTTPServer(('127.0.0.1', a.port), H).serve_forever()
