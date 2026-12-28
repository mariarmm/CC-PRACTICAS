import httpx
from fastapi import HTTPException, status

from .config import GEO_SERVICE_URL

# geo_client.py --> habla con geo-service por HTTP

# Función que pide una planta a geo-service. Devuelve sus datos si existe y el usuario tiene acceso
def obtener_planta(planta_id: int, token: str) -> dict:

    try:
        # Reenvía el token del usuario, geo-service decide quien puede ver la planta
        # Sin timeout, si geo-service se bloquea, este servicio se quedaría esperando
        respuesta = httpx.get(
            f"{GEO_SERVICE_URL}/plantas/{planta_id}",
            headers={"Authorization": f"Bearer {token}"},
            timeout=5,
        )

    # geo-service está caído o tarda demasiado
    except httpx.RequestError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "El servicio geográfico no está disponible")

    # No existe o pertenece a otra finca
    if respuesta.status_code == 404:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Planta no encontrada")

    # Cualquier otra respuesta inesperada de geo-service
    if respuesta.status_code != 200:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "El servicio geográfico no está disponible")

    return respuesta.json()