"""Authenticated HTTP v1 endpoints for the voice credit book (udhaar khata)."""

from typing import Any

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field

from voice_engine.adapters.inbound.http.rate_limiter import enforce_rate_limit
from voice_engine.adapters.inbound.http.v1.routes.auth import CurrentUserDep
from voice_engine.adapters.inbound.http.v1.schemas.common import ErrorResponse
from voice_engine.core.dependencies import KhataServiceDep

khata_router = APIRouter(tags=["Credit book"])
_ERRORS = {
    400: {"model": ErrorResponse},
    401: {"model": ErrorResponse},
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}
_VOICE_ERRORS = {**_ERRORS, 503: {"model": ErrorResponse}, 504: {"model": ErrorResponse}}


class SpeakRequest(BaseModel):
    idempotency_key: str = Field(..., min_length=1, max_length=128)
    recording_id: str | None = None
    transcription_attempt_id: str | None = None
    text: str | None = Field(default=None, max_length=2000)


class AnswerItem(BaseModel):
    question_id: str = Field(..., min_length=1, max_length=64)
    value: str = Field(..., min_length=1, max_length=64)


class AnswerRequest(BaseModel):
    answers: list[AnswerItem] = Field(..., min_length=1, max_length=5)


class ItemInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    quantity: str | None = Field(default=None, max_length=20)
    unit: str | None = Field(default=None, max_length=20)
    price: str | None = Field(default=None, max_length=20)


class ManualEntryRequest(BaseModel):
    kind: str = Field(..., pattern="^(credit|payment)$")
    amount: str = Field(..., min_length=1, max_length=20)
    customer_id: str | None = None
    customer_name: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=200)
    items: list[ItemInput] = Field(default_factory=list, max_length=30)
    taken_at: str | None = Field(default=None, max_length=25)


class UpdateEntryRequest(BaseModel):
    amount: str = Field(..., min_length=1, max_length=20)


class UpdateCustomerRequest(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    phone: str | None = Field(default=None, max_length=20)


class KhataResponse(BaseModel):
    success: bool = True
    data: dict[str, Any]


def _ok(data: dict[str, Any]) -> KhataResponse:
    return KhataResponse(data=data)


@khata_router.get(
    "/workspaces/{workspace_id}/khata",
    response_model=KhataResponse,
    responses=_ERRORS,
    summary="Credit book: totals, customers with balances, recent voice entries",
)
async def get_book(
    workspace_id: str, current_user: CurrentUserDep, khata: KhataServiceDep
) -> KhataResponse:
    return _ok(khata.book(user=current_user, workspace_id=workspace_id))


@khata_router.get(
    "/workspaces/{workspace_id}/khata/customers/{customer_id}",
    response_model=KhataResponse,
    responses=_ERRORS,
    summary="One customer's entries, balance, and a ready reminder message",
)
async def get_customer(
    workspace_id: str, customer_id: str, current_user: CurrentUserDep, khata: KhataServiceDep
) -> KhataResponse:
    return _ok(
        khata.customer(user=current_user, workspace_id=workspace_id, customer_id=customer_id)
    )


@khata_router.post(
    "/workspaces/{workspace_id}/khata/speak",
    response_model=KhataResponse,
    responses=_VOICE_ERRORS,
    summary="Record credit/payments by voice (recording or text), e.g. 'Ramesh 120 udhaar'",
)
async def speak(
    workspace_id: str, payload: SpeakRequest, current_user: CurrentUserDep, khata: KhataServiceDep
) -> KhataResponse:
    return _ok(
        await khata.speak(
            user=current_user,
            workspace_id=workspace_id,
            idempotency_key=payload.idempotency_key,
            recording_id=payload.recording_id,
            transcription_attempt_id=payload.transcription_attempt_id,
            text=payload.text,
        )
    )


@khata_router.post(
    "/workspaces/{workspace_id}/khata/runs/{run_id}/answer",
    response_model=KhataResponse,
    responses=_ERRORS,
    summary="Answer the app's question (which customer? how much?) and apply the entry",
)
async def answer(
    workspace_id: str,
    run_id: str,
    payload: AnswerRequest,
    current_user: CurrentUserDep,
    khata: KhataServiceDep,
) -> KhataResponse:
    return _ok(
        khata.answer(
            user=current_user,
            workspace_id=workspace_id,
            run_id=run_id,
            answers=[a.model_dump() for a in payload.answers],
        )
    )


@khata_router.post(
    "/workspaces/{workspace_id}/khata/runs/{run_id}/undo",
    response_model=KhataResponse,
    responses=_ERRORS,
    summary="Undo everything one voice instruction changed",
)
async def undo(
    workspace_id: str, run_id: str, current_user: CurrentUserDep, khata: KhataServiceDep
) -> KhataResponse:
    return _ok(khata.undo(user=current_user, workspace_id=workspace_id, run_id=run_id))


@khata_router.post(
    "/workspaces/{workspace_id}/khata/entries",
    response_model=KhataResponse,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
    summary="Add a credit or payment by hand",
)
async def add_entry(
    workspace_id: str,
    payload: ManualEntryRequest,
    current_user: CurrentUserDep,
    khata: KhataServiceDep,
) -> KhataResponse:
    return _ok(
        khata.add_entry(user=current_user, workspace_id=workspace_id, **payload.model_dump())
    )


@khata_router.get(
    "/workspaces/{workspace_id}/khata/log",
    response_model=KhataResponse,
    responses=_ERRORS,
    summary="Item log for one day: who took what and when, plus item totals",
)
async def day_log(
    workspace_id: str,
    current_user: CurrentUserDep,
    khata: KhataServiceDep,
    date: str | None = None,
) -> KhataResponse:
    return _ok(khata.day_log(user=current_user, workspace_id=workspace_id, date_iso=date))


@khata_router.patch(
    "/workspaces/{workspace_id}/khata/entries/{entry_id}",
    response_model=KhataResponse,
    responses=_ERRORS,
    summary="Change an entry's amount (the original amount is kept)",
)
async def update_entry(
    workspace_id: str,
    entry_id: str,
    payload: UpdateEntryRequest,
    current_user: CurrentUserDep,
    khata: KhataServiceDep,
) -> KhataResponse:
    return _ok(
        khata.update_entry(
            user=current_user, workspace_id=workspace_id, entry_id=entry_id, amount=payload.amount
        )
    )


@khata_router.delete(
    "/workspaces/{workspace_id}/khata/entries/{entry_id}",
    response_model=KhataResponse,
    responses=_ERRORS,
    summary="Remove an entry",
)
async def delete_entry(
    workspace_id: str, entry_id: str, current_user: CurrentUserDep, khata: KhataServiceDep
) -> KhataResponse:
    return _ok(khata.delete_entry(user=current_user, workspace_id=workspace_id, entry_id=entry_id))


@khata_router.patch(
    "/workspaces/{workspace_id}/khata/customers/{customer_id}",
    response_model=KhataResponse,
    responses=_ERRORS,
    summary="Rename a customer or set their phone number",
)
async def update_customer(
    workspace_id: str,
    customer_id: str,
    payload: UpdateCustomerRequest,
    current_user: CurrentUserDep,
    khata: KhataServiceDep,
) -> KhataResponse:
    return _ok(
        khata.update_customer(
            user=current_user,
            workspace_id=workspace_id,
            customer_id=customer_id,
            name=payload.name,
            phone=payload.phone,
        )
    )


@khata_router.delete(
    "/workspaces/{workspace_id}/khata/customers/{customer_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Delete a customer and all their entries",
)
async def delete_customer(
    workspace_id: str, customer_id: str, current_user: CurrentUserDep, khata: KhataServiceDep
) -> Response:
    khata.delete_customer(user=current_user, workspace_id=workspace_id, customer_id=customer_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------- acknowledgement links


class ShareLinkResponse(BaseModel):
    success: bool = True
    link: dict[str, Any] | None


@khata_router.get(
    "/workspaces/{workspace_id}/khata/customers/{customer_id}/share-link",
    response_model=ShareLinkResponse,
    responses=_ERRORS,
    summary="The customer's active acknowledgement link, if any",
)
async def get_share_link(
    workspace_id: str, customer_id: str, current_user: CurrentUserDep, khata: KhataServiceDep
) -> ShareLinkResponse:
    return ShareLinkResponse(
        link=khata.share_link(
            user=current_user, workspace_id=workspace_id, customer_id=customer_id, create=False
        )
    )


@khata_router.post(
    "/workspaces/{workspace_id}/khata/customers/{customer_id}/share-link",
    response_model=ShareLinkResponse,
    responses=_ERRORS,
    summary="Create (or return) a private read-only link showing only this customer's account",
)
async def create_share_link(
    workspace_id: str, customer_id: str, current_user: CurrentUserDep, khata: KhataServiceDep
) -> ShareLinkResponse:
    return ShareLinkResponse(
        link=khata.share_link(
            user=current_user, workspace_id=workspace_id, customer_id=customer_id, create=True
        )
    )


@khata_router.delete(
    "/workspaces/{workspace_id}/khata/customers/{customer_id}/share-link",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERRORS,
    summary="Stop the customer's link (the old link stops working immediately)",
)
async def revoke_share_link(
    workspace_id: str, customer_id: str, current_user: CurrentUserDep, khata: KhataServiceDep
) -> Response:
    khata.revoke_share_link(user=current_user, workspace_id=workspace_id, customer_id=customer_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@khata_router.get(
    "/public/khata/{token}",
    response_model=KhataResponse,
    responses={404: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
    dependencies=[Depends(enforce_rate_limit)],
    summary="Public, read-only account view for one customer (opened from the shared link)",
)
async def public_khata(token: str, response: Response, khata: KhataServiceDep) -> KhataResponse:
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "no-referrer"
    return _ok(khata.public_statement(token=token))
