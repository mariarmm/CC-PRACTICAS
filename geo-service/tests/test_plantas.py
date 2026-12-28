import pytest
from sqlalchemy.exc import IntegrityError

from app import models
from app.database import SessionLocal

# Reutiliza la función que fabrica la cabecera con el token
from test_parcelas import PARCELA, auth


# Función auxiliar: crea una parcela y devuelve su id
def crear_parcela(client, user_id=1):
    r = client.post("/parcelas", json=PARCELA, headers=auth(user_id=user_id))
    assert r.status_code == 201
    return r.json()["id"]


# Función auxiliar: guarda una planta directamente en la BD
def crear_planta(parcela_id, codigo="P-001", especie=None):
    with SessionLocal() as db:
        planta = models.Planta(parcela_id=parcela_id, codigo=codigo, especie=especie, latitud=37.7796, longitud=-3.7849)
        db.add(planta)
        db.commit()
        return planta.id


# Sin token no se puede consultar nada
def test_plantas_sin_token(client):
    assert client.get("/parcelas/1/plantas").status_code == 401
    assert client.get("/plantas/1").status_code == 401


# Solo se listan las plantas de la parcela indicada
def test_listar_plantas_de_una_parcela(client):
    parcela, otra = crear_parcela(client), crear_parcela(client)
    crear_planta(parcela, "P-001", "Almendro")
    crear_planta(parcela, "P-002")
    crear_planta(otra, "P-001")

    r = client.get(f"/parcelas/{parcela}/plantas", headers=auth())
    assert r.status_code == 200
    assert [p["codigo"] for p in r.json()] == ["P-001", "P-002"]

    # La especie es opcional
    assert [p["especie"] for p in r.json()] == ["Almendro", None]


# Una parcela sin plantas devuelve una lista vacía, no un error
def test_listar_parcela_sin_plantas(client):
    r = client.get(f"/parcelas/{crear_parcela(client)}/plantas", headers=auth())
    assert r.status_code == 200
    assert r.json() == []


# Se obtienen los datos de una planta, incluida su parcela
def test_consultar_planta(client):
    parcela = crear_parcela(client)
    planta = crear_planta(parcela)

    r = client.get(f"/plantas/{planta}", headers=auth())
    assert r.status_code == 200
    assert r.json() == {
        "id": planta, "parcela_id": parcela, "codigo": "P-001",
        "especie": None, "latitud": 37.7796, "longitud": -3.7849,
    }


# Comprueba quién puede ver la parcela del encargado 1 y sus plantas
@pytest.mark.parametrize("usuario, esperado", [
    ({"user_id": 1}, 200),                                          # su encargado
    ({"user_id": 2}, 404),                                          # otro encargado
    ({"user_id": 5, "rol": "trabajador", "encargado_id": 1}, 200),  # trabajador suyo
    ({"user_id": 6, "rol": "trabajador", "encargado_id": 2}, 404),  # trabajador de otro
    ({"user_id": 9, "rol": "admin"}, 200),                          # admin
])
def test_acceso_segun_usuario(client, usuario, esperado):
    parcela = crear_parcela(client, user_id=1)
    planta = crear_planta(parcela)

    assert client.get(f"/parcelas/{parcela}/plantas", headers=auth(**usuario)).status_code == esperado
    assert client.get(f"/plantas/{planta}", headers=auth(**usuario)).status_code == esperado


# Ids que no existen
def test_no_existe(client):
    assert client.get("/parcelas/999/plantas", headers=auth()).status_code == 404
    assert client.get("/plantas/999", headers=auth()).status_code == 404


# Una planta ajena da la misma respuesta que una que no existe
def test_planta_ajena_no_se_distingue(client):
    planta = crear_planta(crear_parcela(client, user_id=1))

    ajena = client.get(f"/plantas/{planta}", headers=auth(user_id=2))
    inexistente = client.get("/plantas/999", headers=auth(user_id=2))
    assert ajena.json() == inexistente.json()


# El código no se puede repetir dentro de una parcela
def test_codigo_repetido_en_la_misma_parcela(client):
    parcela = crear_parcela(client)
    crear_planta(parcela, "P-001")
    with pytest.raises(IntegrityError):
        crear_planta(parcela, "P-001")


# Se obtienen los datos de una parcela concreta
def test_consultar_parcela(client):
    parcela = crear_parcela(client)
    r = client.get(f"/parcelas/{parcela}", headers=auth())
    assert r.json() == {"id": parcela, **PARCELA, "propietario_id": 1}

    assert client.get("/parcelas/999", headers=auth()).status_code == 404
    assert client.get(f"/parcelas/{parcela}").status_code == 401