from datetime import date, datetime, timedelta, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator

# schemas.py --> contrato de la API (qué JSON acepta y cual no)

# Tipos de anotación
class TipoTratamiento(str, Enum):
    TRATAMIENTO = "tratamiento"                     # se ha aplicado un tratamiento
    ENFERMEDAD = "enfermedad"                       # la planta tiene un hongo, una plaga...
    NECESITA_TRATAMIENTO = "necesita_tratamiento"   # aviso de que hay que tratarla
    OTRO = "otro"                                   # poda, riego, observaciones...


# Función que devuelve la fecha de hoy
def hoy() -> date:
    return datetime.now(timezone.utc).date()


# Contrato para apuntar algo sobre una planta
class TratamientoIn(BaseModel):
    planta_id: int = Field(gt=0)
    tipo: TipoTratamiento
    descripcion: str = Field(min_length=1, max_length=1000)
    producto: str | None = Field(default=None, max_length=100)
    dosis: str | None = Field(default=None, max_length=50)
    fecha: date = Field(default_factory=hoy)    # si no se indica, se usa la de hoy

    # Comprueba que la fecha no es futura
    @field_validator("fecha")
    @classmethod
    def fecha_no_futura(cls, valor: date) -> date:

        if valor > hoy() + timedelta(days=1):
            raise ValueError("La fecha no puede ser futura")

        return valor


# Contrato para mostrar una anotación
class TratamientoOut(BaseModel):

    # from_attributes permite recuperar la informacion a partir de un objeto del modelo
    model_config = ConfigDict(from_attributes=True)

    id: int
    planta_id: int
    parcela_id: int
    tipo: TipoTratamiento
    descripcion: str
    producto: str | None
    dosis: str | None
    fecha: date
    autor_id: int