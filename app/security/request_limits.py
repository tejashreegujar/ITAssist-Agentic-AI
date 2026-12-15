"""Bounded, process-local admission and request body protection."""
from fastapi.responses import JSONResponse
from fastapi import HTTPException
from app.reliability.rate_limit import LoginLimit


class RequestLimits:
    def __init__(self, app, max_bytes=32768, limit=120, window=60):
        self.app = app
        self.max_bytes = max_bytes
        self.limiter = LoginLimit(limit=limit, window=window)

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or not scope['path'].startswith('/api/v1/'):
            return await self.app(scope, receive, send)
        try:
            self.limiter.admit()
        except HTTPException as exc:
            return await JSONResponse({'detail': 'Too many API requests'}, status_code=429,
                                      headers=exc.headers)(scope, receive, send)
        if scope['method'] not in ('POST', 'PUT', 'PATCH'):
            return await self.app(scope, receive, send)
        body = bytearray()
        while True:
            event = await receive()
            if event['type'] == 'http.disconnect':
                return
            chunk = event.get('body', b'')
            if len(body) + len(chunk) > self.max_bytes:
                return await JSONResponse({'detail': 'Request body too large'}, status_code=413)(scope, receive, send)
            body.extend(chunk)
            if not event.get('more_body', False):
                break
        delivered = False
        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {'type': 'http.request', 'body': bytes(body), 'more_body': False}
        return await self.app(scope, replay, send)
