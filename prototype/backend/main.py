"""Qisi FastAPI entrypoint (baseline health + answer idempotency stub)."""
from datetime import datetime, timezone
import json
from fastapi import FastAPI
from pydantic import BaseModel
from storage import get_conn, init_baseline_db

app = FastAPI(title='Qisi Baseline + F35')
init_baseline_db()

class AnswerPayload(BaseModel):
    client_id: str
    learner_id: str
    item_id: str
    answer: str

@app.get('/api/health')
def health():
    return {'status': 'ok', 'service': 'qisi-baseline'}

@app.post('/api/answer')
def submit_answer(body: AnswerPayload):
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        cur = conn.execute('SELECT client_id FROM baseline_events WHERE client_id = ?', (body.client_id,))
        if cur.fetchone():
            return {'status': 'duplicate_ignored', 'client_id': body.client_id}
        conn.execute(
            'INSERT INTO baseline_events (client_id, learner_id, payload_json, created_at) VALUES (?, ?, ?, ?)',
            (body.client_id, body.learner_id, json.dumps(body.model_dump(), ensure_ascii=False), now),
        )
        conn.commit()
    return {'status': 'accepted', 'client_id': body.client_id}
