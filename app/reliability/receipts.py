"""Durable at-most-once admission; ambiguous executions require reconciliation."""
import hashlib
import json
import sqlite3
from contextlib import closing
from fastapi import HTTPException

class Receipts:
    def __init__(self,path):
        self.path=path
        with closing(sqlite3.connect(path)) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS http_receipts (sid TEXT, key TEXT, fingerprint TEXT NOT NULL, result TEXT, PRIMARY KEY(sid,key))')
    def execute(self,sid,key,payload,operation):
        if key is None:
            return operation()
        fingerprint=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        with closing(sqlite3.connect(self.path,timeout=10)) as c,c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT fingerprint,result FROM http_receipts WHERE sid=? AND key=?',(sid,key)).fetchone()
            if row:
                if row[0]!=fingerprint: raise HTTPException(409,'Idempotency payload conflict')
                if row[1] is None: raise HTTPException(409,'Operation outcome unresolved; do not retry with a new key')
                return json.loads(row[1])
            c.execute('INSERT INTO http_receipts VALUES (?,?,?,NULL)',(sid,key,fingerprint))
        result=operation()
        with closing(sqlite3.connect(self.path,timeout=10)) as c,c:
            c.execute('UPDATE http_receipts SET result=? WHERE sid=? AND key=?',(result.model_dump_json(),sid,key))
        return result
