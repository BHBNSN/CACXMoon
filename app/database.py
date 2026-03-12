import os
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    MONGO_USER: str = ""
    MONGO_PASSWORD: str = ""
    MONGO_HOST: str = "localhost"
    MONGO_PORT: int = 27017
    MONGO_DB: str = "eve_moon_mining"
    MONGO_URL: str = ""
    JANICE_API_KEY: str = ""

    @property
    def database_url(self) -> str:
        if self.MONGO_URL:
            return self.MONGO_URL
        if self.MONGO_USER and self.MONGO_PASSWORD:
            return f"mongodb://{self.MONGO_USER}:{self.MONGO_PASSWORD}@{self.MONGO_HOST}:{self.MONGO_PORT}"
        return f"mongodb://{self.MONGO_HOST}:{self.MONGO_PORT}"

    class Config:
        env_file = ".env"

settings = Settings()

client = AsyncIOMotorClient(settings.database_url)
db = client[settings.MONGO_DB]

# Collections
col_id_mapping = db["id_mapping"]
col_ore_info = db["ore_info"]
col_moon_data = db["moon_data"]
col_prices = db["prices"]
col_systems = db["systems"]
col_constellations = db["constellations"]
col_regions = db["regions"]
col_map = db["map"]
col_structs = db["structs"]

# Create indexes for map
# col_map.create_index("system_id", unique=True)
# col_map.create_index("constellation_id")
# col_map.create_index("region_id")
