"""Settings of the iPhone access. They answer this Mac only, like everything in ``api``.

What a phone itself can reach is not here but in ``rosace/phone.py``.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from ..schemas import PhoneStatus, PhoneSwitch

router = APIRouter(prefix="/phone")


def _access(request: Request):
    return request.app.state.phone


Access = Annotated[Any, Depends(_access)]  # PhoneAccess, which itself imports this package


@router.get("")
async def phone_status(access: Access) -> PhoneStatus:
    return access.status()


@router.put("")
async def switch_phone(access: Access, body: PhoneSwitch) -> PhoneStatus:
    await (access.open() if body.on else access.close())
    return access.status()


@router.post("/code")
async def new_code(access: Access) -> PhoneStatus:
    access.new_code()
    return access.status()


@router.delete("/paired/{phone_id}")
async def remove_phone(access: Access, phone_id: str) -> PhoneStatus:
    access.phones.remove(phone_id)
    return access.status()
