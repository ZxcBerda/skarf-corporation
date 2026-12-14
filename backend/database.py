"""Local SQLite setup shared by the terminal app and existing FastAPI app."""
import os
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
try:
    from .models.models import Base
except ImportError:  # Running the legacy API from backend/ as a script module.
    from models.models import Base

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_legacy_dir = Path(__file__).parent / "data"
if os.name == "nt":
    _user_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "SkarfNet" / "data"
else:
    _user_data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "skarfnet"
DATA_DIR = Path(os.environ.get("SKARFNET_DATA_DIR", _legacy_dir if (_legacy_dir / "skarfnet.db").exists() else _user_data))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = Path(os.environ.get("SKARFNET_DB", DATA_DIR / "skarfnet.db"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
engine = create_engine(f"sqlite:///{DB_PATH.as_posix()}", connect_args={"check_same_thread": False})
@event.listens_for(engine, "connect")
def _fk(dbapi_connection, _):
    dbapi_connection.execute("PRAGMA foreign_keys=ON")
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
def init_db():
    Base.metadata.create_all(bind=engine)
