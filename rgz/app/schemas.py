# проверка входных данных и определения структуры ответов API
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

# схема создания заявления
class VacationRequestCreate(BaseModel):
    employee_name: str = Field(min_length=2, max_length=120)
    employee_number: str = Field(min_length=1, max_length=30)
    department: str = Field(min_length=2, max_length=120)
    position: str = Field(min_length=2, max_length=120)
    vacation_type: Literal["annual", "unpaid"]
    start_date: date
    end_date: date
    days_count: int = Field(ge=1, le=60) # ge - больше или равно, le - меньше или равно
    remaining_days: int = Field(ge=0, le=60)
    substitute_employee: str | None = Field(default=None, max_length=120)
    average_daily_earnings: Decimal = Field(default=Decimal("0.00"), ge=0)
    # проверка правильности дат
    @model_validator(mode="after")
    def validate_dates(self) -> "VacationRequestCreate":
        if self.end_date < self.start_date:
            raise ValueError("Дата окончания отпуска не может быть раньше даты начала")
        return self

# схема выполнения действия над заявлением
class ActionPayload(BaseModel):
    comment: str | None = Field(default=None, max_length=2000)
    approved: bool | None = None
    start_date: date | None = None
    end_date: date | None = None
    days_count: int | None = Field(default=None, ge=1, le=60)
    remaining_days: int | None = Field(default=None, ge=0, le=60)
    substitute_employee: str | None = Field(default=None, max_length=120)
    average_daily_earnings: Decimal | None = Field(default=None, ge=0)

# схема ответа при получении заявления
class VacationRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str
    status: str
    created_at: datetime
    updated_at: datetime
    employee_name: str
    employee_number: str
    department: str
    position: str
    vacation_type: str
    start_date: date
    end_date: date
    days_count: int
    remaining_days: int
    substitute_employee: str | None
    average_daily_earnings: Decimal
    manager_comment: str | None
    hr_completed: bool
    hr_approved: bool | None
    hr_comment: str | None
    accounting_completed: bool
    accounting_approved: bool | None
    accounting_comment: str | None
    accounting_amount: Decimal

# схема списка заявлений
class VacationListRead(BaseModel):
    items: list[VacationRequestRead]
    total: int

# схема истории действий
class HistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    request_id: UUID
    action: str
    from_status: str | None
    to_status: str
    actor_role: str
    actor: str
    comment: str | None
    occurred_at: datetime

# схема достурных действий
class ActionsRead(BaseModel):
    actions: list[str]
