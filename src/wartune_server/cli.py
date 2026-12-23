"""Linha de comando: ``wartune-server run | db init | character novice <id> <valor> | templates import|export|update``.

Contas e tickets são do portal (PHP).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import signal
import sys
import zlib
from pathlib import Path
from xml.etree import ElementTree

import aiohttp
import structlog

from .app import GameServerApp, build_services
from .config import Settings
from .domain.errors import DomainError
from .game.localization import localize_text
from .logging_setup import setup_logging
from .persistence.database import Database
from .templates import store as template_store
from .templates.repository import GameTemplates


async def _run(settings: Settings) -> None:
    services = await build_services(settings)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):  # Windows: Ctrl+C vira KeyboardInterrupt
            loop.add_signal_handler(sig, stop.set)
    await GameServerApp(settings, services).serve(stop)


async def _db_init(settings: Settings) -> None:
    services = await build_services(settings)
    try:
        if not await template_store.has_templates(services.database.engine):
            await _import(services.database, settings.templates_file.read_bytes(), str(settings.templates_file))
    finally:
        await services.database.dispose()
    print("Cơ sở dữ liệu đã sẵn sàng.")


async def _import(database: Database, data: bytes, source: str) -> None:
    result = await template_store.import_xml(database.engine, data, source)
    print(f"Dữ liệu mẫu từ {source}: {result.categories} nhóm, {result.nodes} mục (SHA256 {result.sha256[:12]})")


async def _import_templates(settings: Settings, path: Path | None) -> None:
    path = path or settings.templates_file
    database = Database(settings.database_url)
    try:
        await database.migrate()
        await _import(database, path.read_bytes(), str(path))
    except (ElementTree.ParseError, zlib.error, ValueError) as exc:
        raise SystemExit(f"Lỗi đọc {path}: {exc}. Dữ liệu mẫu trong cơ sở dữ liệu được giữ nguyên.") from exc
    finally:
        await database.dispose()
    print("Hãy khởi động lại máy chủ.")


async def _export_templates(settings: Settings, out: Path) -> None:
    database = Database(settings.database_url)
    try:
        await database.migrate()
        if not await template_store.has_templates(database.engine):
            raise SystemExit("Cơ sở dữ liệu chưa có dữ liệu mẫu. Hãy chạy `templates import` trước.")
        data = await template_store.export_xml(database.engine)
        await asyncio.to_thread(_write, out, data)
    finally:
        await database.dispose()
    print(f"Đã xuất dữ liệu mẫu ra {out}.")


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


async def _db_revision(settings: Settings, message: str) -> None:
    database = Database(settings.database_url)
    try:
        await database.migrate()
        await database.new_revision(message)
    finally:
        await database.dispose()


async def _set_novice(settings: Settings, character_id: int, value: int) -> None:
    services = await build_services(settings)
    try:
        await services.characters.set_novice_process(character_id, value)
    finally:
        await services.database.dispose()
    print(f"Nhân vật {character_id}: tiến độ hướng dẫn (noviceProcess) = {value}")


async def _update_templates(settings: Settings, url: str | None) -> None:
    url = url or settings.templates_url
    if not url:
        raise SystemExit("Hãy nhập URL hoặc đặt WARTUNE_TEMPLATES_URL.")
    try:
        templates = await GameTemplates.download(url, settings.templates_file)
    except (aiohttp.ClientError, TimeoutError, ElementTree.ParseError, zlib.error) as exc:
        raise SystemExit(f"Lỗi tải từ {url}: {exc or type(exc).__name__}. Tệp cục bộ được giữ nguyên.") from exc
    print(f"Đã cập nhật {settings.templates_file} ({len(templates.categories)} nhóm dữ liệu).")
    await _import_templates(settings, settings.templates_file)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="wartune-server", description="Quản lý máy chủ Wartune Reborn.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", help="Khởi động máy chủ")
    db = sub.add_parser("db", help="Cơ sở dữ liệu").add_subparsers(dest="db_cmd", required=True)
    db.add_parser("init", help="Tạo cơ sở dữ liệu hoặc áp dụng các bản cập nhật còn thiếu")
    revision = db.add_parser("revision", help="Tạo bản cập nhật theo các thay đổi trong schema.py")
    revision.add_argument("mensagem", metavar="mô_tả")
    char = sub.add_parser("character", help="Nhân vật").add_subparsers(dest="char_cmd", required=True)
    novice = char.add_parser("novice", help="Đặt tiến độ hướng dẫn (0 để làm lại từ đầu)")
    novice.add_argument("id", type=int)
    novice.add_argument("valor", metavar="tiến_độ", type=int)
    tpl = sub.add_parser("templates", help="Dữ liệu mẫu tempinfos.xml").add_subparsers(dest="tpl_cmd", required=True)
    update = tpl.add_parser("update", help="Tải tempinfos.xml từ CDN và nhập vào cơ sở dữ liệu")
    update.add_argument("url", nargs="?", help="Mặc định dùng WARTUNE_TEMPLATES_URL")
    imp = tpl.add_parser("import", help="Thay toàn bộ dữ liệu mẫu trong cơ sở dữ liệu bằng một tệp tempinfos.xml")
    imp.add_argument("arquivo", metavar="tệp", nargs="?", type=Path, help="Mặc định dùng WARTUNE_TEMPLATES_FILE")
    exp = tpl.add_parser("export", help="Xuất dữ liệu mẫu ra tempinfos.xml nén zlib")
    exp.add_argument("saida", metavar="tệp_đích", type=Path)
    args = parser.parse_args(argv)

    settings = Settings()
    setup_logging(settings.log_dir, settings.log_level, settings.log_packets)
    try:
        if args.cmd == "run":
            asyncio.run(_run(settings))
        elif args.cmd == "db" and args.db_cmd == "revision":
            asyncio.run(_db_revision(settings, args.mensagem))
        elif args.cmd == "db":
            asyncio.run(_db_init(settings))
        elif args.cmd == "character":
            asyncio.run(_set_novice(settings, args.id, args.valor))
        elif args.cmd == "templates" and args.tpl_cmd == "import":
            asyncio.run(_import_templates(settings, args.arquivo))
        elif args.cmd == "templates" and args.tpl_cmd == "export":
            asyncio.run(_export_templates(settings, args.saida))
        elif args.cmd == "templates":
            asyncio.run(_update_templates(settings, args.url))
    except KeyboardInterrupt:
        structlog.get_logger(__name__).info("Đã dừng máy chủ")
    except FileNotFoundError as exc:
        if not exc.filename or Path(exc.filename).resolve() != settings.templates_file.resolve():
            raise
        print(
            f"Thiếu dữ liệu mẫu: {settings.templates_file}. "
            "Đặt tệp tempinfos.xml tại đây hoặc khai báo WARTUNE_TEMPLATES_URL trong .env.",
            file=sys.stderr,
        )
        sys.exit(1)
    except DomainError as exc:
        print(f"Lỗi: {localize_text(str(exc), settings.language)}", file=sys.stderr)
        sys.exit(1)
