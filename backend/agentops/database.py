from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .config import settings


def make_factory(url):
    engine = create_engine(url, pool_pre_ping=True)
    return sessionmaker(engine, expire_on_commit=False)


def get_db():
    with factory() as db:
        yield db


factory = make_factory(settings().database_url)
