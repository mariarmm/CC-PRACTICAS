from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select 
from sqlalchemy.orm import Session

from . import geo_client, models, schemas
from .database import Base, engine, get_db
from .dependencies import UsuarioToken, bearer, get_usuario_actual


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Todavía no hay modelos, así que no se crea ninguna tabla.
    # Se crearán aquí cuando se añadan en models.py
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="AgroTrace - Servicio de tratamientos", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"}


# Endpoint para apuntar un tratamiento, una enfermedad, un aviso... sobre una planta
# Pueden usarlo todos los roles, siempre que tengan acceso a la planta
@app.post(
    "/tratamientos",
    response_model=schemas.TratamientoOut,
    status_code=status.HTTP_201_CREATED,
)
# Usuario comprueba el token. Credenciales da acceso al token original, para reenviarlo a geo-service
def crear_tratamiento(datos: schemas.TratamientoIn, db: Session = Depends(get_db), usuario: UsuarioToken = Depends(get_usuario_actual), credenciales: HTTPAuthorizationCredentials = Depends(bearer),):

    # Si la planta no existe o el usuario no tiene acceso, lanza un error y no se guarda nada
    planta = geo_client.obtener_planta(datos.planta_id, credenciales.credentials)

    tratamiento = models.Tratamiento(
        planta_id=planta["id"],
        parcela_id=planta["parcela_id"],    # lo indica geo-service
        tipo=datos.tipo.value,
        descripcion=datos.descripcion,
        producto=datos.producto,
        dosis=datos.dosis,
        fecha=datos.fecha,
        autor_id=usuario.id,                # se obtiene del token
    )
    db.add(tratamiento)
    db.commit()
    db.refresh(tratamiento)

    return tratamiento


# Endpoint para consultar el historial de una planta
@app.get("/plantas/{planta_id}/historial", response_model=list[schemas.TratamientoOut])
def consultar_historial(planta_id: int, db: Session = Depends(get_db), usuario: UsuarioToken = Depends(get_usuario_actual), credenciales: HTTPAuthorizationCredentials = Depends(bearer),):

    # Comprueba que el usuario tiene acceso a la planta
    planta = geo_client.obtener_planta(planta_id, credenciales.credentials)

    # Lo más reciente primero
    consulta = (
        select(models.Tratamiento)
        .where(models.Tratamiento.planta_id == planta["id"])
        .order_by(models.Tratamiento.fecha.desc(), models.Tratamiento.id.desc())
    )

    return db.scalars(consulta).all()