from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models, schemas
from .database import Base, engine, get_db
from .dependencies import UsuarioToken, get_usuario_actual, requiere_roles
from .importacion import ArchivoNoValido, leer_csv
from .roles import Rol

# Tamaño máximo del archivo de plantas
MAX_BYTES_CSV = 1024 * 1024

# Funcion que se ejecuta al arrancar la app
@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


# Crea la app
app = FastAPI(title="AgroTrace - Servicio geográfico", lifespan=lifespan)

# Cuando llegue una peticion GET a /health ejecuta esta funcion
@app.get("/health")
def health():
    return {"status": "ok"}


# Función auxiliar que busca una parcela y comprueba que el usuario tiene acceso a ella
def obtener_parcela(parcela_id: int, db: Session, usuario: UsuarioToken) -> models.Parcela:

    parcela = db.get(models.Parcela, parcela_id)

    # El admin accede a todas, el encargado a las suyas y el trabajador a las de su encargado
    permitido = parcela is not None and (
        usuario.rol == Rol.ADMIN
        or (usuario.rol == Rol.ENCARGADO and parcela.propietario_id == usuario.id)
        or (usuario.rol == Rol.TRABAJADOR and parcela.propietario_id == usuario.encargado_id)
    )

    # Mismo error si no existe o si es de otro
    if not permitido:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Parcela no encontrada")

    return parcela


# Endpoint para registrar una parcela
@app.post(
    "/parcelas",
    response_model=schemas.ParcelaOut,
    status_code=status.HTTP_201_CREATED,
)
def crear_parcela(datos: schemas.ParcelaIn, db: Session = Depends(get_db), usuario: UsuarioToken = Depends(requiere_roles(Rol.ADMIN, Rol.ENCARGADO)),):

    # Crea un objeto Parcela en memoria
    parcela = models.Parcela(
        nombre=datos.nombre,
        descripcion=datos.descripcion,
        propietario_id=usuario.id,  # se obtiene del token
    )
    db.add(parcela)

    db.commit() # Ejecuta el INSERT
    db.refresh(parcela) # Recarga el objeto desde la BD para obtener el id

    return parcela # Devuelve el objeto


# Endpoint para listar las parcelas
@app.get("/parcelas", response_model=list[schemas.ParcelaOut])
def listar_parcelas(db: Session = Depends(get_db),usuario: UsuarioToken = Depends(get_usuario_actual),):

    # Consulta para obtener las parcelas registradas
    consulta = select(models.Parcela).order_by(models.Parcela.id)

    if usuario.rol == Rol.ENCARGADO:

        # El encargado solo puede visualizar sus parcelas
        consulta = consulta.where(models.Parcela.propietario_id == usuario.id)

    elif usuario.rol == Rol.TRABAJADOR:

        # Un trabajador ve las parcelas de su encargado
        consulta = consulta.where(models.Parcela.propietario_id == usuario.encargado_id)
        
    # El admin ve todas las parcelas

    return db.scalars(consulta).all()


# Endpoint para listar las plantas de una parcela
@app.get("/parcelas/{parcela_id}/plantas", response_model=list[schemas.PlantaOut])
def listar_plantas(parcela_id: int, db: Session = Depends(get_db), usuario: UsuarioToken = Depends(get_usuario_actual),):

    # Si el usuario no tiene acceso a la parcela, lanza un 404 y no se sigue ejecutando
    parcela = obtener_parcela(parcela_id, db, usuario)

    consulta = (
        select(models.Planta)
        .where(models.Planta.parcela_id == parcela.id)
        .order_by(models.Planta.id)
    )

    return db.scalars(consulta).all()


# Endpoint para consultar una parcela
@app.get("/parcelas/{parcela_id}", response_model=schemas.ParcelaOut)
def consultar_parcela(parcela_id: int, db: Session = Depends(get_db), usuario: UsuarioToken = Depends(get_usuario_actual),):
    return obtener_parcela(parcela_id, db, usuario)


# Endpoint para consultar una planta
@app.get("/plantas/{planta_id}", response_model=schemas.PlantaOut)
def consultar_planta(planta_id: int, db: Session = Depends(get_db), usuario: UsuarioToken = Depends(get_usuario_actual),):

    planta = db.get(models.Planta, planta_id)

    if planta is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Planta no encontrada")

    # El acceso a una planta depende del acceso a su parcela
    try:
        obtener_parcela(planta.parcela_id, db, usuario)
    except HTTPException:
        # Mismo mensaje que si no existiera la planta
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Planta no encontrada")

    return planta


# Endpoint para importar plantas desde un CSV
# El archivo y el id de la parcela llegan como formulario (multipart/form-data), no como JSON
@app.post(
    "/plantas/importar",
    response_model=schemas.ImportacionOut,
    status_code=status.HTTP_201_CREATED,
)
def importar_plantas(parcela_id: int = Form(), archivo: UploadFile = File(), db: Session = Depends(get_db), usuario: UsuarioToken = Depends(requiere_roles(Rol.ADMIN, Rol.ENCARGADO)),):

    parcela = obtener_parcela(parcela_id, db, usuario)

    # Si lee un byte más del máximo, el archivo es demasiado grande
    contenido = archivo.file.read(MAX_BYTES_CSV + 1)
    if len(contenido) > MAX_BYTES_CSV:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "El archivo no puede superar 1 MB")

    try:
        plantas, errores = leer_csv(contenido)
    except ArchivoNoValido as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, {"mensaje": str(e), "errores": []})

    # Comprueba qué códigos ya existen en la parcela
    existentes = set(db.scalars(select(models.Planta.codigo).where(models.Planta.parcela_id == parcela.id)))
    for planta in plantas:
        if planta["codigo"] in existentes:
            errores.append({"fila": planta["fila"], "error": f"el código {planta['codigo']} ya existe en la parcela"})

    # Si hay algún error no se guarda ninguna planta
    if errores:
        errores.sort(key=lambda e: e["fila"])
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            {"mensaje": "No se ha importado ninguna planta", "errores": errores},
        )

    db.add_all(
        models.Planta(
            parcela_id=parcela.id,
            codigo=p["codigo"],
            especie=p["especie"],
            latitud=p["latitud"],
            longitud=p["longitud"],
        )
        for p in plantas
    )
    try:
        db.commit() # Todos los INSERT van en la misma transacción

    # Solo ocurre si otra petición guarda los mismos códigos justo a la vez
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Algún código ya existe en la parcela")

    return {"parcela_id": parcela.id, "importadas": len(plantas)}