# структура таблиц бд
from datetime import date, datetime, timezone
from decimal import Decimal
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
# состояния заявлений
STATUSES = (
    "submitted",
    "manager_review",
    "revision_required",
    "parallel_review",
    "approved",
    "rejected",
    "cancelled",
    "expired",
)

# создаем класс заявления
class VacationRequest(Base):

    __tablename__ = "vacation_requests" # название соответствующей таблицы в PostgreSQL
    __table_args__ = (
        CheckConstraint( #доступные варинаты для столбца статус
            "status IN ('submitted', 'manager_review', 'revision_required', "
            "'parallel_review', 'approved', 'rejected', 'cancelled', 'expired')",
            name="ck_vacation_requests_status",
        ),
        # проверки 
        CheckConstraint("vacation_type IN ('annual', 'unpaid')", name="ck_vacation_type"),
        CheckConstraint("days_count > 0", name="ck_days_count_positive"),
        CheckConstraint("remaining_days >= 0", name="ck_remaining_days_nonnegative"),
        CheckConstraint("end_date >= start_date", name="ck_vacation_dates"),
        CheckConstraint("average_daily_earnings >= 0", name="ck_average_earnings_nonnegative"),
        # создаём индекс по столбцу status, чтобы ускорить поиск заявлений по статусам
        Index("ix_vacation_requests_status", "status"),
    )

    # основные поля таблицы
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="submitted")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    employee_name: Mapped[str] = mapped_column(String(120), nullable=False)
    employee_number: Mapped[str] = mapped_column(String(30), nullable=False)
    department: Mapped[str] = mapped_column(String(120), nullable=False)
    position: Mapped[str] = mapped_column(String(120), nullable=False)
    vacation_type: Mapped[str] = mapped_column(String(20), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    days_count: Mapped[int] = mapped_column(Integer, nullable=False)
    remaining_days: Mapped[int] = mapped_column(Integer, nullable=False)
    substitute_employee: Mapped[str | None] = mapped_column(String(120), nullable=True)
    average_daily_earnings: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))

    manager_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    hr_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hr_approved: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    hr_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    accounting_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    accounting_approved: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    accounting_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    accounting_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))

    # oдному заявлению соответствует список записей истории
    history: Mapped[list["VacationHistory"]] = relationship(
        back_populates="request", order_by="VacationHistory.occurred_at"
    )

# таблица истории действий
class VacationHistory(Base):

    __tablename__ = "vacation_history"
    __table_args__ = (Index("ix_vacation_history_request_id", "request_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vacation_requests.id"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    actor: Mapped[str] = mapped_column(String(120), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    request: Mapped[VacationRequest] = relationship(back_populates="history")
