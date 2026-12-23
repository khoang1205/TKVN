"""Yêu cầu GM gửi thư có quà cho nhân vật trên máy chủ hiện tại."""

from __future__ import annotations

from hashlib import sha256
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..domain.errors import ConflictError, NotFoundError, ValidationError
from ..domain.models import GmMailReceipt, Mail, MailType
from ..domain.repositories import UnitOfWork
from ..game import bag
from ..game import mail as mailbox
from ..game.session import GameContext

COINS = {-100, -400, -500}
PLAIN = r"^[^<>\x00-\x08\x0b\x0c\x0e-\x1f]*$"


class Attachment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    template_id: Annotated[int, Field(ge=-500, le=mailbox.MAX_AMOUNT)]
    count: Annotated[int, Field(gt=0, le=mailbox.MAX_AMOUNT)]


class GiftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
    character_id: Annotated[int, Field(gt=0, le=mailbox.MAX_AMOUNT)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64, pattern=PLAIN)]
    contents: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300, pattern=PLAIN)]
    attachments: Annotated[list[Attachment], Field(min_length=1, max_length=mailbox.MAX_ANNEXES)]


async def send(ctx: GameContext, server_id: int, gift: GiftRequest) -> tuple[int, bool]:
    signature = sha256(f"{server_id}:{gift.model_dump_json()}".encode()).hexdigest()
    receipt = GmMailReceipt(gift.request_id, signature)
    goods = [(a.template_id, a.count) for a in gift.attachments]
    mail = Mail(
        gift.character_id, ctx.clock.now(), gift.title, gift.contents,
        sender_nick="GM", mail_type=MailType.SYSTEM, send_type=mailbox.SYSTEM_SENDER,
    )

    async def stage(uow: UnitOfWork) -> None:
        await uow.mails.reserve_gm_receipt(receipt)
        receiver = await uow.characters.get(gift.character_id)
        if receiver is None or not receiver.active or receiver.server_id != server_id:
            raise NotFoundError("Không tìm thấy nhân vật trên máy chủ này.")
        coins: set[int] = set()
        for template_id, count in goods:
            if template_id in COINS and template_id not in coins:
                coins.add(template_id)
                continue
            if template_id <= 0 or ctx.templates.get("ItemTempInfos", template_id) is None:
                raise ValidationError("Vật phẩm đã chọn không tồn tại hoặc loại xu bị trùng.")
            max_count = bag.max_count(ctx.templates, template_id)
            if count > max_count:
                raise ValidationError(f"Một vật phẩm được chọn chỉ xếp được {max_count} mỗi ô thư.")
        await mailbox.stage(uow, mail, goods)
        assert mail.id is not None
        receipt.mail_id = mail.id

    try:
        await ctx.characters.write(stage)
    except ConflictError:
        existing = await ctx.characters.read(lambda uow: uow.mails.gm_receipt(gift.request_id))
        if existing is None or existing.signature != signature:
            raise ConflictError("Mã gửi này đã được dùng cho thư khác. Hãy tải lại trang để soạn thư mới.") from None
        return existing.mail_id, False

    mailbox.notify(ctx.online, mail)
    return receipt.mail_id, True
