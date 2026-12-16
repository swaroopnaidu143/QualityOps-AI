"""QualityShop-only SQLAlchemy metadata and connection pool."""

from sqlalchemy import MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from sample_app.config import get_settings

NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class ShopBase(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


engine = create_engine(
    get_settings().database_url, pool_pre_ping=True, pool_size=3, max_overflow=2, connect_args={"connect_timeout": 3}
)
ShopSession = sessionmaker(engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = ShopSession()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
