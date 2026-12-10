# Таблица переходов

| Текущее состояние | Действие | Роль | Условие | Новое состояние |
|---|---|---|---|---|
| submitted | start_review | manager | Заявление ожидает рассмотрения | manager_review |
| submitted | cancel | employee | Сотрудник отменяет заявление | cancelled |
| submitted | expire | system | Истёк срок ожидания решения | expired |
| manager_review | approve_by_manager | manager | Указан замещающий сотрудник | parallel_review |
| manager_review | return_for_revision | manager | Требуются исправления | revision_required |
| manager_review | reject_by_manager | manager | Руководитель отказал | rejected |
| manager_review | cancel | employee | Сотрудник отменяет заявление | cancelled |
| manager_review | expire | system | Истекли 72 часа на рассмотрение | expired |
| revision_required | resubmit | employee | Данные исправлены | submitted |
| revision_required | cancel | employee | Сотрудник отменяет заявление | cancelled |
| revision_required | expire | system | Истёк срок повторной подачи | expired |
| parallel_review | hr_check | hr | При одобрении days_count не превышает remaining_days | parallel_review / approved / rejected |
| parallel_review | accounting_check | accounting | При одобрении отпуск без оплаты либо средний заработок больше нуля | parallel_review / approved / rejected |
| parallel_review | cancel | employee | Сотрудник отменяет заявление | cancelled |
| parallel_review | expire | system | Истёк срок завершения проверок | expired |

Параллельные ветви записывают результаты в отдельные поля сущности. Статус меняется на конечный только после завершения обеих проверок.
