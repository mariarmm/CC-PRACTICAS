from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models, schemas, security
from .database import Base, engine, get_db
from .roles import Rol
from .dependencies import get_usuario_actual, requiere_roles

# Funcion que se ejecuta al arrancar la app
@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine) # mira todos los modelos que heredan de Base y crea sus tablas si no existen
    yield


# Crea la app
app = FastAPI(title="AgroTrace - Servicio de autenticacion", lifespan=lifespan)

# Cuando llegue una peticion GET a /health ejecuta esta funcion
@app.get("/health")
def health():
    return {"status": "ok"}



# Endpoint de registro de usuario
@app.post(
    "/auth/register",
    response_model=schemas.UsuarioOut,  # Filtra la respuesta, para evitar que se muestre password_hash
    status_code=status.HTTP_201_CREATED,
)
# FastAPI lee el JSON del cuerpo y lo valida. Si los datos no cumplen el formato, no se ejecuta la función
# FastAPI llama a get_db para obtener la sesion y la cierra al terminar
def register(datos: schemas.RegisterIn, db: Session = Depends(get_db)):

    # Crea un objeto Usuario en memoria
    usuario = models.Usuario(
        email=datos.email.lower(),
        nombre=datos.nombre,

        #contraseña se convierte en hash antes de guardarla
        password_hash=security.hash_password(datos.password),

        rol = Rol.ENCARGADO.value,  # el endpoint público siempre crea encargados
    )
    db.add(usuario)
    try:
        db.commit() # Ejecuta el INSERT

    #Si el email ya existe, BD lanza IntegrityError por la restriccion unique
    except IntegrityError: 

        db.rollback() # Deshace la transaccion fallida
        raise HTTPException(status.HTTP_409_CONFLICT, "El email ya está registrado")
    
    db.refresh(usuario) # Recarga el objeto desde la BD para obtener el id

    return usuario # Devuelve el objeto 



# Endpoint de login
@app.post("/auth/login", response_model=schemas.TokenOut)
def login(datos: schemas.LoginIn, db: Session = Depends(get_db)):

    usuario = db.scalar(
        # Consulta para comprobar si el usuario está registrado
        select(models.Usuario).where(models.Usuario.email == datos.email.lower())
    )

    # Si no existe o la contraseña no es correcta
    if usuario is None or not security.verify_password(datos.password, usuario.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenciales incorrectas")

    # Devuelve el token con el id y el email
    return schemas.TokenOut(access_token=security.create_token(usuario.id, usuario.email, usuario.rol, usuario.encargado_id))


# Endpoint que devuelve los datos del dueño del token
@app.get("/auth/me", response_model=schemas.UsuarioOut)
def me(usuario: models.Usuario = Depends(get_usuario_actual)):
    return usuario


# Endpoint para que un encargado cree un trabajador
@app.post("/auth/trabajadores", response_model=schemas.UsuarioOut, status_code=status.HTTP_201_CREATED,)
# Reutiliza RegisterIn porque los datos de entrada son los mismos que en el registro
# requiere_roles comprueba el token y el rol antes de ejecutar la función
def crear_trabajador(datos: schemas.RegisterIn, db: Session = Depends(get_db), encargado: models.Usuario = Depends(requiere_roles(Rol.ENCARGADO)),):

    trabajador = models.Usuario(
        email=datos.email.lower(),
        nombre=datos.nombre,
        password_hash=security.hash_password(datos.password),
        rol=Rol.TRABAJADOR.value,   # lo fija el servidor, no el cliente
        encargado_id=encargado.id,  # se obtiene del token
    )
    db.add(trabajador)
    try:
        db.commit()

    # El email es único entre todos los usuarios, sean encargados o trabajadores
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "El email ya está registrado")

    db.refresh(trabajador)

    return trabajador


# Endpoint para listar los trabajadores
@app.get("/auth/trabajadores", response_model=list[schemas.UsuarioOut])
def listar_trabajadores(db: Session = Depends(get_db), usuario: models.Usuario = Depends(requiere_roles(Rol.ADMIN, Rol.ENCARGADO)),):

    consulta = (
        select(models.Usuario)
        .where(models.Usuario.rol == Rol.TRABAJADOR.value)
        .order_by(models.Usuario.id)
    )

    # El encargado solo ve a los suyos. El admin los ve todos
    if usuario.rol == Rol.ENCARGADO.value:
        consulta = consulta.where(models.Usuario.encargado_id == usuario.id)

    return db.scalars(consulta).all()


# Endpoint para borrar un trabajador
# 204 significa que ha ido bien y que la respuesta no lleva cuerpo
@app.delete("/auth/trabajadores/{trabajador_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_trabajador(trabajador_id: int, db: Session = Depends(get_db), usuario: models.Usuario = Depends(requiere_roles(Rol.ADMIN, Rol.ENCARGADO)),):

    trabajador = db.get(models.Usuario, trabajador_id)

    # Se comprueba el rol para que no se pueda borrar a un encargado o a un admin
    existe = trabajador is not None and trabajador.rol == Rol.TRABAJADOR.value

    # El admin puede borrar a cualquier trabajador y el encargado solo a los suyos
    permitido = existe and (usuario.rol == Rol.ADMIN.value or trabajador.encargado_id == usuario.id)

    # Mismo error si no existe o si es de otro encargado
    if not permitido:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Trabajador no encontrado")

    db.delete(trabajador)
    db.commit()
