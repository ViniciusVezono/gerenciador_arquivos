from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from app.core.config import settings

# hide_parameters: exceções do SQLAlchemy não levam e-mail nem hash de senha para os logs
engine = create_engine(settings.DATABASE_URL, hide_parameters=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()
