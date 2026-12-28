import jwt

from app import models, security
from app.database import SessionLocal

# Usuarios de prueba
ANA = {"email": "ana@example.com", "nombre": "Ana", "password": "supersecreta1"}
LUIS = {"email": "luis@example.com", "nombre": "Luis", "password": "supersecreta2"}
PEPE = {"email": "pepe@example.com", "nombre": "Pepe", "password": "supersecreta3"}


# Función auxiliar: inicia sesión y devuelve la cabecera Authorization con el token
def login(client, usuario):
    r = client.post("/auth/login", json={"email": usuario["email"], "password": usuario["password"]})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# Función auxiliar: registra a un encargado y devuelve su cabecera
def encargado(client, usuario=ANA):
    assert client.post("/auth/register", json=usuario).status_code == 201
    return login(client, usuario)


# Función auxiliar: crea un admin directamente en la BD
def admin(client):
    datos = {"email": "admin@example.com", "password": "supersecreta9"}
    with SessionLocal() as db:
        db.add(models.Usuario(email=datos["email"], nombre="Admin", password_hash=security.hash_password(datos["password"]), rol="admin"))
        db.commit()
    return login(client, datos)


# Un encargado crea un trabajador, que queda asociado a él
def test_encargado_crea_trabajador(client):
    cab = encargado(client)
    r = client.post("/auth/trabajadores", json=PEPE, headers=cab)

    assert r.status_code == 201
    assert r.json()["rol"] == "trabajador"
    assert r.json()["encargado_id"] == client.get("/auth/me", headers=cab).json()["id"]
    assert "password" not in r.json() and "password_hash" not in r.json()


# El token del trabajador lleva su encargado_id
def test_token_del_trabajador_incluye_encargado(client):
    creado = client.post("/auth/trabajadores", json=PEPE, headers=encargado(client)).json()

    token = login(client, PEPE)["Authorization"].removeprefix("Bearer ")
    datos = jwt.decode(token, "secreto-de-tests", algorithms=["HS256"])
    assert datos["rol"] == "trabajador"
    assert datos["encargado_id"] == creado["encargado_id"]


# El cliente no puede elegir el rol ni el encargado
def test_crear_ignora_rol_y_encargado(client):
    cab = encargado(client)
    r = client.post("/auth/trabajadores", json={**PEPE, "rol": "admin", "encargado_id": 99}, headers=cab)
    assert r.json()["rol"] == "trabajador"
    assert r.json()["encargado_id"] != 99


# No se puede repetir un email ya registrado
def test_crear_email_duplicado(client):
    cab = encargado(client)
    assert client.post("/auth/trabajadores", json={**PEPE, "email": ANA["email"]}, headers=cab).status_code == 409


# Sin token no se puede usar ninguno de los tres endpoints
def test_sin_token(client):
    assert client.post("/auth/trabajadores", json=PEPE).status_code == 401
    assert client.get("/auth/trabajadores").status_code == 401
    assert client.delete("/auth/trabajadores/1").status_code == 401


# Un trabajador no puede gestionar trabajadores
def test_trabajador_sin_permiso(client):
    creado = client.post("/auth/trabajadores", json=PEPE, headers=encargado(client)).json()
    cab = login(client, PEPE)

    assert client.post("/auth/trabajadores", json=LUIS, headers=cab).status_code == 403
    assert client.get("/auth/trabajadores", headers=cab).status_code == 403
    assert client.delete(f"/auth/trabajadores/{creado['id']}", headers=cab).status_code == 403


# Cada encargado ve solo a sus trabajadores y el admin los ve todos
def test_listar(client):
    ana, luis = encargado(client, ANA), encargado(client, LUIS)
    client.post("/auth/trabajadores", json=PEPE, headers=ana)

    assert [t["email"] for t in client.get("/auth/trabajadores", headers=ana).json()] == [PEPE["email"]]
    assert client.get("/auth/trabajadores", headers=luis).json() == []
    assert len(client.get("/auth/trabajadores", headers=admin(client)).json()) == 1


# Al borrar un trabajador, este ya no puede usar su token ni iniciar sesión
def test_borrar(client):
    ana = encargado(client)
    creado = client.post("/auth/trabajadores", json=PEPE, headers=ana).json()
    pepe = login(client, PEPE)

    assert client.delete(f"/auth/trabajadores/{creado['id']}", headers=ana).status_code == 204
    assert client.get("/auth/trabajadores", headers=ana).json() == []
    assert client.get("/auth/me", headers=pepe).status_code == 401
    assert client.post("/auth/login", json={"email": PEPE["email"], "password": PEPE["password"]}).status_code == 401


# Un encargado no puede borrar trabajadores de otro
def test_no_borra_trabajador_ajeno(client):
    ana, luis = encargado(client, ANA), encargado(client, LUIS)
    creado = client.post("/auth/trabajadores", json=PEPE, headers=ana).json()

    assert client.delete(f"/auth/trabajadores/{creado['id']}", headers=luis).status_code == 404
    assert len(client.get("/auth/trabajadores", headers=ana).json()) == 1


# El endpoint solo borra trabajadores: ni encargados ni ids inexistentes
def test_borrar_solo_trabajadores(client):
    ana = encargado(client)
    ana_id = client.get("/auth/me", headers=ana).json()["id"]

    assert client.delete(f"/auth/trabajadores/{ana_id}", headers=admin(client)).status_code == 404
    assert client.delete("/auth/trabajadores/999", headers=ana).status_code == 404


# El admin puede borrar a cualquier trabajador
def test_admin_borra(client):
    creado = client.post("/auth/trabajadores", json=PEPE, headers=encargado(client)).json()
    assert client.delete(f"/auth/trabajadores/{creado['id']}", headers=admin(client)).status_code == 204