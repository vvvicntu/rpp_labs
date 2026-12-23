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

# обработка ошибок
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

# проверка работоспособности бд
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

# создание заявления
@app.post(
    "/api/v1/vacation-requests",
    response_model=VacationRequestRead,
    status_code=201,
)
def create_vacation_request(
    data: VacationRequestCreate,
    x_role: str = Header(..., alias="X-Role"), # роль исполнителя
    x_actor: str = Header(..., alias="X-Actor"), # имя исполнителя
    session: Session = Depends(get_session),
) -> VacationRequest: # возврщщаем объект заявления
    return create_request(session, data, x_role, x_actor)

# получение списка заявлений
@app.get("/api/v1/vacation-requests", response_model=VacationListRead)
def list_vacation_requests( # параметры фильрации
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
    if status: # если передан список статусов, добавляем условие фильтрации
        query = query.where(VacationRequest.status.in_(status))
    if created_from: # если указана начальная дата, то начинаем с нее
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
    # общее кол-во заявлений    
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    # выполняем запрос
    items = session.scalars(
        query.order_by(VacationRequest.created_at.desc()).limit(limit).offset(offset)
    ).all()
    # возвращаем список заявлений и их колв-о
    return {"items": items, "total": total}

# получение конкретного заявления
@app.get("/api/v1/vacation-requests/{request_id}", response_model=VacationRequestRead)
def get_vacation_request(
    request_id: UUID,
    session: Session = Depends(get_session),
) -> VacationRequest:
    request = session.get(VacationRequest, request_id)
    if request is None:
        raise DomainError("NOT_FOUND", 404, "Заявление не найдено")
    return request

# получение доступных действий над заявлением
@app.get("/api/v1/vacation-requests/{request_id}/actions", response_model=ActionsRead)
def get_available_actions(
    request_id: UUID,
    x_role: str = Header(..., alias="X-Role"),
    session: Session = Depends(get_session),
) -> dict:
    request = session.get(VacationRequest, request_id)
    if request is None:
        raise DomainError("NOT_FOUND", 404, "Заявление не найдено")
    # получаем объект текущего состояния и определяем, что разрешено этой роли
    actions = get_state(request.status).available_actions(x_role)
    # находится ли в параллельной проверке
    if request.status == "parallel_review":
        if x_role == "hr" and request.hr_completed and "hr_check" in actions:
            actions.remove("hr_check")
        if x_role == "accounting" and request.accounting_completed and "accounting_check" in actions:
            actions.remove("accounting_check")
    return {"actions": actions}

# выполнение действия над заявлением
@app.post(
    "/api/v1/vacation-requests/{request_id}/actions/{action}",
    response_model=VacationRequestRead,
)
def execute_action(
    request_id: UUID,
    action: str,
    payload: ActionPayload, # доп сведения, например комментарий руководителя
    x_role: str = Header(..., alias="X-Role"),
    x_actor: str = Header(..., alias="X-Actor"),
    session: Session = Depends(get_session),
) -> VacationRequest:
    return perform_action(session, request_id, action, payload, x_role, x_actor)

# получение истрии действий
@app.get("/api/v1/vacation-requests/{request_id}/history", response_model=list[HistoryRead])
def get_history(
    request_id: UUID,
    session: Session = Depends(get_session),
) -> list[VacationHistory]: # возвращаем именно список записей
    if session.get(VacationRequest, request_id) is None:
        raise DomainError("NOT_FOUND", 404, "Заявление не найдено")
    return list(
        session.scalars(
            select(VacationHistory)
            .where(VacationHistory.request_id == request_id)
            .order_by(VacationHistory.occurred_at.asc())
        ).all()
    )
