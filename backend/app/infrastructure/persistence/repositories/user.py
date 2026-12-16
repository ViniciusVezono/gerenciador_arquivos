from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.user.entities import User as DomainUser
from app.domain.user.repository import EmailAlreadyUsed, UserRepository
from app.models.user import User as ModelUser


class SQLAlchemyUserRepository(UserRepository):
    def __init__(self, db: Session):
        self.db = db

    def _to_domain(self, model: ModelUser | None) -> DomainUser | None:
        if not model:
            return None
        return DomainUser(
            id=model.id,
            name=model.name,
            email=model.email,
            password_hash=model.password_hash,
            created_at=model.created_at,
        )

    def get_by_id(self, id: str) -> DomainUser | None:
        return self._to_domain(self.db.query(ModelUser).filter(ModelUser.id == id).first())

    def get_by_email(self, email: str) -> DomainUser | None:
        return self._to_domain(
            self.db.query(ModelUser).filter(ModelUser.email == email).first()
        )

    def create(self, user: DomainUser) -> DomainUser:
        db_obj = ModelUser(
            id=user.id, name=user.name, email=user.email, password_hash=user.password_hash
        )
        self.db.add(db_obj)
        try:
            self.db.commit()
        except IntegrityError:
            # Dois cadastros simultâneos com o mesmo e-mail
            self.db.rollback()
            raise EmailAlreadyUsed()
        self.db.refresh(db_obj)
        return self._to_domain(db_obj)

    def get_password_hash(self, id: str) -> str | None:
        # Consulta só a coluna: o objeto já carregado na sessão traria o valor antigo
        return self.db.query(ModelUser.password_hash).filter(ModelUser.id == id).scalar()

    def update_name(self, id: str, name: str) -> DomainUser | None:
        self.db.query(ModelUser).filter(ModelUser.id == id).update({ModelUser.name: name})
        self.db.commit()
        return self.get_by_id(id)

    def update_password_hash(
        self, id: str, password_hash: str, expected: str | None = None
    ) -> bool:
        query = self.db.query(ModelUser).filter(ModelUser.id == id)
        if expected is not None:
            query = query.filter(ModelUser.password_hash == expected)
        updated = query.update({ModelUser.password_hash: password_hash})
        self.db.commit()
        return bool(updated)
