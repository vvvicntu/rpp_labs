"""Create the database schema. Used by the compose migrate service and CI."""
from app.db import Base, engine
from app import models  # noqa: F401 - register ORM models on Base.metadata


def main() -> None:
    Base.metadata.create_all(bind=engine)
    print("Database schema is ready.")


if __name__ == "__main__":
    main()
