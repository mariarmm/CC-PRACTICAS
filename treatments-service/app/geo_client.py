import httpx
from fastapi import HTTPException, status

from .config import GEO_SERVICE_URL

# geo_client.py --> habla con geo-service por HTTP


# Ruta es lo que se pide (por ejemplo, "/plantas/1") y mensaje_404 el error si no se encuentra
def consultar_geo(ruta: str, token: str, mensaje_404: str) -> dict:

    try:
        # Reenvía el token del usuario, geo-service decide quien puede ver la planta
        # Sin timeout, si geo-service se bloquea, este servicio se quedaría esperando
        respuesta = httpx.get(
            f"{GEO_SERVICE_URL}{ruta}",  # NUEVO: ruta
            headers={"Authorization": f"Bearer {token}"},
            timeout=5,
        )

    # geo-service está caído o tarda demasiado
    except httpx.RequestError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "El servicio geográfico no está disponible")

    # No existe o pertenece a otra finca
    if respuesta.status_code == 404:
        raise HTTPException(status.HTTP_404_NOT_FOUND, mensaje_404)  # NUEVO: mensaje_404

    # Cualquier otra respuesta inesperada de geo-service
    if respuesta.status_code != 200:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "El servicio geográfico no está disponible")

    return respuesta.json()


# Función que pide una planta a geo-service. Devuelve sus datos si existe y el usuario tiene acceso
def obtener_planta(planta_id: int, token: str) -> dict:
    return consultar_geo(f"/plantas/{planta_id}", token, "Planta no encontrada")


# Función que pide una parcela a geo-service. Devuelve sus datos si existe y el usuario tiene acceso
def obtener_parcela(parcela_id: int, token: str) -> dict:
    return consultar_geo(f"/parcelas/{parcela_id}", token, "Parcela no encontrada")