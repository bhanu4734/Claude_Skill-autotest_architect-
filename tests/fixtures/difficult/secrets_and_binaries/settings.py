import os

DB_PASSWORD = os.environ.get("DB_PASSWORD")
SECRET_KEY = os.getenv("SECRET_KEY", "dev")
DEBUG = False
