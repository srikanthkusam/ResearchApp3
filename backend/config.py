from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    llama_cpp_base_url: str = "http://localhost:8080/v1"
    llama_cpp_api_key: str = "not-needed"
    model_name: str = "gpt-oss-20b"
    searxng_url: str = "https://search.home.sskcloud.com"

    model_config = {"env_file": ".env"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
