"""Local producer only. Network clients never run in the drive process."""
import csv
import json
import sqlite3
import time
import uuid
from contextlib import closing
from queue import Queue, Full, Empty
from threading import Event, Thread


class Recorder:
    def __init__(self,root):
        self.path = root/"logs"/"telemetry.db"
        self.queue = Queue(maxsize=4096)
        self.closed = Event()
        self.session = uuid.uuid4().hex
        self.seq = self.dropped = self.written = 0
        self.error = ""
        self.thread = Thread(target=self._writer,daemon=True)
        self.thread.start()

    def put(self,task,kind,**data):
        self.seq += 1
        data.update(event_id="{}_{}".format(self.session,self.seq),schema_version=1,
                    mission_id=self.session+"_"+(task or "idle"),kind=kind,
                    timestamp_ms=int(time.time()*1000),sequence=self.seq)
        try:
            self.queue.put_nowait(data)
        except Full:
            self.dropped += 1

    def _writer(self):
        batch = []
        while not self.closed.is_set() or batch or not self.queue.empty():
            try:
                with closing(sqlite3.connect(str(self.path),timeout=1)) as db:
                    db.execute("PRAGMA journal_mode=WAL")
                    db.execute("CREATE TABLE IF NOT EXISTS outbox (id TEXT PRIMARY KEY, payload TEXT NOT NULL, ack_ms INTEGER)")
                    db.execute("CREATE INDEX IF NOT EXISTS pending ON outbox(ack_ms)")
                    db.commit()
                    while not self.closed.is_set() or batch or not self.queue.empty():
                        if not batch:
                            try:
                                batch.append(self.queue.get(timeout=.15))
                            except Empty:
                                continue
                            self.closed.wait(.12)
                        while len(batch)<100:
                            try:
                                batch.append(self.queue.get_nowait())
                            except Empty:
                                break
                        with db:
                            db.executemany("INSERT OR IGNORE INTO outbox(id,payload) VALUES(?,?)",
                                [(e["event_id"],json.dumps(e,ensure_ascii=False,allow_nan=False,default=str)) for e in batch])
                        self.written += len(batch)
                        batch.clear()
                        self.error = ""
            except Exception as exc:
                self.error = str(exc)
                if self.closed.wait(.75):
                    self.dropped += len(batch)+self.queue.qsize()
                    return

    def close(self):
        self.closed.set()
        self.thread.join(4)

    def export(self):
        target = self.seq-self.dropped
        end = time.monotonic()+3
        while self.written<target:
            if time.monotonic()>end:
                raise RuntimeError("기록 저장 지연 · "+self.error)
            time.sleep(.04)
        directory = self.path.parent/"exports"
        directory.mkdir(exist_ok=True)
        base = directory/("run_"+self.session+"_"+str(int(time.time()*1000)))
        with closing(sqlite3.connect(str(self.path),timeout=2)) as db:
            db.execute("BEGIN")
            def rows():
                for entry, in db.execute("SELECT payload FROM outbox WHERE id GLOB ? ORDER BY rowid",(self.session+"_*",)):
                    yield json.loads(entry)
            fields = sorted({k for r in rows() for k in r})
            if not fields:
                raise ValueError("저장된 기록이 없습니다")
            with base.with_suffix(".csv").open("w",newline="",encoding="utf-8-sig") as csvfile, base.with_suffix(".jsonl").open("w",encoding="utf8") as lines:
                writer = csv.DictWriter(csvfile,fieldnames=fields)
                writer.writeheader()
                for r in rows():
                    writer.writerow(r)
                    lines.write(json.dumps(r,ensure_ascii=False)+"\n")
        return base.name
