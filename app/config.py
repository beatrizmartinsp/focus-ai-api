from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "mysql+pymysql://focus:focus@localhost:3306/focus_ai"
    openweather_api_key: str = ""
    openweather_api_url: str = "https://api.openweathermap.org/data/2.5"

    # Assistente IA (via OpenRouter)
    openrouter_api_key: str = ""
    openrouter_api_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "anthropic/claude-opus-5.5"
    ai_reasoning_effort: str = "medium"  # low | medium | high

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()
