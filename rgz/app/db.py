import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
# подключение к бд
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5432/vacation_db",
)
# создаем объект который управляет механизмом подключения к бд
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
# фабрика сессий для работы с данными
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
# базовый класс для наследования (в models.py)
    
# функция, которая будет предоставлять сессию для работы с бд
def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
