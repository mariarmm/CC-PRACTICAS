from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base

# Tabla Parcela
class Parcela(Base):

    #Nombre de la tabla
    __tablename__ = "parcelas"

    # Atributos
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100))
    descripcion: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Id del encargado dueño de la parcela. Sin clave foránea porque esa tabla está en otra bd
    propietario_id: Mapped[int] = mapped_column(index=True)

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


# Tabla Planta. Sirve para cualquier cultivo (olivos, almendros, viñas...)
class Planta(Base):

    # Nombre de la tabla
    __tablename__ = "plantas"

    # No puede haber dos plantas con el mismo código en una parcela, pero sí en parcelas distintas
    __table_args__ = (UniqueConstraint("parcela_id", "codigo"),)

    # Atributos
    id: Mapped[int] = mapped_column(primary_key=True)

    # Parcela a la que pertenece. Aquí sí hay clave foránea porque las dos tablas están en la misma bd
    parcela_id: Mapped[int] = mapped_column(ForeignKey("parcelas.id"), index=True)

    # Identificador que usa el encargado para reconocer la planta (por ejemplo, "P-001")
    codigo: Mapped[str] = mapped_column(String(50))

    # Tipo de planta. Es texto libre y opcional
    especie: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Coordenadas en grados decimales
    latitud: Mapped[float]
    longitud: Mapped[float]

    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )