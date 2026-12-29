from datetime import date, datetime, timedelta, timezone

import httpx
import jwt
import pytest

# Anotación de prueba
HONGO = {"planta_id": 1, "tipo": "enfermedad", "descripcion": "Manchas de hongo en las hojas", "fecha": "2026-12-20"}


# Función auxiliar que devuelve la cabecera con un token
def auth(user_id=5, rol="trabajador", encargado_id=1, secreto="secreto-de-tests"):
    datos = {
        "sub": str(user_id), "email": f"usuario{user_id}@example.com", "rol": rol, "encargado_id": encargado_id,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
    }
    return {"Authorization": f"Bearer {jwt.encode(datos, secreto, algorithm='HS256')}"}


# Función auxiliar que crea una anotación y devuelve su id
def crear(client, **usuario):
    r = client.post("/tratamientos", json=HONGO, headers=auth(**usuario))
    assert r.status_code == 201
    return r.json()["id"]


# Sustituye la llamada HTTP a geo-service por una respuesta simulada
# Las plantas 1 y 2 existen y están en la parcela 10. Las demás devuelven 404
@pytest.fixture(autouse=True)
def geo(monkeypatch):
    peticiones = []

    def get_simulado(url, headers, timeout):
        peticiones.append({"url": url, "headers": headers})

        # La parcela 10 existe y las demás no
        if url.endswith("/parcelas/10"):
            return httpx.Response(200, json={"id": 10})
        if "/parcelas/" in url:
            return httpx.Response(404)

        # Las plantas 1 y 2 existen y las demás no
        planta_id = int(url.rsplit("/", 1)[1])
        if planta_id in (1, 2):
            return httpx.Response(200, json={"id": planta_id, "parcela_id": 10})
        return httpx.Response(404)

    monkeypatch.setattr(httpx, "get", get_simulado)
    return peticiones


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


# Se guarda la anotación con la parcela que indica geo-service y el autor del token
def test_crear(client):
    r = client.post("/tratamientos", json=HONGO, headers=auth(user_id=5))
    assert r.status_code == 201
    assert r.json() == {**HONGO, "id": 1, "parcela_id": 10, "producto": None, "dosis": None, "autor_id": 5}


# El cliente no puede elegir ni la parcela ni el autor
def test_crear_ignora_parcela_y_autor(client):
    r = client.post("/tratamientos", json={**HONGO, "parcela_id": 99, "autor_id": 99}, headers=auth(user_id=5))
    assert r.json()["parcela_id"] == 10
    assert r.json()["autor_id"] == 5


# Se pregunta a geo-service por la planta reenviando el token del usuario
def test_reenvia_el_token_a_geo(client, geo):
    cabecera = auth()
    client.post("/tratamientos", json=HONGO, headers=cabecera)
    assert geo == [{"url": "http://geo-de-prueba/plantas/1", "headers": cabecera}]


# Se admiten todos los tipos previstos
@pytest.mark.parametrize("tipo", ["tratamiento", "enfermedad", "necesita_tratamiento", "otro"])
def test_tipos(client, tipo):
    r = client.post("/tratamientos", json={**HONGO, "tipo": tipo}, headers=auth())
    assert r.status_code == 201
    assert r.json()["tipo"] == tipo


# Si no se indica la fecha, se usa la de hoy
def test_fecha_por_defecto(client):
    datos = {k: v for k, v in HONGO.items() if k != "fecha"}
    r = client.post("/tratamientos", json=datos, headers=auth())
    assert r.json()["fecha"] == datetime.now(timezone.utc).date().isoformat()


# Datos que no cumplen el formato
@pytest.mark.parametrize("cambio", [
    {"tipo": "inventado"},
    {"descripcion": ""},
    {"planta_id": 0},
    {"fecha": (date.today() + timedelta(days=10)).isoformat()},
])
def test_datos_incorrectos(client, cambio):
    assert client.post("/tratamientos", json={**HONGO, **cambio}, headers=auth()).status_code == 422


# Sin token, o con uno falso, ni siquiera se pregunta a geo-service
def test_sin_token_valido(client, geo):
    assert client.post("/tratamientos", json=HONGO).status_code == 401
    assert client.get("/plantas/1/historial").status_code == 401
    assert client.get("/plantas/1/historial", headers=auth(secreto="otro")).status_code == 401
    assert geo == []


# Planta que no existe o a la que no se tiene acceso
def test_planta_no_encontrada(client):
    assert client.post("/tratamientos", json={**HONGO, "planta_id": 99}, headers=auth()).status_code == 404
    assert client.get("/plantas/99/historial", headers=auth()).status_code == 404


# Si geo-service está caído se avisa con un 503 y no se guarda nada
def test_geo_no_disponible(client, monkeypatch):
    def caido(url, headers, timeout):
        raise httpx.ConnectError("caído")

    with monkeypatch.context() as m:
        m.setattr(httpx, "get", caido)
        assert client.post("/tratamientos", json=HONGO, headers=auth()).status_code == 503

    assert client.get("/plantas/1/historial", headers=auth()).json() == []


# Si geo-service falla por dentro también se devuelve un 503
def test_geo_responde_con_error(client, monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda url, headers, timeout: httpx.Response(500))
    assert client.post("/tratamientos", json=HONGO, headers=auth()).status_code == 503


# El historial solo contiene lo de esa planta, de lo más reciente a lo más antiguo
def test_historial(client):
    for planta_id, descripcion, fecha in [
        (1, "antiguo", "2026-10-01"),
        (1, "reciente", "2026-12-01"),
        (1, "intermedio", "2026-11-01"),
        (2, "otra planta", "2026-12-02"),
    ]:
        client.post("/tratamientos", json={**HONGO, "planta_id": planta_id, "descripcion": descripcion, "fecha": fecha}, headers=auth())

    r = client.get("/plantas/1/historial", headers=auth())
    assert r.status_code == 200
    assert [t["descripcion"] for t in r.json()] == ["reciente", "intermedio", "antiguo"]


# Una planta sin anotaciones devuelve una lista vacía
def test_historial_vacio(client):
    r = client.get("/plantas/1/historial", headers=auth())
    assert r.status_code == 200
    assert r.json() == []


# Se listan las anotaciones de todas las plantas de la parcela
def test_listar_por_parcela(client, geo):
    client.post("/tratamientos", json={**HONGO, "planta_id": 1, "fecha": "2026-12-01"}, headers=auth())
    client.post("/tratamientos", json={**HONGO, "planta_id": 2, "fecha": "2026-12-02"}, headers=auth())

    r = client.get("/tratamientos?parcelaId=10", headers=auth())
    assert r.status_code == 200
    assert [t["planta_id"] for t in r.json()] == [2, 1]
    assert geo[-1]["url"] == "http://geo-de-prueba/parcelas/10"


# Parcela sin acceso, falta el parámetro y sin token
def test_listar_por_parcela_errores(client):
    assert client.get("/tratamientos?parcelaId=99", headers=auth()).status_code == 404
    assert client.get("/tratamientos", headers=auth()).status_code == 422
    assert client.get("/tratamientos?parcelaId=10").status_code == 401


# Quién puede borrar lo que apuntó el trabajador 5
@pytest.mark.parametrize("usuario, esperado", [
    ({"user_id": 5}, 204),                                              # quien lo apuntó
    ({"user_id": 6}, 403),                                              # otro trabajador de la finca
    ({"user_id": 1, "rol": "encargado", "encargado_id": None}, 204),    # su encargado
    ({"user_id": 9, "rol": "admin", "encargado_id": None}, 204),        # admin
])
def test_borrar(client, usuario, esperado):
    tratamiento = crear(client, user_id=5)
    assert client.delete(f"/tratamientos/{tratamiento}", headers=auth(**usuario)).status_code == esperado

    # Solo desaparece del historial si se ha podido borrar
    historial = client.get("/plantas/1/historial", headers=auth()).json()
    assert len(historial) == (0 if esperado == 204 else 1)


# Una anotación de otra finca da la misma respuesta que una que no existe
def test_borrar_ajeno(client, monkeypatch):
    tratamiento = crear(client)

    # geo-service responde 404 porque el usuario no tiene acceso a la planta
    monkeypatch.setattr(httpx, "get", lambda url, headers, timeout: httpx.Response(404))
    encargado = auth(user_id=2, rol="encargado", encargado_id=None)

    ajeno = client.delete(f"/tratamientos/{tratamiento}", headers=encargado)
    inexistente = client.delete("/tratamientos/999", headers=encargado)
    assert ajeno.status_code == inexistente.status_code == 404
    assert ajeno.json() == inexistente.json()


# Sin geo-service no se puede comprobar el acceso, así que no se borra
def test_borrar_con_geo_caido(client, monkeypatch):
    tratamiento = crear(client)
    with monkeypatch.context() as m:
        m.setattr(httpx, "get", lambda url, headers, timeout: httpx.Response(500))
        assert client.delete(f"/tratamientos/{tratamiento}", headers=auth()).status_code == 503
    assert len(client.get("/plantas/1/historial", headers=auth()).json()) == 1


# Sin token no se puede borrar
def test_borrar_sin_token(client):
    assert client.delete(f"/tratamientos/{crear(client)}").status_code == 401