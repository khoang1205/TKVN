"""Khởi động máy chủ Wartune, portal PHP và CDN trên localhost."""

from __future__ import annotations

import argparse
import base64
import hashlib
import os
import platform
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import webbrowser
import zipfile
from contextlib import suppress
from pathlib import Path

from sqlalchemy.engine import make_url

from wartune_server.config import Settings

PROJECT = Path(__file__).resolve().parents[1]
TOOLS = PROJECT / ".wartune-tools"
PORTAL = PROJECT / "portal"
LOCAL = "127.0.0.1"
PHP_VERSION = "8.4.28"
PHP_ARCHIVE = f"php-{PHP_VERSION}-nts-Win32-vs17-x64.zip"
PHP_SHA256 = "c1f9280588b7b6ad7b518969022f0b0175f106fab9d0639ad0e4ce7cd47ac1ed"
RUFFLE_VERSION = "0.8.0"
RUFFLE_SHA512 = "zN3i1HFjSrH0VhdUlz0c5Fd2aVqYz4pgQ4UlmmeJ/GdCcIdgIl4uWOdPwG+LoU/4JuuNAnPecjtoLbgiSTRCCw=="
GAME_HOST = "s134-bmclas-sq.7road.net"
RESOURCE_HOST = "res134-bmclas-sq.7road.net"
FALLBACK_PORTS = {
    "portal": range(18090, 18100),
    "HTTP": range(18080, 18090),
    "game": range(15000, 15010),
    "WebSocket": range(15010, 15020),
}


def download(url: str, filename: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "WartuneLocalLauncher/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=35) as response, filename.open("wb") as output:
                shutil.copyfileobj(response, output)
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def install_runtime(name: str, url: str, digest: str, entry: str) -> Path:
    destination = TOOLS / name
    if (destination / entry).is_file():
        return destination
    print(f"Đang chuẩn bị {name}…", flush=True)
    TOOLS.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=TOOLS) as temp:
        archive = Path(temp) / "download"
        output = Path(temp) / "files"
        download(url, archive)
        with archive.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256" if entry == "php.exe" else "sha512")
        if entry == "php.exe":
            if actual.hexdigest() != digest:
                raise RuntimeError("Gói PHP không khớp mã SHA-256.")
            with zipfile.ZipFile(archive) as package:
                package.extractall(output)
        else:
            if base64.b64encode(actual.digest()).decode() != digest:
                raise RuntimeError("Gói Ruffle không khớp mã SHA-512.")
            with tarfile.open(archive, "r:gz") as package:
                package.extractall(output, filter="data")
            output /= "package"
        if not (output / entry).is_file():
            raise RuntimeError(f"Gói {name} thiếu {entry}.")
        try:
            output.rename(destination)
        except OSError:
            if not (destination / entry).is_file():
                raise
    return destination


def locate_assets() -> tuple[Path, Path]:
    custom = os.environ.get("WARTUNE_CDN_DIR")
    candidates: list[Path] = []
    if custom:
        candidates.append(Path(custom))
    else:
        for base in (PROJECT.parent, PROJECT, PROJECT.parent.parent):
            if base.exists():
                candidates.append(base)
                candidates.extend(sorted(base.glob("Wartune Reborn CDN*")))
                candidates.extend(sorted(p for p in base.iterdir() if p.is_dir() and "cdn" in p.name.lower()))
    seen: set[Path] = set()
    for folder in candidates:
        resolved = folder.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        game = resolved / GAME_HOST
        resources = resolved / RESOURCE_HOST
        files = [
            game / "client/Loading.swf",
            game / "client/config.xml",
            game / "xml/tempinfos.xml",
            resources / "ui/zh_cn/language.txt",
        ]
        if all(path.is_file() for path in files):
            return game, resources
    raise RuntimeError("Không tìm thấy thư mục CDN Wartune (chứa s134-bmclas-sq.7road.net và res134-bmclas-sq.7road.net). Hãy đặt thư mục CDN cạnh thư mục wartune-reborn-emulator.")


def probe_port(port: int) -> None:
    with socket.socket() as listener:
        if os.name == "nt":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind((LOCAL, port))
        listener.listen()


def select_ports(ports: dict[str, int], fixed: set[str], policy_port: int | None) -> dict[str, int]:
    if len(set(ports.values())) != len(ports):
        raise RuntimeError("Cổng portal, HTTP, game và WebSocket phải khác nhau.")
    for label, port in ports.items():
        if not 1 <= port <= 65535:
            raise RuntimeError(f"Cổng {label} phải nằm trong khoảng 1–65535.")

    selected = ports.copy()
    reserved = set(ports.values())
    if policy_port is not None:
        reserved.add(policy_port)
    for label, port in ports.items():
        try:
            probe_port(port)
        except OSError as error:
            if label in fixed:
                raise RuntimeError(f"Cổng {port} ({label}) đã được cấu hình nhưng không mở được.") from error
            for candidate in FALLBACK_PORTS[label]:
                if candidate in reserved:
                    continue
                try:
                    probe_port(candidate)
                except OSError:
                    continue
                selected[label] = candidate
                reserved.add(candidate)
                print(f"Cổng {port} ({label}) không mở được. Wartune sẽ dùng cổng {candidate}.", flush=True)
                break
            else:
                raise RuntimeError(f"Cổng {port} ({label}) và các cổng dự phòng đều không mở được.") from error
    return selected


def wait_ready(process: subprocess.Popen[bytes], url: str, expected: bytes, name: str, log_file: Path | None = None) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        if process.poll() is not None:
            detail = ""
            if log_file and log_file.is_file():
                tail = log_file.read_text("utf-8", errors="replace").strip().splitlines()[-8:]
                if tail:
                    detail = "\n" + "\n".join(tail)
            raise RuntimeError(f"{name} đã dừng với mã {process.returncode}.{detail}")
        try:
            with opener.open(url, timeout=1) as response:
                if response.read(32).strip() == expected:
                    return
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(0.25)
    raise RuntimeError(f"{name} chưa sẵn sàng sau 120 giây.")


def run(portal_port: int | None, open_browser: bool) -> int:
    game_assets, resources = locate_assets()
    settings = Settings()
    db = make_url(settings.database_url)
    if db.get_backend_name() != "sqlite" or not db.database or db.database == ":memory:" or db.query:
        raise RuntimeError("Portal cục bộ cần WARTUNE_DATABASE_URL trỏ tới một tệp SQLite.")
    game_port_fields = {"HTTP": "http_port", "game": "socket_port", "WebSocket": "websocket_port"}
    requested = {"portal": 8090 if portal_port is None else portal_port}
    requested.update({label: getattr(settings, field) for label, field in game_port_fields.items()})
    fixed = {label for label, field in game_port_fields.items() if field in settings.model_fields_set}
    if portal_port is not None:
        fixed.add("portal")
    ports = select_ports(requested, fixed, settings.policy_port)
    portal_port = ports["portal"]
    if platform.machine().lower() not in {"amd64", "x86_64", "arm64"}:
        raise RuntimeError("Gói PHP đi kèm cần Windows 64-bit.")

    php = install_runtime(
        f"php-{PHP_VERSION}", f"https://downloads.php.net/~windows/releases/archives/{PHP_ARCHIVE}",
        PHP_SHA256, "php.exe",
    )
    ruffle = install_runtime(
        f"ruffle-{RUFFLE_VERSION}", f"https://registry.npmjs.org/@ruffle-rs/ruffle/-/ruffle-{RUFFLE_VERSION}.tgz",
        RUFFLE_SHA512, "ruffle.js",
    )
    php_sessions = TOOLS / "portal-sessions"
    php_sessions.mkdir(exist_ok=True)
    log_dir = settings.log_dir.resolve()
    log_dir.mkdir(parents=True, exist_ok=True)
    origin = f"http://{LOCAL}:{portal_port}"
    admin_code = secrets.token_urlsafe(18)
    gm_secret = settings.gm_secret or secrets.token_urlsafe(32)
    env = dict(
        os.environ,
        WARTUNE_BIND_HOST=LOCAL,
        WARTUNE_GM_SECRET=gm_secret,
        WARTUNE_PUBLIC_HOST=LOCAL,
        WARTUNE_SITE_URL=origin + "/game/",
        **{f"WARTUNE_{field.upper()}": str(ports[label]) for label, field in game_port_fields.items()},
    )
    php_env = dict(env, WARTUNE_PORTAL_ORIGIN=origin, WARTUNE_PORTAL_DB=str(Path(db.database).resolve()),
                   WARTUNE_PORTAL_SERVER_ID=str(settings.server_id), WARTUNE_GAME_ASSETS=str(game_assets),
                   WARTUNE_RESOURCE_ASSETS=str(resources), WARTUNE_RUFFLE_ASSETS=str(ruffle),
                   WARTUNE_PORTAL_ADMIN_CODE=admin_code, WARTUNE_PORTAL_GAME_HTTP_PORT=str(ports["HTTP"]))
    # Local translation overlay. Keep the original CDN intact for fallback.
    overlay = PROJECT.parent / "vi-review" / "cdn"
    if os.environ.get("WARTUNE_VI_OVERLAY", "1") != "0" and all(
        path.is_file() for path in (overlay / GAME_HOST / "xml/tempinfos.xml",
                                   overlay / RESOURCE_HOST / "ui/zh_cn/size.xml",
                                   overlay / GAME_HOST / "client/resouececheck.sq")
    ):
        php_env["WARTUNE_LOCAL_TRANSLATIONS"] = str(overlay)
    else:
        php_env.pop("WARTUNE_LOCAL_TRANSLATIONS", None)
    game_args = [sys.executable, "-c", "from wartune_server.cli import main; main()", "run"]
    php_args = [
        str(php / "php.exe"), "-n", "-d", f"extension_dir={php / 'ext'}",
        "-d", "extension=pdo_sqlite", "-d", f"session.save_path={php_sessions}",
        "-d", "display_errors=0", "-d", "log_errors=1",
        "-S", f"{LOCAL}:{portal_port}", "-t", str(PORTAL / "public"), str(PORTAL / "router.php"),
    ]

    processes: list[subprocess.Popen[bytes]] = []
    interrupted = False
    try:
        print("Đang khởi động máy chủ Wartune Reborn…", flush=True)
        game = subprocess.Popen(game_args, cwd=PROJECT, env=env)
        processes.append(game)
        wait_ready(game, f"http://{LOCAL}:{ports['HTTP']}/flashversionservlet", b"true", "Máy chủ")
        with (log_dir / "portal.log").open("ab", buffering=0) as portal_log:
            portal = subprocess.Popen(php_args, cwd=PROJECT, env=php_env, stdout=portal_log, stderr=portal_log)
            processes.append(portal)
        wait_ready(portal, origin + "/health", b"ok", "Portal PHP", log_dir / "portal.log")
        print(f"Portal đã sẵn sàng tại {origin}/", flush=True)
        print(f"Trang GM {origin}/admin — Mã GM {admin_code}", flush=True)
        if open_browser:
            webbrowser.open(origin + "/")
        while all(process.poll() is None for process in processes):
            time.sleep(0.4)
        raise RuntimeError(f"Một tiến trình đã dừng. Xem nhật ký trong {log_dir}.")
    except KeyboardInterrupt:
        interrupted = True
        return 0
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                if interrupted:
                    with suppress(subprocess.TimeoutExpired):
                        process.wait(timeout=4)
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="Chạy cả bộ và không tự mở trình duyệt.")
    parser.add_argument("--server-only", action="store_true", help="Chỉ chạy máy chủ Python.")
    parser.add_argument("--portal-port", type=int, default=os.environ.get("WARTUNE_PORTAL_PORT"))
    args = parser.parse_args()
    os.chdir(PROJECT)
    if args.server_only:
        from wartune_server.cli import main as server_main

        server_main(["run"])
        return 0
    try:
        return run(args.portal_port, not args.no_browser)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Lỗi khởi động: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
