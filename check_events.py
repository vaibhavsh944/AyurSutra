from backend.app.db.session import SyncSessionLocal
from sqlalchemy import text
db = SyncSessionLocal()
rows = db.execute(text("SELECT action, entity_type, sequence_num FROM event_log ORDER BY sequence_num DESC LIMIT 15")).fetchall()
for r in rows:
    print(r)
db.close()
