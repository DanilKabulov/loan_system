# Smart Loan Calculator System (Lab 14-15, тема №16)

Запуск: `pip install flask` → `python app.py` → http://127.0.0.1:5000 · Тесты: `python tests.py`

## Функции (6)
1. Регистрация / вход / выход (пароли хешируются)  2. Личный кабинет (кредиты, статусы, уведомления)
3. Выбор типа кредита и расчёт ежемесячного платежа  4. График платежей (аннуитетный / дифференцированный)
5. Сравнение до 3 предложений, подсветка лучшего  6. Расчёт общей переплаты (+ страхование, комиссия)
Данные хранятся в SQLite (`loans.db`). Статусы кредита: draft → submitted → approved → closed.

## UML-диаграмма классов (Mermaid)
```mermaid
classDiagram
class Database{<<Singleton>> +run() +all() +one()}
class ScheduleStrategy{<<abstract>> +schedule(p,rate,n)}
ScheduleStrategy <|-- Annuity
ScheduleStrategy <|-- Differentiated
class Loan{+kind +amount +rate +months +strategy +fees() +description()}
Loan --> ScheduleStrategy
class LoanFactory{+create()$}
LoanFactory ..> Loan
Loan <|-- LoanDecorator
LoanDecorator o-- Loan
LoanDecorator <|-- InsuranceDecorator
LoanDecorator <|-- CommissionDecorator
class EventBus{+subscribe() +publish()}
EventBus o-- NotificationObserver
EventBus o-- LogObserver
class LoanService{<<Facade>> +calculate() +compare() +save() +advance()}
LoanService --> LoanFactory
LoanService --> EventBus
LoanService --> Database
NotificationObserver --> Database
```

## Паттерны
| Тип | Паттерн | Где | Зачем |
|---|---|---|---|
| Creational | Singleton | `Database` | одно подключение к БД на всё приложение |
| Creational | Factory Method | `LoanFactory.create` | создаёт и валидирует кредит по типу |
| Structural | Decorator | `InsuranceDecorator`, `CommissionDecorator` | динамически добавляют комиссии к кредиту |
| Structural | Facade | `LoanService` | единая точка входа для Flask-маршрутов |
| Behavioral | Strategy | `Annuity`, `Differentiated` | взаимозаменяемые алгоритмы графика платежей |
| Behavioral | Observer | `EventBus`, `NotificationObserver`, `LogObserver` | уведомления при сохранении и смене статуса |

## Как паттерны взаимодействуют
Маршрут Flask вызывает **Facade** `LoanService.calculate`. Facade просит **Factory** создать `Loan`
(Factory подставляет нужную **Strategy**). Затем Facade при необходимости оборачивает кредит в **Decorator**'ы
(комиссии), считает график через Strategy и итог через `fees()` декораторов.
При `save`/`advance` Facade пишет в БД (**Singleton**) и публикует событие в **Observer**-шину,
откуда `NotificationObserver` создаёт уведомление в той же БД, а `LogObserver` пишет лог.

## Тестовые сценарии (tests.py)
1. Регистрация → вход → выход, защита `/dashboard`  2. Неверный пароль  3. Аннуитет 8884.88 ₸ vs дифференцированный 9333.33 ₸
4. Декораторы: комиссии 1500 ₸  5. Сохранение кредита → уведомления → смена статуса  6. Сравнение (лучшее предложение) и ошибка при неверном сроке.
