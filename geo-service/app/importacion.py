import csv
import io

# importacion.py --> lee el CSV de plantas y comprueba sus datos.

COLUMNAS_OBLIGATORIAS = {"codigo", "latitud", "longitud"}   # "especie" es opcional


# Error que afecta al archivo entero (no a una fila concreta)
class ArchivoNoValido(Exception):
    pass


# Función que convierte una coordenada a número y comprueba que está dentro de los límites
def leer_coordenada(texto: str, limite: int, decimal_con_coma: bool) -> float | None:

    if decimal_con_coma:
        texto = texto.replace(",", ".")

    try:
        valor = float(texto)
    except ValueError:
        return None

    return valor if -limite <= valor <= limite else None


# Función que lee el CSV. Devuelve las plantas correctas y la lista de errores por fila
def leer_csv(contenido: bytes) -> tuple[list[dict], list[dict]]:

    try:
        texto = contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ArchivoNoValido("El archivo debe ser un CSV en UTF-8")

    if "\x00" in texto:
        raise ArchivoNoValido("El archivo debe ser un CSV en UTF-8")

    # Excel en español separa las columnas con ";" y usa la coma para los decimales
    cabecera = texto.partition("\n")[0]
    separador = ";" if ";" in cabecera else ","

    # DictReader lee cada fila como un diccionario {columna: valor}
    lector = csv.DictReader(io.StringIO(texto, newline=""), delimiter=separador)

    plantas, errores = [], []
    codigos = set()     # códigos ya leídos, para detectar repetidos dentro del archivo

    try:
        # Quita espacios y mayúsculas de los nombres de las columnas
        lector.fieldnames = [c.strip().lower() for c in lector.fieldnames or []]

        faltan = COLUMNAS_OBLIGATORIAS - set(lector.fieldnames)
        if faltan:
            raise ArchivoNoValido(f"Faltan columnas: {', '.join(sorted(faltan))}")

        for fila in lector:

            # DictReader guarda en la clave None los valores que sobran.
            # Ocurre, por ejemplo, con decimales con coma en un CSV separado por comas
            sobran = fila.pop(None, None)

            valores = {columna: (valor or "").strip() for columna, valor in fila.items()}

            # Ignora las filas vacías que a veces deja Excel al final
            if not sobran and not any(valores.values()):
                continue

            codigo = valores["codigo"]
            especie = valores.get("especie", "")
            latitud = leer_coordenada(valores["latitud"], 90, separador == ";")
            longitud = leer_coordenada(valores["longitud"], 180, separador == ";")

            # Una fila puede tener varios errores y se devuelven todos
            problemas = []
            if sobran:
                problemas.append("tiene más columnas que la cabecera")
            if not 1 <= len(codigo) <= 50:
                problemas.append("el código debe tener entre 1 y 50 caracteres")
            elif codigo in codigos:
                problemas.append(f"el código {codigo} está repetido en el archivo")
            if len(especie) > 100:
                problemas.append("la especie no puede superar los 100 caracteres")
            if latitud is None:
                problemas.append("la latitud debe ser un número entre -90 y 90")
            if longitud is None:
                problemas.append("la longitud debe ser un número entre -180 y 180")

            codigos.add(codigo)

            # line_num es la línea del archivo, contando la cabecera como línea 1
            if problemas:
                errores += [{"fila": lector.line_num, "error": p} for p in problemas]
            else:
                plantas.append({
                    "fila": lector.line_num,
                    "codigo": codigo,
                    "especie": especie or None,
                    "latitud": latitud,
                    "longitud": longitud,
                })

    except csv.Error:
        raise ArchivoNoValido("El archivo no tiene un formato CSV correcto")

    if not plantas and not errores:
        raise ArchivoNoValido("El archivo no contiene ninguna planta")

    return plantas, errores