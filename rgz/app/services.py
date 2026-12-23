# бизнес логика
from datetime import date
from decimal import Decimal
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.models import VacationHistory, VacationRequest
from app.schemas import ActionPayload, VacationRequestCreate
from app.states import get_state

# добавление истории
def _add_history(  # _ для внутр. использования
    session: Session,
    request: VacationRequest,
    action: str,
    from_status: str | None,
    actor_role: str,
    actor: str,
    comment: str | None,
) -> None:
    session.add(
        VacationHistory( # объект записи истории добавляем в сессию
            request_id=request.id,
            action=action,
            from_status=from_status,
            to_status=request.status,
            actor_role=actor_role,
            actor=actor,
            comment=comment,
        )
    )

# создание заявления
def create_request( #получаем сессию, проверяем роль и имя исполнителя
    session: Session,
    data: VacationRequestCreate,
    actor_role: str,
    actor: str,
) -> VacationRequest:
    if actor_role != "employee":
        raise DomainError("FORBIDDEN", 403, "Создать заявление может только сотрудник")
    with session.begin():
        values = data.model_dump()
        # создаём объект заявления, присваиваем ему номер и начальный статус
        request = VacationRequest(
            number=f"VAC-{date.today():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}",
            status="submitted",
            **values, # распаковка словаря в аргументы
        )
        # добавляем заявление в сессию и отправляем изменения в бд
        session.add(request)
        session.flush()
       # добавляем первую запись истории
        _add_history(session, request, "create", None, actor_role, actor, "Заявление создано")
        session.flush()
    return request

# завершение параллельной проверки
def _finish_parallel_review(request: VacationRequest) -> None:
    if request.hr_completed and request.accounting_completed:
        request.status = (
            "approved" if request.hr_approved is True and request.accounting_approved is True else "rejected"
        )

# выполнение действия
def perform_action(
    session: Session,
    request_id: uuid.UUID,
    action: str,
    payload: ActionPayload, # доп данные
    actor_role: str,
    actor: str,
) -> VacationRequest:
    with session.begin(): # открываем транзакцию и ищем заявление
        request = session.scalar(
            select(VacationRequest).where(VacationRequest.id == request_id)
        )
        if request is None:
            raise DomainError("NOT_FOUND", 404, "Заявление не найдено")
        # получаем текущее состояни и проверяем разрешено ли действие 
        get_state(request.status).check_action(action, actor_role)
        from_status = request.status
        values = payload.model_dump(exclude_unset=True) # данные --> словарь
        comment = values.pop("comment", None)
        approved = values.pop("approved", None)
        # если руководитель начал рассмотрение, меняем статус заявления
        if action == "start_review":
            request.status = "manager_review"
        elif action == "approve_by_manager": # проверяем наличие замещающего сотрудника
            if not request.substitute_employee or not request.substitute_employee.strip():
                raise DomainError(
                    "VALIDATION_ERROR", 422, "Для согласования укажите сотрудника, замещающего на время отпуска"
                )
            # переводим на параллельную проверку
            request.status = "parallel_review"
            request.hr_completed = False
            request.hr_approved = None
            request.hr_comment = None
            request.accounting_completed = False
            request.accounting_approved = None
            request.accounting_comment = None
            # возврат н адоработку
        elif action == "return_for_revision":
            request.status = "revision_required"
            request.manager_comment = comment
            # отказ
        elif action == "reject_by_manager":
            request.status = "rejected"
            request.manager_comment = comment
            # повторная подача
        elif action == "resubmit":
            allowed_fields = {
                "start_date",
                "end_date",
                "days_count",
                "remaining_days",
                "substitute_employee",
                "average_daily_earnings",
            }
            for field, value in values.items():
                if field not in allowed_fields:
                    raise DomainError("VALIDATION_ERROR", 422, f"Поле {field} нельзя изменить при повторной подаче")
                setattr(request, field, value)
            if request.end_date < request.start_date:
                raise DomainError("VALIDATION_ERROR", 422, "Дата окончания раньше даты начала")
            request.status = "submitted"
            request.manager_comment = None
            request.hr_completed = False
            request.hr_approved = None
            request.accounting_completed = False
            request.accounting_approved = None
        elif action == "hr_check":
            if request.hr_completed:
                raise DomainError("INVALID_STATE", 409, "Кадровая проверка уже завершена")
            if approved is None:
                raise DomainError("VALIDATION_ERROR", 422, "Для проверки кадровой службы укажите approved: true/false")
            if approved and request.days_count > request.remaining_days:
                raise DomainError("VALIDATION_ERROR", 422, "Недостаточно неиспользованных дней отпуска")
            request.hr_completed = True
            request.hr_approved = approved
            request.hr_comment = comment
            _finish_parallel_review(request)
        elif action == "accounting_check":
            if request.accounting_completed:
                raise DomainError("INVALID_STATE", 409, "Проверка бухгалтерии уже завершена")
            if approved is None:
                raise DomainError("VALIDATION_ERROR", 422, "Для проверки бухгалтерии укажите approved: true/false")
            if approved and request.vacation_type == "annual" and request.average_daily_earnings <= 0:
                raise DomainError("VALIDATION_ERROR", 422, "Для оплачиваемого отпуска нужен положительный средний заработок")
            request.accounting_completed = True
            request.accounting_approved = approved
            request.accounting_comment = comment
            request.accounting_amount = (
                (request.average_daily_earnings * request.days_count).quantize(Decimal("0.01"))
                if request.vacation_type == "annual" and approved
                else Decimal("0.00")
            )
            _finish_parallel_review(request)
        elif action == "cancel":
            request.status = "cancelled"
        elif action == "expire":
            request.status = "expired"
        else:
            raise DomainError("INVALID_ACTION", 409, "Неизвестное действие")

        _add_history(session, request, action, from_status, actor_role, actor, comment)
        session.flush()
    return request
