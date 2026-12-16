"""Reset the single owner account without reading a secret from a file."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import app_config as cfg
from server.main import db, password_hash

c = db()
c.execute("DELETE FROM admin_user")
c.execute("INSERT INTO admin_user(id,password_hash,is_default_password) VALUES(?,?,1)", (cfg.DEFAULT_ADMIN_ID, password_hash(cfg.DEFAULT_ADMIN_PASSWORD)))
c.commit(); c.close()
print(f"Admin reset to {cfg.DEFAULT_ADMIN_ID} / {cfg.DEFAULT_ADMIN_PASSWORD}")
