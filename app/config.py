import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://app:changeme@localhost:5433/amir_kamaletdinov")
DB_SCHEMA = os.getenv("DB_SCHEMA", "amir_kamaletdinov")
APP_PORT = int(os.getenv("APP_PORT", "8080"))
