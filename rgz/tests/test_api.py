"""API and workflow tests."""
from datetime import date, timedelta

BASE_URL = "/api/v1/vacation-requests"
EMPLOYEE_HEADERS = {"X-Role": "employee", "X-Actor": "Anna Ivanova"}
MANAGER_HEADERS = {"X-Role": "manager", "X-Actor": "Petr Petrov"}
HR_HEADERS = {"X-Role": "hr", "X-Actor": "Olga Smirnova"}
ACCOUNTING_HEADERS = {"X-Role": "accounting", "X-Actor": "Irina Kuznetsova"}


def request_data(**overrides):
    today = date.today()
    data = {
        "employee_name": "Анна Иванова",
        "employee_number": "EMP-024",
        "department": "Отдел продаж",
        "position": "Менеджер",
        "vacation_type": "annual",
        "start_date": (today + timedelta(days=30)).isoformat(),
        "end_date": (today + timedelta(days=39)).isoformat(),
        "days_count": 10,
        "remaining_days": 28,
        "substitute_employee": "Пётр Сидоров",
        "average_daily_earnings": "2500.00",
    }
    data.update(overrides)
    return data


def create_request(client, **overrides):
    response = client.post(BASE_URL, headers=EMPLOYEE_HEADERS, json=request_data(**overrides))
    assert response.status_code == 201, response.text
    return response.json()


def do_action(client, request_id, action, headers, payload=None):
    return client.post(
        f"{BASE_URL}/{request_id}/actions/{action}",
        headers=headers,
        json=payload or {},
    )


def move_to_manager_review(client, request_id):
    response = do_action(client, request_id, "start_review", MANAGER_HEADERS)
    assert response.status_code == 200, response.text


def move_to_parallel_review(client, request_id):
    move_to_manager_review(client, request_id)
    response = do_action(client, request_id, "approve_by_manager", MANAGER_HEADERS)
    assert response.status_code == 200, response.text


def test_create_request_and_history(client):
    created = create_request(client)
    assert created["status"] == "submitted"
    assert created["number"].startswith("VAC-")
    history = client.get(f"{BASE_URL}/{created['id']}/history")
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["action"] == "create"


def test_manager_and_parallel_approval(client):
    created = create_request(client)
    request_id = created["id"]
    move_to_parallel_review(client, request_id)

    hr_result = do_action(client, request_id, "hr_check", HR_HEADERS, {"approved": True})
    assert hr_result.status_code == 200
    assert hr_result.json()["status"] == "parallel_review"

    accounting_result = do_action(
        client, request_id, "accounting_check", ACCOUNTING_HEADERS, {"approved": True}
    )
    assert accounting_result.status_code == 200
    assert accounting_result.json()["status"] == "approved"
    assert accounting_result.json()["accounting_amount"] == "25000.00"


def test_hr_balance_condition_returns_422(client):
    created = create_request(client, days_count=14, remaining_days=7)
    move_to_parallel_review(client, created["id"])
    response = do_action(client, created["id"], "hr_check", HR_HEADERS, {"approved": True})
    assert response.status_code == 422
    assert response.json()["error"] == "VALIDATION_ERROR"


def test_parallel_review_rejects_if_one_branch_fails(client):
    created = create_request(client)
    move_to_parallel_review(client, created["id"])
    do_action(client, created["id"], "hr_check", HR_HEADERS, {"approved": False})
    response = do_action(
        client, created["id"], "accounting_check", ACCOUNTING_HEADERS, {"approved": True}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"


def test_role_and_state_errors(client):
    created = create_request(client)
    wrong_role = do_action(client, created["id"], "start_review", EMPLOYEE_HEADERS)
    assert wrong_role.status_code == 403
    wrong_state = do_action(client, created["id"], "hr_check", HR_HEADERS, {"approved": True})
    assert wrong_state.status_code == 409
    assert wrong_state.json()["error"] == "INVALID_STATE"


def test_cancel_is_available_from_more_than_one_state(client):
    first = create_request(client)
    cancelled = do_action(client, first["id"], "cancel", EMPLOYEE_HEADERS)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    second = create_request(client)
    move_to_manager_review(client, second["id"])
    cancelled_again = do_action(client, second["id"], "cancel", EMPLOYEE_HEADERS)
    assert cancelled_again.status_code == 200
    assert cancelled_again.json()["status"] == "cancelled"


def test_return_for_revision_and_resubmit(client):
    created = create_request(client)
    move_to_manager_review(client, created["id"])
    returned = do_action(
        client, created["id"], "return_for_revision", MANAGER_HEADERS, {"comment": "Уточните даты"}
    )
    assert returned.status_code == 200
    assert returned.json()["status"] == "revision_required"
    resubmitted = do_action(
        client,
        created["id"],
        "resubmit",
        EMPLOYEE_HEADERS,
        {"comment": "Даты уточнены", "days_count": 9},
    )
    assert resubmitted.status_code == 200
    assert resubmitted.json()["status"] == "submitted"
    assert resubmitted.json()["days_count"] == 9


def test_list_filters_and_health(client):
    create_request(client, department="Отдел продаж")
    create_request(client, department="Бухгалтерия", employee_number="EMP-025")
    listing = client.get(BASE_URL, params={"department": "Бухгалтерия", "limit": 10})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["department"] == "Бухгалтерия"
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "db": "ok"}


def test_system_timer_action_closes_manager_review(client):
    created = create_request(client)
    move_to_manager_review(client, created["id"])
    response = do_action(
        client,
        created["id"],
        "expire",
        {"X-Role": "system", "X-Actor": "System"},
        {"comment": "Истекли 72 часа"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "expired"


def test_parallel_branch_cannot_be_completed_twice(client):
    created = create_request(client)
    move_to_parallel_review(client, created["id"])
    first = do_action(client, created["id"], "hr_check", HR_HEADERS, {"approved": True})
    assert first.status_code == 200
    available = client.get(
        f"{BASE_URL}/{created['id']}/actions", headers={"X-Role": "hr"}
    )
    assert available.status_code == 200
    assert "hr_check" not in available.json()["actions"]
    repeated = do_action(client, created["id"], "hr_check", HR_HEADERS, {"approved": True})
    assert repeated.status_code == 409
