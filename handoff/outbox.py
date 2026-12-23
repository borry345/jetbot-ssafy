"""A separate local bridge boundary. No Firebase or MQTT credentials here."""
from pathlib import Path
from contextlib import closing
import sqlite3
import json
import time


def pending(path,limit=100):
    if not Path(path).is_file():
        raise FileNotFoundError(str(path))
    with closing(sqlite3.connect(str(path),timeout=2)) as db:
        return [json.loads(row[0]) for row in db.execute(
            "SELECT payload FROM outbox WHERE ack_ms IS NULL ORDER BY rowid LIMIT ?",
            (max(1,min(int(limit),1000)),))]


def confirm(path,sent,committed_ids):
    # The receiver must confirm durable database writes, not just a transport receipt.
    allowed = {r["event_id"] for r in sent}
    ids = set(committed_ids)
    if not ids<=allowed:
        raise ValueError("ACK contains IDs outside the sent batch")
    with closing(sqlite3.connect(str(path),timeout=2)) as db:
        with db:
            stamp = int(time.time()*1000)
            db.executemany("UPDATE outbox SET ack_ms=? WHERE id=? AND ack_ms IS NULL",
                           [(stamp,key) for key in ids])
            return db.total_changes


def transfer_once(path,send_and_wait_for_commit,limit=100):
    batch = pending(path,limit)
    if not batch:
        return 0
    accepted = send_and_wait_for_commit(batch)
    return confirm(path,batch,accepted or [])


if __name__=="__main__":
    import argparse
    cli = argparse.ArgumentParser(description="Read-only export of pending events. No acknowledgement.")
    cli.add_argument("--db",default=str(Path(__file__).resolve().parents[1]/"logs"/"telemetry.db"))
    cli.add_argument("--limit",type=int,default=100)
    opts = cli.parse_args()
    for e in pending(opts.db,opts.limit):
        print(json.dumps(e,ensure_ascii=False))
