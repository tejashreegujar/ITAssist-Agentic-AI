"""Bounded process-local login admission limit, independent of account existence."""
from collections import deque
from threading import Lock
from time import monotonic
from fastapi import HTTPException

class LoginLimit:
    def __init__(self,limit=10,window=60,clock=monotonic):
        self.limit,self.window,self.clock=limit,window,clock
        self.events=deque()
        self.lock=Lock()
    def admit(self):
        with self.lock:
            now=self.clock()
            while self.events and self.events[0]<=now-self.window: self.events.popleft()
            if len(self.events)>=self.limit:
                raise HTTPException(429,'Too many login attempts',headers={'Retry-After':str(self.window)})
            self.events.append(now)
