from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base

# Tabla Tratamiento. Cada fila es una anotación en el historial de una planta
class Tratamiento(Base):

    # Nombre de la tabla
    __tablename__ = "tratamientos"

    # Atributos
    id: Mapped[int] = mapped_column(primary_key=True)

    # Sin claves foráneas porque las plantas y parcelas están en la bd de geo-service
    planta_id: Mapped[int] = mapped_column(index=True)
    parcela_id: Mapped[int] = mapped_column(index=True)

    tipo: Mapped[str] = mapped_column(String(30))
    descripcion: Mapped[str] = mapped_column(String(1000))

    # Solo tienen sentido si se ha aplicado un producto
    producto: Mapped[str | None] = mapped_column(String(100), nullable=True)
    dosis: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Día en que ocurrió. Puede ser anterior al día en que se apunta
    fecha: Mapped[date] = mapped_column(Date)

    # Id del usuario que lo apunta
    autor_id: Mapped[int]

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )