from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    APP_NAME: str = "DOPS India — Disease Outbreak Prediction System"
    APP_ENV: str = "development"
    SECRET_KEY: str = "change-this-secret-key-in-production-32chars"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    DATABASE_URL: str = "mysql+pymysql://root:@localhost:3306/disease_outbreak_db"
    REDIS_URL: str = "redis://localhost:6379/0"

    OPENWEATHER_API_KEY: str = ""
    TWITTER_BEARER_TOKEN: str = ""

    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "noreply@diseaseoutbreak.in"

    MLFLOW_TRACKING_URI: str = "http://localhost:5000"
    FRONTEND_URL: str = "http://localhost:3000"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()


# Central disease registry: add or update diseases here
DISEASES_CONFIG = [
    {
        "id": 1,
        "slug": "malaria",
        "name": "Malaria",
        "transmission_type": "Vector-borne (Anopheles mosquito)",
        "incubation_days": 10,
        "description": "Parasitic disease caused by Plasmodium species",
        "color": "#1a5276",
        "template_profile": {"base": (85, 240), "death_rate": 0.012, "hosp_rate": 0.12},
    },
    {
        "id": 2,
        "slug": "cholera",
        "name": "Cholera",
        "transmission_type": "Waterborne (Vibrio cholerae)",
        "incubation_days": 2,
        "description": "Acute diarrheal infection caused by ingestion of contaminated water/food",
        "color": "#2ecc71",
        "template_profile": {"base": (15, 85), "death_rate": 0.024, "hosp_rate": 0.22},
    },
    {
        "id": 3,
        "slug": "dengue",
        "name": "Dengue",
        "transmission_type": "Vector-borne (Aedes aegypti mosquito)",
        "incubation_days": 5,
        "description": "Viral illness transmitted by Aedes mosquitoes, peaking during monsoon and post-monsoon periods",
        "color": "#e74c3c",
        "template_profile": {"base": (45, 190), "death_rate": 0.015, "hosp_rate": 0.18},
    },
    {
        "id": 4,
        "slug": "chikungunya",
        "name": "Chikungunya",
        "transmission_type": "Vector-borne (Aedes mosquito)",
        "incubation_days": 4,
        "description": "Viral disease transmitted by Aedes mosquitoes causing acute fever and severe joint pain",
        "color": "#9b59b6",
        "template_profile": {"base": (30, 140), "death_rate": 0.004, "hosp_rate": 0.10},
    },
    {
        "id": 5,
        "slug": "typhoid",
        "name": "Typhoid",
        "transmission_type": "Waterborne / Foodborne (Salmonella Typhi)",
        "incubation_days": 10,
        "description": "Systemic bacterial infection spread through contaminated water and food",
        "color": "#e67e22",
        "template_profile": {"base": (40, 160), "death_rate": 0.010, "hosp_rate": 0.16},
    },
]
