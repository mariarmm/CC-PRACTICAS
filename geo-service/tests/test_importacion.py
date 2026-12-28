from pathlib import Path

import pytest

# Reutiliza las funciones auxiliares de los otros tests
from test_parcelas import auth
from test_plantas import crear_parcela, crear_planta

CSV = "codigo,especie,latitud,longitud\nP-001,Almendro,37.1,-3.1\nP-002,,37.2,-3.2\n"


# Función auxiliar: envía un CSV al endpoint
def importar(client, parcela_id, contenido=CSV, **usuario):
    if isinstance(contenido, str):
        contenido = contenido.encode()
    return client.post(
        "/plantas/importar",
        data={"parcela_id": parcela_id},
        files={"archivo": ("plantas.csv", contenido, "text/csv")},
        headers=auth(**usuario),
    )


# Función auxiliar: devuelve las plantas guardadas en una parcela
def plantas(client, parcela_id):
    return client.get(f"/parcelas/{parcela_id}/plantas", headers=auth(rol="admin")).json()


# Importación correcta
def test_importar(client):
    parcela = crear_parcela(client)
    r = importar(client, parcela)

    assert r.status_code == 201
    assert r.json() == {"parcela_id": parcela, "importadas": 2}

    guardadas = plantas(client, parcela)
    assert [(p["codigo"], p["especie"], p["latitud"], p["longitud"]) for p in guardadas] == [
        ("P-001", "Almendro", 37.1, -3.1),
        ("P-002", None, 37.2, -3.2),
    ]


# El archivo de ejemplo del repositorio funciona
def test_archivo_de_ejemplo(client):
    ejemplo = Path(__file__).parent.parent / "ejemplos" / "plantas.csv"
    r = importar(client, crear_parcela(client), ejemplo.read_bytes())
    assert r.status_code == 201
    assert r.json()["importadas"] == 5


# La columna especie se puede omitir
def test_sin_columna_especie(client):
    assert importar(client, crear_parcela(client), "codigo,latitud,longitud\nP-001,37,-3\n").status_code == 201


# CSV guardado con Excel en español
def test_csv_de_excel(client):
    parcela = crear_parcela(client)
    contenido = "Codigo;Especie;Latitud;Longitud\r\nP-001;Vid;37,5;-3,5\r\n;;;\r\n".encode("utf-8-sig")

    assert importar(client, parcela, contenido).status_code == 201
    assert plantas(client, parcela)[0]["latitud"] == 37.5


# Una fila incorrecta impide guardar también las correctas
def test_un_error_no_importa_nada(client):
    parcela = crear_parcela(client)
    r = importar(client, parcela, "codigo,latitud,longitud\nP-001,37,-3\nP-002,95,abc\n")

    assert r.status_code == 422
    # Indica la línea del archivo y todos sus errores
    assert [e["fila"] for e in r.json()["detail"]["errores"]] == [3, 3]
    assert plantas(client, parcela) == []


# Distintas filas incorrectas
@pytest.mark.parametrize("fila", [
    ",37,-3",               # sin código
    "P-001,,-3",            # sin latitud
    "P-001,37",             # falta una columna
    "P-001,nan,-3",         # float() lo acepta, pero no es una coordenada
    "P-001,37,-181",        # fuera de rango
    "P-001,37,77,-3,78",    # decimales con coma en un CSV separado por comas
    "X" * 51 + ",37,-3",    # código demasiado largo
])
def test_filas_incorrectas(client, fila):
    r = importar(client, crear_parcela(client), f"codigo,latitud,longitud\n{fila}\n")
    assert r.status_code == 422
    assert r.json()["detail"]["errores"][0]["fila"] == 2


# Archivos que no se pueden leer
@pytest.mark.parametrize("contenido", [
    b"",                                    # vacío
    b"codigo,latitud,longitud\n",           # solo la cabecera
    b"codigo,latitud\nP-001,37\n",          # falta una columna obligatoria
    b"\xff\xfe\x00\x01",                    # no es texto
    b"codigo,latitud,longitud\nP\x00,37,-3\n",
])
def test_archivo_no_valido(client, contenido):
    assert importar(client, crear_parcela(client), contenido).status_code == 422


# Códigos repetidos dentro del archivo
def test_codigo_repetido_en_el_archivo(client):
    r = importar(client, crear_parcela(client), "codigo,latitud,longitud\nP-001,37,-3\nP-001,38,-3\n")
    assert r.status_code == 422
    assert "repetido" in r.json()["detail"]["errores"][0]["error"]


# Códigos que ya estaban en la parcela
def test_codigo_ya_existente(client):
    parcela = crear_parcela(client)
    crear_planta(parcela, "P-002")

    r = importar(client, parcela)
    assert r.status_code == 422
    assert r.json()["detail"]["errores"] == [{"fila": 3, "error": "el código P-002 ya existe en la parcela"}]
    assert len(plantas(client, parcela)) == 1


# Archivo de más de 1 MB
def test_archivo_demasiado_grande(client):
    assert importar(client, crear_parcela(client), b"x" * (1024 * 1024 + 1)).status_code == 413


# Quién puede importar en la parcela del encargado 1
@pytest.mark.parametrize("usuario, esperado", [
    ({"user_id": 1}, 201),                                          # su encargado
    ({"user_id": 9, "rol": "admin"}, 201),                          # admin
    ({"user_id": 2}, 404),                                          # otro encargado
    ({"user_id": 5, "rol": "trabajador", "encargado_id": 1}, 403),  # un trabajador solo consulta
])
def test_permisos_importar(client, usuario, esperado):
    assert importar(client, crear_parcela(client, user_id=1), **usuario).status_code == esperado


# Sin token
def test_importar_sin_token(client):
    r = client.post("/plantas/importar", data={"parcela_id": 1}, files={"archivo": ("p.csv", b"x")})
    assert r.status_code == 401