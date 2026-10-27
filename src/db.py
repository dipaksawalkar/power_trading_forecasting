"""Database connection shared by the scripts that run as modules (python -m src.xxx)."""
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

load_dotenv()

TABLE_NAME = "market_weather_15min"        # raw merged data (written by to_database.py)
CLEAN_TABLE = "clean_data"                 # cleaned data (written by preprocess.py)

engine = create_engine(URL.create(
    "mysql+pymysql",
    username=os.getenv("MYSQL_USER"),
    password=os.getenv("MYSQL_PASSWORD"),
    host=os.getenv("MYSQL_HOST", "localhost"),
    port=int(os.getenv("MYSQL_PORT", "3306")),
    database=os.getenv("MYSQL_DATABASE"),
))