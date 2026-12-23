# состояния
from app.errors import DomainError
# соответсвие действий и ролей
ACTION_ROLES = {
    "start_review": {"manager"},
    "approve_by_manager": {"manager"},
    "return_for_revision": {"manager"},
    "reject_by_manager": {"manager"},
    "resubmit": {"employee"},
    "hr_check": {"hr"},
    "accounting_check": {"accounting"},
    "cancel": {"employee"},
    "expire": {"system"},
}

# родительский класс, от которого будут наследоваться все состояния
class BaseState:
    code = "base"
    # словарь, где ключ - строка, занчение - множетсво строк
    actions: dict[str, set[str]] = {} 
    # проверка допустимых значений
    def check_action(self, action: str, role: str) -> None:
        if action not in self.actions:
            if action in ACTION_ROLES and role not in ACTION_ROLES[action]:
                raise DomainError("FORBIDDEN", 403, "Роль не имеет права выполнять это действие")
            raise DomainError("INVALID_STATE", 409, "Действие недопустимо в текущем состоянии")
        if role not in self.actions[action]:
            raise DomainError("FORBIDDEN", 403, "Роль не имеет права выполнять это действие")
    # получение доступных действий списком
    def available_actions(self, role: str) -> list[str]:
        return sorted(action for action, roles in self.actions.items() if role in roles)


class SubmittedState(BaseState):
    code = "submitted"
    actions = {
        "start_review": {"manager"},
        "cancel": {"employee"},
    }


class ManagerReviewState(BaseState):
    code = "manager_review"
    actions = {
        "approve_by_manager": {"manager"},
        "return_for_revision": {"manager"},
        "reject_by_manager": {"manager"},
        "cancel": {"employee"},
        "expire": {"system"},
    }


class RevisionRequiredState(BaseState):
    code = "revision_required"
    actions = {
        "resubmit": {"employee"},
        "cancel": {"employee"},
    }


class ParallelReviewState(BaseState):
    code = "parallel_review"
    actions = {
        "hr_check": {"hr"},
        "accounting_check": {"accounting"},
        "cancel": {"employee"},
    }


class ApprovedState(BaseState):
    code = "approved"


class RejectedState(BaseState):
    code = "rejected"


class CancelledState(BaseState):
    code = "cancelled"


class ExpiredState(BaseState):
    code = "expired"


STATE_CLASSES = {
    "submitted": SubmittedState,
    "manager_review": ManagerReviewState,
    "revision_required": RevisionRequiredState,
    "parallel_review": ParallelReviewState,
    "approved": ApprovedState,
    "rejected": RejectedState,
    "cancelled": CancelledState,
    "expired": ExpiredState,
}


def get_state(status: str) -> BaseState:
    state_class = STATE_CLASSES.get(status)
    if state_class is None:
        raise DomainError("INVALID_STATE", 409, "Неизвестное состояние заявления")
    return state_class()
