import asyncio
import zlib
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

from tests.game.harness import logged_in
from wartune_server.game import bag
from wartune_server.http.app import HttpDeps, build_http_app
from wartune_server.protocol.messages import wartune_pb2 as pb


async def test_gm_kick_waits_for_the_session_to_end(tmp_path: Path) -> None:
    async with logged_in(tmp_path, novice=19000) as g:
        s = g.server
        settings = s.settings.model_copy(update={"gm_secret": "segredo"})
        http = TestClient(
            TestServer(build_http_app(HttpDeps(settings, s.services.login, s.services.characters, s.online)))
        )
        await http.start_server()
        try:
            form = {"character_id": g.user_id}
            denied = await http.post("/gm/kick", data=form, headers={"X-GM-Secret": "errado"})
            assert denied.status == 403 and s.online.get(g.user_id) is not None

            ok = await http.post("/gm/kick", data=form, headers={"X-GM-Secret": "segredo"})
            assert ok.status == 200 and s.online.get(g.user_id) is None  # já saiu quando o 200 chega
            again = await http.post("/gm/kick", data=form, headers={"X-GM-Secret": "segredo"})
            assert again.status == 200  # offline: nada a fazer
        finally:
            await http.close()


async def test_gm_mail_delivers_rewards_once(tmp_path: Path) -> None:
    async with logged_in(tmp_path, novice=19000) as g:
        s = g.server
        session = s.online.get(g.user_id)
        assert session is not None and session.snapshot is not None
        before = session.snapshot.character
        balances = before.gold, before.point, before.gift_token
        settings = s.settings.model_copy(update={"gm_secret": "segredo"})
        deps = HttpDeps(settings, s.services.login, s.services.characters, s.online, game=session.ctx)
        headers = {"X-GM-Secret": "segredo"}
        payload = {
            "request_id": "a" * 32,
            "character_id": g.user_id,
            "title": "Quà từ GM",
            "contents": "Quà kiểm thử",
            "attachments": [
                {"template_id": -100, "count": 50},
                {"template_id": -400, "count": 25},
                {"template_id": -500, "count": 12},
                {"template_id": 208003, "count": 3},
            ],
        }
        async with TestClient(TestServer(build_http_app(deps))) as http:
            assert (await http.post("/gm/mail", json=payload)).status == 403
            bad_quantity = payload | {"attachments": [{"template_id": -400, "count": -1}]}
            assert (await http.post("/gm/mail", json=bad_quantity, headers=headers)).status == 400
            bad_item = payload | {"attachments": [{"template_id": 2147483647, "count": 1}]}
            assert (await http.post("/gm/mail", json=bad_item, headers=headers)).status == 400
            unknown_player = payload | {"character_id": 2147483647}
            assert (await http.post("/gm/mail", json=unknown_player, headers=headers)).status == 404

            both = await asyncio.gather(*(http.post("/gm/mail", json=payload, headers=headers) for _ in range(2)))
            assert sorted(r.status for r in both) == [200, 201]
            first, second = [await response.json() for response in both]
            assert first == second
            mail_id = first["mail_id"]
            assert pb.MailMsg.FromString((await g.until(148))[-1].body).mailId == mail_id
            assert (before.gold, before.point, before.gift_token) == balances
            res = await g.http.post("/maillist", data={"userId": g.user_id, "key": g.key, "mailId": mail_id})
            xml = zlib.decompress(await res.read()).decode()
            assert "Quà từ GM" in xml and 'Annex2Name="-400"' in xml and 'Annex4Name="208003"' in xml

            g.client.send(5022, pb.MailMsg(mailsIdArray=[mail_id], position=[0]))
            pickup = pb.MailPickupRspMsg.FromString((await g.until(114))[-1].body)
            assert pickup.pickupResult[0].result
            assert (before.gold, before.point, before.gift_token) == (
                balances[0] + 50, balances[1] + 25, balances[2] + 12,
            )
            assert any(i.template_id == 208003 and i.count == 3 for i in session.snapshot.items)
            g.client.send(5022, pb.MailMsg(mailsIdArray=[mail_id], position=[0]))
            again = pb.MailPickupRspMsg.FromString((await g.until(114))[-1].body)
            assert not again.pickupResult[0].result

            changed = await http.post("/gm/mail", json=payload | {"title": "Thư khác"}, headers=headers)
            assert changed.status == 409
            g.client.send(8206, pb.MailDelReqMsg(delList=[mail_id]))
            await g.until(4132)
            retry = await http.post("/gm/mail", json=payload, headers=headers)
            assert retry.status == 200 and (await retry.json())["mail_id"] == mail_id
            assert not await s.services.characters.read(lambda uow: uow.mails.by_receiver(g.user_id, [mail_id]))


async def test_gm_mail_offline_currency_needs_no_bag_slot(tmp_path: Path, monkeypatch) -> None:
    async with logged_in(tmp_path, novice=19000) as g:
        s = g.server
        session = s.online.get(g.user_id)
        assert session is not None
        settings = s.settings.model_copy(update={"gm_secret": "segredo"})
        deps = HttpDeps(settings, s.services.login, s.services.characters, s.online, game=session.ctx)
        await s.online.kick(g.user_id)
        async with TestClient(TestServer(build_http_app(deps))) as http:
            reply = await http.post("/gm/mail", headers={"X-GM-Secret": "segredo"}, json={
                "request_id": "b" * 32,
                "character_id": g.user_id,
                "title": "Quà ngoại tuyến",
                "contents": "",
                "attachments": [{"template_id": -400, "count": 2}],
            })
            assert reply.status == 201
            mail_id = (await reply.json())["mail_id"]
        reconnected = await g.connect()
        monkeypatch.setattr(bag, "free_positions", lambda _snapshot, _now: [])
        reconnected.client.send(5022, pb.MailMsg(mailsIdArray=[mail_id], position=[0]))
        pickup = pb.MailPickupRspMsg.FromString((await reconnected.until(114))[-1].body)
        assert pickup.pickupResult[0].result


async def test_gm_route_off_without_secret(tmp_path: Path) -> None:
    async with logged_in(tmp_path, novice=19000) as g:
        http = TestClient(TestServer(g.server.http_app))
        await http.start_server()
        try:
            assert (await http.post("/gm/kick", data={"character_id": g.user_id})).status == 404
            assert (await http.post("/gm/mail", json={})).status == 404
        finally:
            await http.close()


async def test_images_redirect_to_the_game_site(tmp_path: Path) -> None:
    async with logged_in(tmp_path, novice=19000) as g:
        http = TestClient(TestServer(g.server.http_app))
        await http.start_server()
        try:
            r = await http.get("/images/shop//726.png", allow_redirects=False)
            assert r.status == 302
            assert r.headers["Location"] == g.server.settings.site_url + "images/shop/726.png"
            assert r.headers["Access-Control-Allow-Origin"] == "*"  # Ruffle: fetch de outra origem
        finally:
            await http.close()
