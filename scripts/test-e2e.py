"""Run the isolated full-stack OIDC browser suite. Requires built frontend and agentops_e2e DB."""

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from agentops.config import Settings

cfg = Settings(_env_file=ROOT / ".env")
url = os.environ.get(
    "E2E_DATABASE_URL", cfg.database_url.rsplit("/", 1)[0] + "/agentops_e2e"
)
if not url.endswith("/agentops_e2e"):
    raise SystemExit("E2E requires the separate agentops_e2e database")
for port in (8000, 3000):
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", port)) == 0:
            raise SystemExit(
                f"Port {port} is in use. Stop your local app before running isolated E2E."
            )
env = {
    **os.environ,
    "DATABASE_URL": url,
    "APP_ENV": "test",
    "APP_BASE_URL": "http://localhost:3000",
    "DEV_ALLOWED_EMAILS": "browser-test@gmail.com",
    "SESSION_SECRET": "test-only-browser-suite-session-secret-123456789",
    "MICROSOFT_CLIENT_ID": "",
    "MICROSOFT_CLIENT_SECRET": "",
    "GOOGLE_CLIENT_ID": "",
    "GOOGLE_CLIENT_SECRET": "",
    "AGENTOPS_E2E": "1",
    "EMAIL_DELIVERY_MODE": "disabled",
    "MODEL_CREDENTIAL_BINDINGS": "{}",
    "PLAYGROUND_ENABLED": "false",
    "RESEND_API_KEY": "",
    "RESEND_TEST_RECIPIENT": "",
    "BACKEND_URL": "http://127.0.0.1:8000",
}
subprocess.run(
    [sys.executable, "-m", "alembic", "upgrade", "head"],
    cwd=ROOT / "backend",
    env=env,
    check=True,
)
server = subprocess.Popen(
    [
        sys.executable,
        "-m",
        "uvicorn",
        "tests.e2e_server:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
        "--no-access-log",
    ],
    cwd=ROOT / "backend",
    env=env,
)
try:
    for _ in range(100):
        if server.poll() is not None:
            raise SystemExit("E2E backend failed to start")
        try:
            urllib.request.urlopen(
                "http://127.0.0.1:8000/api/health", timeout=1
            ).close()
            break
        except OSError:
            time.sleep(0.1)
    else:
        raise SystemExit("E2E backend startup timed out")
    raise SystemExit(
        subprocess.call(
            ["npm", "run", "test:e2e", "--", *sys.argv[1:]],
            cwd=ROOT / "frontend",
            env=env,
        )
    )
finally:
    server.terminate()
    try:
        server.wait(timeout=10)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait()
