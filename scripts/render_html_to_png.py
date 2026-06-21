#!/usr/bin/env python3
"""Render converted HTML receipts to full-height PNG screenshots with Chrome."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT_DIR = PROJECT_ROOT / "intermediate_files" / "htmls_from_emls"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "intermediate_files" / "png_from_emls"
DEFAULT_CHROME_PATHS = (
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
)


@dataclass
class ChromeTarget:
    process: subprocess.Popen[bytes]
    websocket_url: str


class DevToolsClient:
    def __init__(self, websocket_url: str) -> None:
        parsed = urlparse(websocket_url)
        if parsed.hostname is None or parsed.port is None:
            raise RuntimeError(f"Invalid Chrome DevTools websocket URL: {websocket_url}")
        self._socket = socket.create_connection((parsed.hostname, parsed.port), timeout=10)
        self._next_id = 1
        self._handshake(parsed.path)

    def close(self) -> None:
        self._socket.close()

    def send(self, method: str, params: dict[str, object] | None = None) -> dict[str, object]:
        message_id = self._next_id
        self._next_id += 1
        payload: dict[str, object] = {"id": message_id, "method": method}
        if params is not None:
            payload["params"] = params
        self._send_json(payload)

        while True:
            message = self._recv_json()
            if message.get("id") == message_id:
                if "error" in message:
                    raise RuntimeError(f"Chrome DevTools error for {method}: {message['error']}")
                result = message.get("result", {})
                if not isinstance(result, dict):
                    raise RuntimeError(f"Unexpected Chrome DevTools result for {method}: {result!r}")
                return result

    def wait_for_event(self, method: str, timeout_seconds: int) -> None:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            message = self._recv_json(deadline - time.monotonic())
            if message.get("method") == method:
                return
        raise TimeoutError(f"Timed out waiting for Chrome event: {method}")

    def _handshake(self, path: str) -> None:
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {path} HTTP/1.1\r\n"
            "Host: 127.0.0.1\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        self._socket.sendall(request.encode("ascii"))
        response = b""
        while b"\r\n\r\n" not in response:
            response += self._socket.recv(4096)

        accept = base64.b64encode(
            hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
        ).decode("ascii")
        if b" 101 " not in response or f"Sec-WebSocket-Accept: {accept}".encode("ascii") not in response:
            raise RuntimeError("Chrome DevTools websocket handshake failed")

    def _send_json(self, payload: dict[str, object]) -> None:
        data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        header = bytearray([0x81])
        if len(data) < 126:
            header.append(0x80 | len(data))
        elif len(data) < 65536:
            header.extend([0x80 | 126, len(data) >> 8, len(data) & 0xFF])
        else:
            header.append(0x80 | 127)
            header.extend(len(data).to_bytes(8, "big"))

        mask = os.urandom(4)
        masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(data))
        self._socket.sendall(bytes(header) + mask + masked)

    def _recv_json(self, timeout_seconds: float | None = None) -> dict[str, object]:
        self._socket.settimeout(timeout_seconds)
        while True:
            first = self._read_exact(2)
            opcode = first[0] & 0x0F
            masked = bool(first[1] & 0x80)
            length = first[1] & 0x7F
            if length == 126:
                length = int.from_bytes(self._read_exact(2), "big")
            elif length == 127:
                length = int.from_bytes(self._read_exact(8), "big")

            mask = self._read_exact(4) if masked else b""
            payload = self._read_exact(length)
            if masked:
                payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))

            if opcode == 0x8:
                raise RuntimeError("Chrome DevTools websocket closed")
            if opcode == 0x1:
                message = json.loads(payload.decode("utf-8"))
                if not isinstance(message, dict):
                    raise RuntimeError(f"Unexpected Chrome DevTools message: {message!r}")
                return message

    def _read_exact(self, byte_count: int) -> bytes:
        chunks: list[bytes] = []
        remaining = byte_count
        while remaining:
            chunk = self._socket.recv(remaining)
            if not chunk:
                raise RuntimeError("Chrome DevTools websocket disconnected")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)


def find_chrome(explicit_path: Path | None = None) -> Path:
    if explicit_path is not None:
        chrome_path = explicit_path.expanduser().resolve()
        if chrome_path.is_file():
            return chrome_path
        raise SystemExit(f"Chrome executable does not exist: {chrome_path}")

    for path in DEFAULT_CHROME_PATHS:
        if path.is_file():
            return path

    for command in ("google-chrome", "chrome", "chromium", "chromium-browser"):
        resolved = shutil.which(command)
        if resolved:
            return Path(resolved)

    raise SystemExit(
        "Could not find Chrome or Chromium. Pass --chrome-path with the browser executable."
    )


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def start_chrome(chrome_path: Path, profile_dir: str, timeout_seconds: int) -> ChromeTarget:
    port = free_port()
    command = [
        str(chrome_path),
        "--headless=new",
        "--disable-gpu",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-crash-reporter",
        "--disable-extensions",
        "--disable-features=Translate,OptimizationHints,MediaRouter",
        "--hide-scrollbars",
        "--no-first-run",
        "--no-default-browser-check",
        "--no-service-autorun",
        "--password-store=basic",
        "--use-mock-keychain",
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir}",
        "about:blank",
    ]
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + timeout_seconds
    targets_url = f"http://127.0.0.1:{port}/json/list"

    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise subprocess.CalledProcessError(process.returncode, command)
        try:
            with urllib.request.urlopen(targets_url, timeout=1) as response:
                targets = json.loads(response.read().decode("utf-8"))
                for target in targets:
                    if target.get("type") == "page" and "webSocketDebuggerUrl" in target:
                        return ChromeTarget(process, target["webSocketDebuggerUrl"])
        except OSError:
            pass
        time.sleep(0.2)

    stop_process(process)
    raise subprocess.TimeoutExpired(command, timeout_seconds)


def stop_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return

    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def evaluate_number(client: DevToolsClient, expression: str) -> int:
    result = client.send(
        "Runtime.evaluate",
        {
            "expression": expression,
            "returnByValue": True,
        },
    )
    remote_value = result.get("result", {})
    value = remote_value.get("value") if isinstance(remote_value, dict) else None
    if not isinstance(value, (int, float)):
        raise RuntimeError(f"Chrome returned a non-numeric value for {expression!r}: {value!r}")
    return max(1, int(value))


def render_html_file(
    chrome_path: Path,
    html_path: Path,
    output_path: Path,
    width: int | None,
    timeout_seconds: int,
) -> tuple[int, int]:
    with tempfile.TemporaryDirectory(prefix="html-render-chrome-") as profile_dir:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.unlink(missing_ok=True)
        target = start_chrome(chrome_path, profile_dir, timeout_seconds)
        client = DevToolsClient(target.websocket_url)
        try:
            client.send("Page.enable")
            client.send("Runtime.enable")
            if width is not None:
                client.send(
                    "Emulation.setDeviceMetricsOverride",
                    {
                        "width": width,
                        "height": 600,
                        "deviceScaleFactor": 1,
                        "mobile": False,
                    },
                )

            client.send("Page.navigate", {"url": html_path.resolve().as_uri()})
            client.wait_for_event("Page.loadEventFired", timeout_seconds)
            time.sleep(0.5)

            viewport_width = width or evaluate_number(client, "window.innerWidth")
            viewport_height = evaluate_number(
                client,
                """
                Math.ceil(Math.max(
                    document.body.scrollHeight,
                    document.body.offsetHeight,
                    document.documentElement.clientHeight,
                    document.documentElement.scrollHeight,
                    document.documentElement.offsetHeight
                ))
                """,
            )
            client.send(
                "Emulation.setDeviceMetricsOverride",
                {
                    "width": viewport_width,
                    "height": viewport_height,
                    "deviceScaleFactor": 1,
                    "mobile": False,
                },
            )
            screenshot = client.send(
                "Page.captureScreenshot",
                {
                    "format": "png",
                    "fromSurface": True,
                    "captureBeyondViewport": True,
                },
            )
            image_data = screenshot.get("data")
            if not isinstance(image_data, str):
                raise RuntimeError("Chrome did not return screenshot data")
            output_path.write_bytes(base64.b64decode(image_data))
            return viewport_width, viewport_height
        finally:
            client.close()
            stop_process(target.process)


def render_all(
    input_dir: Path,
    output_dir: Path,
    chrome_path: Path,
    width: int | None,
    timeout_seconds: int,
) -> list[tuple[Path, int, int]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rendered: list[tuple[Path, int, int]] = []

    for html_path in sorted(input_dir.glob("*.html")):
        output_path = output_dir / f"{html_path.stem}.png"
        viewport_width, viewport_height = render_html_file(
            chrome_path=chrome_path,
            html_path=html_path,
            output_path=output_path,
            width=width,
            timeout_seconds=timeout_seconds,
        )
        rendered.append((output_path, viewport_width, viewport_height))

    return rendered


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render converted HTML receipt files to auto-height PNG screenshots."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=DEFAULT_INPUT_DIR,
        help=f"Directory containing .html files. Default: {DEFAULT_INPUT_DIR}",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Directory for rendered .png files. Default: {DEFAULT_OUTPUT_DIR}",
    )
    parser.add_argument(
        "--chrome-path",
        type=Path,
        help="Path to a Chrome or Chromium executable.",
    )
    parser.add_argument(
        "--width",
        type=int,
        help="Screenshot viewport width in pixels. Default: Chrome's headless PNG width.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Per-file render timeout in seconds. Default: 30",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_dir = args.input_dir.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()

    if not input_dir.is_dir():
        raise SystemExit(f"Input directory does not exist: {input_dir}")

    chrome_path = find_chrome(args.chrome_path)
    rendered = render_all(
        input_dir=input_dir,
        output_dir=output_dir,
        chrome_path=chrome_path,
        width=args.width,
        timeout_seconds=args.timeout,
    )

    print(f"Rendered {len(rendered)} HTML file(s) to {output_dir}")
    for path, width, height in rendered:
        print(f"  {path.name} ({width}x{height})")

    return 0 if rendered else 1


if __name__ == "__main__":
    raise SystemExit(main())
