from sqlalchemy.orm import Mapped, mapped_column

from server.models.database import Base


class SetupState(Base):
    __tablename__ = "setup_state"

    id: Mapped[int] = mapped_column(primary_key=True)
