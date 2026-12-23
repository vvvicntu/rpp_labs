# подключение к бд
import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@localhost:5432/vacation_db",
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True) # объект для управления соединениями с бд
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False) # фабрика сессий

# базовый класс (на него ссылаемся в models.py)
class Base(DeclarativeBase):

# функция, которая предоставляет сессию базы данных для обработки запроса
def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
