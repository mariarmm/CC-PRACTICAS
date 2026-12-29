from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select 
from sqlalchemy.orm import Session

from . import geo_client, models, schemas
from .database import Base, engine, get_db
from .dependencies import UsuarioToken, bearer, get_usuario_actual
from .roles import Rol

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Crea las tablas de models.py si no existen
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


# Endpoint para consultar las anotaciones de todas las plantas de una parcela
# Uso: /tratamientos?parcelaId=1
@app.get("/tratamientos", response_model=list[schemas.TratamientoOut])
def listar_tratamientos(parcela_id: int = Query(alias="parcelaId"), db: Session = Depends(get_db), usuario: UsuarioToken = Depends(get_usuario_actual), credenciales: HTTPAuthorizationCredentials = Depends(bearer),):

    # Comprueba que el usuario tiene acceso a la parcela
    parcela = geo_client.obtener_parcela(parcela_id, credenciales.credentials)

    consulta = (
        select(models.Tratamiento)
        .where(models.Tratamiento.parcela_id == parcela["id"])
        .order_by(models.Tratamiento.fecha.desc(), models.Tratamiento.id.desc())
    )

    return db.scalars(consulta).all()


# Endpoint para borrar una anotación
@app.delete("/tratamientos/{tratamiento_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_tratamiento(tratamiento_id: int, db: Session = Depends(get_db), usuario: UsuarioToken = Depends(get_usuario_actual), credenciales: HTTPAuthorizationCredentials = Depends(bearer),):

    tratamiento = db.get(models.Tratamiento, tratamiento_id)

    if tratamiento is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tratamiento no encontrado")

    # Si es de otra finca, responde igual que si no existiera
    try:
        geo_client.obtener_planta(tratamiento.planta_id, credenciales.credentials)
    except HTTPException as error:
        if error.status_code == status.HTTP_404_NOT_FOUND:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Tratamiento no encontrado")
        raise   # cualquier otro error se devuelve tal cual

    # El trabajador solo borra lo que ha apuntado él. El encargado y el admin, cualquiera
    if usuario.rol == Rol.TRABAJADOR and tratamiento.autor_id != usuario.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Solo puedes borrar tus propias anotaciones")

    db.delete(tratamiento)
    db.commit()
