from pydantic import BaseModel


class WeatherOut(BaseModel):
    city: str
    temperature: float
    feels_like: float
    humidity: int
    description: str
    icon: str
    wind_speed: float