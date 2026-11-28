"""Deanonimizacja tekstu (odszyfrowanie wartości zaszyfrowanych kluczem AES)."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.deps import get_permissions, require_deanonymize
from app.api.text import MAX_TEXT
from app.deanonymize import service
from app.deanonymize.service import DeanonymizeError, DeanonymizeResult

router = APIRouter(prefix="/api", tags=["deanonymize"])


class DeanonymizeRequest(BaseModel):
    text: str = Field(max_length=MAX_TEXT)
    key: str = Field(min_length=1, max_length=64)


class Permissions(BaseModel):
    permissions: list[str]


@router.get("/permissions", response_model=Permissions)
def permissions(request: Request) -> Permissions:
    return Permissions(permissions=sorted(get_permissions(request)))


@router.post(
    "/deanonymize",
    response_model=DeanonymizeResult,
    dependencies=[Depends(require_deanonymize)],
)
def deanonymize(req: DeanonymizeRequest) -> DeanonymizeResult:
    try:
        return service.deanonymize(req.text, req.key)
    except DeanonymizeError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
