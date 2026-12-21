"""Starts a local Ollama server with the API, so AI suggestions work without a separate step.

If Ollama is already running, it is used and left alone. Otherwise `ollama serve` is started as a
child process and stopped again when the API shuts down. Nothing is downloaded: if the model is
missing, a warning says which `ollama pull` to run, and suggestions fall back to the library.

Set SOLACE_OLLAMA_AUTOSTART=off to manage Ollama yourself. Autostart only applies when
SOLACE_OLLAMA_URL points at this machine.
"""

import logging
import os
import shutil
import subprocess
import threading
import time
from urllib.parse import urlparse

from personalize import http_get

log = logging.getLogger("solace.ollama")

AUTOSTART = os.environ.get("SOLACE_OLLAMA_AUTOSTART", "on").lower() != "off"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
# GUI apps and services often get a minimal PATH that leaves out Homebrew, so look there too.
KNOWN_PATHS = ("/opt/homebrew/bin/ollama", "/usr/local/bin/ollama",
               "/Applications/Ollama.app/Contents/Resources/ollama")
READY_TIMEOUT = 30
STOP_TIMEOUT = 10


def find_ollama():
    return shutil.which("ollama") or next(
        (path for path in KNOWN_PATHS if os.access(path, os.X_OK)), None)


class OllamaServer:
    def __init__(self, url, model, get=http_get):
        self.url = url.rstrip("/")
        self.model = model
        self.get = get
        self.process = None

    def tags(self):
        try:
            return self.get(f"{self.url}/api/tags", 2)
        except Exception:
            return None

    def start(self):
        parsed = urlparse(self.url)
        if not AUTOSTART or parsed.hostname not in LOCAL_HOSTS:
            return
        if self.tags() is not None:
            log.info("Ollama is already running at %s.", self.url)
            self.check_model()
            return
        binary = find_ollama()
        if binary is None:
            log.warning("Ollama isn't installed, so AI suggestions will use the library. "
                        "Install it from https://ollama.com to turn them on.")
            return

        env = dict(os.environ, OLLAMA_HOST=parsed.netloc)
        self.process = subprocess.Popen([binary, "serve"], env=env, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                        start_new_session=True)
        log.info("Started Ollama (%s serve, pid %d).", binary, self.process.pid)
        threading.Thread(target=self.wait_until_ready, daemon=True).start()

    def wait_until_ready(self):
        deadline = time.monotonic() + READY_TIMEOUT
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                log.warning("Ollama exited straight away (code %s); AI suggestions will use "
                            "the library.", self.process.returncode)
                return
            if self.tags() is not None:
                log.info("Ollama is ready.")
                self.check_model()
                return
            time.sleep(0.5)
        log.warning("Ollama didn't respond within %d seconds.", READY_TIMEOUT)

    def check_model(self):
        names = {m.get("name") for m in (self.tags() or {}).get("models", [])}
        if self.model not in names and f"{self.model}:latest" not in names:
            log.warning("Ollama doesn't have %s yet, so AI suggestions will use the library. "
                        "Run: ollama pull %s", self.model, self.model)

    def stop(self):
        if self.process is None or self.process.poll() is not None:
            return
        self.process.terminate()
        try:
            self.process.wait(STOP_TIMEOUT)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        log.info("Stopped Ollama.")
