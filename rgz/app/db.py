import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

#подключение к бд
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5432/vacation_db",
)

# создание объекта для управлением соединением с бд
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
# фабрика сессий, через нее мы непосредственно работаем с данными
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

# базовый класс, который наследуют объекты в models.py
class Base(DeclarativeBase):

#ф-я для получения сессии
def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
