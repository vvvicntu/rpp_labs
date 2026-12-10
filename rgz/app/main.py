"""FastAPI application for vacation request management (variant 24)."""
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Query
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.db import get_session
from app.errors import DomainError
from app.models import VacationHistory, VacationRequest
from app.schemas import (
    ActionPayload,
    ActionsRead,
    HistoryRead,
    VacationListRead,
    VacationRequestCreate,
    VacationRequestRead,
)
from app.services import create_request, perform_action
from app.states import get_state

app = FastAPI(
    title="Vacation Request Management API",
    description="Учебная модель процесса согласования отпусков, вариант 24.",
    version="1.0.0",
)


@app.exception_handler(DomainError)
async def domain_error_handler(_request, exc: DomainError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.code, "detail": exc.detail},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "error": "VALIDATION_ERROR",
            "detail": jsonable_encoder(exc.errors()),
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(_request, exc: StarletteHTTPException) -> JSONResponse:
    code = "NOT_FOUND" if exc.status_code == 404 else "HTTP_ERROR"
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": code, "detail": str(exc.detail)},
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(_request, _exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"error": "INTERNAL_ERROR", "detail": "Внутренняя ошибка сервера"},
    )


@app.get("/health")
def health(session: Session = Depends(get_session)) -> JSONResponse:
    try:
        session.execute(text("SELECT 1"))
        return JSONResponse(status_code=200, content={"status": "ok", "db": "ok"})
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "db": "unavailable"},
        )


@app.post(
    "/api/v1/vacation-requests",
    response_model=VacationRequestRead,
    status_code=201,
)
def create_vacation_request(
    data: VacationRequestCreate,
    x_role: str = Header(..., alias="X-Role"),
    x_actor: str = Header(..., alias="X-Actor"),
    session: Session = Depends(get_session),
) -> VacationRequest:
    return create_request(session, data, x_role, x_actor)


@app.get("/api/v1/vacation-requests", response_model=VacationListRead)
def list_vacation_requests(
    status: list[str] | None = Query(default=None),
    created_from: date | None = None,
    created_to: date | None = None,
    department: str | None = None,
    employee_number: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
) -> dict:
    query = select(VacationRequest)
    if status:
        query = query.where(VacationRequest.status.in_(status))
    if created_from:
        created_from_at = datetime.combine(created_from, time.min, tzinfo=timezone.utc)
        query = query.where(VacationRequest.created_at >= created_from_at)
    if created_to:
        created_to_exclusive = datetime.combine(
            created_to + timedelta(days=1), time.min, tzinfo=timezone.utc
        )
        query = query.where(VacationRequest.created_at < created_to_exclusive)
    if department:
        query = query.where(VacationRequest.department == department)
    if employee_number:
        query = query.where(VacationRequest.employee_number == employee_number)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = session.scalars(
        query.order_by(VacationRequest.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return {"items": items, "total": total}


@app.get("/api/v1/vacation-requests/{request_id}", response_model=VacationRequestRead)
def get_vacation_request(
    request_id: UUID,
    session: Session = Depends(get_session),
) -> VacationRequest:
    request = session.get(VacationRequest, request_id)
    if request is None:
        raise DomainError("NOT_FOUND", 404, "Заявление не найдено")
    return request


@app.get("/api/v1/vacation-requests/{request_id}/actions", response_model=ActionsRead)
def get_available_actions(
    request_id: UUID,
    x_role: str = Header(..., alias="X-Role"),
    session: Session = Depends(get_session),
) -> dict:
    request = session.get(VacationRequest, request_id)
    if request is None:
        raise DomainError("NOT_FOUND", 404, "Заявление не найдено")
    actions = get_state(request.status).available_actions(x_role)
    if request.status == "parallel_review":
        if x_role == "hr" and request.hr_completed and "hr_check" in actions:
            actions.remove("hr_check")
        if x_role == "accounting" and request.accounting_completed and "accounting_check" in actions:
            actions.remove("accounting_check")
    return {"actions": actions}


@app.post(
    "/api/v1/vacation-requests/{request_id}/actions/{action}",
    response_model=VacationRequestRead,
)
def execute_action(
    request_id: UUID,
    action: str,
    payload: ActionPayload,
    x_role: str = Header(..., alias="X-Role"),
    x_actor: str = Header(..., alias="X-Actor"),
    session: Session = Depends(get_session),
) -> VacationRequest:
    return perform_action(session, request_id, action, payload, x_role, x_actor)


@app.get("/api/v1/vacation-requests/{request_id}/history", response_model=list[HistoryRead])
def get_history(
    request_id: UUID,
    session: Session = Depends(get_session),
) -> list[VacationHistory]:
    if session.get(VacationRequest, request_id) is None:
        raise DomainError("NOT_FOUND", 404, "Заявление не найдено")
    return list(
        session.scalars(
            select(VacationHistory)
            .where(VacationHistory.request_id == request_id)
            .order_by(VacationHistory.occurred_at.asc())
        ).all()
    )
