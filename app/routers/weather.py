# app/routers/weather.py
import httpx
from fastapi import APIRouter, HTTPException, Query
import unicodedata

from app.config import settings
from app.models.weather import WeatherOut

router = APIRouter(prefix="/weather", tags=["weather"])

def _strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )

async def _fetch_weather(params: dict) -> WeatherOut:
    if not settings.openweather_api_key:
        raise HTTPException(status_code=500, detail="OPENWEATHER_API_KEY não configurada")

    params = {
        **params,
        "appid": settings.openweather_api_key,
        "units": "metric",
        "lang": "pt_br",
    }

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(f"{settings.openweather_api_url}/weather", params=params)
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="Falha ao contatar o serviço de clima")

    if resp.status_code == 404:
        raise HTTPException(status_code=404, detail="Cidade não encontrada")
    if resp.status_code == 401:
        # Não expõe detalhes da chave ao cliente
        raise HTTPException(status_code=502, detail="Erro de autenticação com o serviço de clima")
    if resp.status_code != 200:
        raise HTTPException(status_code=502, detail="Erro no serviço de clima")

    data = resp.json()
    return WeatherOut(
        city=data["name"],
        temperature=data["main"]["temp"],
        feels_like=data["main"]["feels_like"],
        humidity=data["main"]["humidity"],
        description=data["weather"][0]["description"],
        icon=data["weather"][0]["icon"],
        wind_speed=data["wind"]["speed"],
    )


@router.get("", response_model=WeatherOut)
async def weather_by_city(city: str = Query(..., min_length=2)):
    # "São José dos Campos/SP" -> "São José dos Campos"
    name = city.split("/")[0].split(",")[0].strip()

    candidates = []
    for c in (f"{name},BR", f"{_strip_accents(name)},BR", name, _strip_accents(name)):
        if c not in candidates:
            candidates.append(c)

    for c in candidates:
        try:
            return await _fetch_weather({"q": c})
        except HTTPException as e:
            if e.status_code != 404:
                raise  # só continua tentando se for "não encontrada"

    raise HTTPException(status_code=404, detail="Cidade não encontrada")


@router.get("/coords", response_model=WeatherOut)
async def weather_by_coords(lat: float = Query(..., ge=-90, le=90), lon: float = Query(..., ge=-180, le=180)):
    return await _fetch_weather({"lat": lat, "lon": lon})