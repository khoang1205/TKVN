"""Configuração (variáveis de ambiente ``WARTUNE_*`` ou arquivo ``.env``)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WARTUNE_", env_file=".env", extra="ignore")

    # Banco: sqlite+aiosqlite:///data/wartune.db | mysql+asyncmy://u:p@host/db | postgresql+asyncpg://u:p@host/db
    database_url: str = "sqlite+aiosqlite:///data/wartune.db"
    database_echo: bool = False

    # Este processo atende UM servidor de jogo (linha em game_servers). Vários processos
    # podem compartilhar o mesmo banco, um por servidor (S1, S2...).
    server_id: int = 1
    server_name: str = "S1 - Local"
    language: Literal["en", "vi"] = "en"
    site: str = "local_0001"

    bind_host: str = "0.0.0.0"
    public_host: str = "127.0.0.1"  # host que o cliente usa (vai para o config.xml)
    http_port: int = 8080
    socket_port: int = 5000
    websocket_port: int = 5001  # ponte para o Ruffle (socketProxy)
    policy_port: int | None = 843  # None desliga o servidor de policy dedicado

    templates_file: Path = Path("data/templates/tempinfos.xml")
    # Fuso do jogo: horários dos chefes do mundo, relógio dos chefes do mapa e createDate. Vai para
    # game_servers e o portal mostra na lista de servidores. Nome IANA (com horário de verão) ou deslocamento
    # fixo ("+03:00"). O oficial inglês segue o Pacífico (internet)
    # https://wartunereborn.wan.com/article/read?aid=8721.html e a captura inglesa (#72: fim às 23:59:59 do Pacífico).
    game_timezone: str = "UTC"
    # URL do tempinfos.xml na CDN (TEMPLATE_PATH + tempinfos.xml), para ``templates update``
    templates_url: str | None = None
    rsa_key_file: Path = Path("data/rsa_private.pem")
    # atividades do operador (SumActive 4475): ver docs/eventos.md; arquivo ausente = nenhuma
    events_file: Path = Path("data/events.json")

    # true pula o tutorial: o noviceProcess salvo nunca fica abaixo de 19000 (cena do castelo)
    skip_tutorial: bool = False
    exp_rate: int = 1
    # 0 = limite oficial de cada masmorra; > 0 = mínimo de entradas diárias nas masmorras/torres (ex.: 100)
    dungeon_daily_limit: int = 0
    # Modo offline / 1–2 jogadores: libera horários de eventos (World Boss, Battleground, Tanques, PvP, Guerra, Quiz)
    always_open_events: bool = False
    # Modo solo/duo: emparelha bots na Arena em Grupo/Cruzado, permite Tanques/Guerra/Altar/Fazenda com 1–2 jogadores
    offline_solo: bool = False
    # % da vida do Chefe do Mundo (100 = oficial 2M; ex.: 15 = 300k para 1–2 jogadores)
    world_boss_hp_percent: int = 100

    # Segredo compartilhado com o painel GM do portal (POST /gm/kick). Sem ele a rota não existe.
    gm_secret: str | None = None

    socket_session_ttl_seconds: int = 1800  # sem uso por esse tempo, o login HTTP precisa ser refeito
    idle_timeout_seconds: int = 300

    # pasta xml/ do site do jogo (TEMPLATE_PATH, ex.: D:/xampp/htdocs/wartune-reborn/game/xml): o servidor grava ali o
    # challengeorder.xml do ranking do coliseu a cada ranking_seconds. Vazio: não grava (fica o arquivo do espelho)
    ranking_xml_dir: Path | None = None
    # site do jogo (o game_url do portal: espelho do s134 no Apache). O cliente pede imagens como
    # images/shop/726.png (ícones das ofertas do 4238) em REQUEST_PATH; o servidor redireciona para cá
    site_url: str = "http://127.0.0.1:8090/wartune-reborn/game/"
    ranking_seconds: int = 3600

    log_dir: Path = Path("logs")
    log_level: str = "INFO"
    log_packets: bool = True  # logs/packets.log com cada pacote decodificado
