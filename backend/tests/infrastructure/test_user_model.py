"""T03: restrições do modelo de usuário (dados fictícios)."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Image, User


def test_email_is_unique():
    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    db = Session(engine)
    db.add(User(name="Ana", email="ana@example.test", password_hash="hash-ficticio"))
    db.flush()
    db.add(User(name="Outra", email="ana@example.test", password_hash="hash-ficticio"))

    with pytest.raises(IntegrityError):
        db.flush()


def test_user_columns_and_image_foreign_key():
    columns = User.__table__.columns

    assert set(columns.keys()) == {"id", "name", "email", "password_hash", "created_at"}
    assert columns["name"].type.length == 80
    assert {fk.target_fullname for fk in Image.__table__.c.user_id.foreign_keys} == {"users.id"}
