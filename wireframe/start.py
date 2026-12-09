"""Serve only the local wireframe; no dependencies or backend services."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8080)
    parser.add_argument('--mode', choices=['demo', 'normal'], default=None,
                        help='Choose starting dataset; otherwise resume last selected mode.')
    parser.add_argument('--open', action='store_true', help='Open the browser automatically.')
    args = parser.parse_args()
    if not 0 < args.port < 65536:
        parser.error('--port must be between 1 and 65535')
    handler = partial(Handler, directory=str(Path(__file__).resolve().parent))
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), handler)
    except OSError as error:
        parser.exit(1, f'Cannot start on port {args.port}: {error}\nTry --port 8081.\n')
    url = f'http://127.0.0.1:{args.port}/index.html'
    if args.mode:
        url += f'?mode={args.mode}'
    url += '#signin'
    print(f'AgentOps wireframe: {url}', flush=True)
    print('Local simulations only. Press Ctrl+C to stop.', flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
