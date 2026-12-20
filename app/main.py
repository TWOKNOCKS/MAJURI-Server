from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from . import __version__
from .config import Settings
from .runtime import Runtime, runtime
from .storage import drain
from .routes import authentication,moods,conversations,media,letters,sharing,records

def error(status,code,message,headers=None,fields=None):
    data={"error":{"code":code,"message":message}}
    if fields is not None: data["error"]["fields"]=fields
    return JSONResponse(data,status_code=status,headers=headers)

class PrivacyMiddleware:
    """Limit JSON body sizes, and keep sensitive responses out of caches."""
    def __init__(self,app,limit=262144):
        self.app,self.limit=app,limit
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":
            return await self.app(scope,receive,send)
        async def safe_send(message):
            if message["type"]=="http.response.start":
                headers=list(message.get("headers",[]))
                for name,value in [(b"cache-control",b"no-store"),(b"x-content-type-options",b"nosniff"),(b"referrer-policy",b"no-referrer")]:
                    if not any(k.lower()==name for k,_ in headers): headers.append((name,value))
                message={**message,"headers":headers}
            await send(message)
        if scope["method"] in {"POST","PUT","PATCH","DELETE"} and scope["path"]!="/v1/media":
            content=bytearray()
            while True:
                event=await receive()
                if event["type"]=="http.disconnect": return
                if event["type"]!="http.request": break
                chunk=event.get("body",b"")
                if len(content)+len(chunk)>self.limit:
                    return await error(413,"body_too_large","요청 크기 제한을 확인해 주세요.")(scope,receive,safe_send)
                content.extend(chunk)
                if not event.get("more_body",False): break
            used=False
            async def replay():
                nonlocal used
                if not used:
                    used=True
                    return {"type":"http.request","body":bytes(content),"more_body":False}
                return await receive()
            return await self.app(scope,replay,safe_send)
        return await self.app(scope,receive,safe_send)

def create_app(settings:Settings|None=None)->FastAPI:
    config=settings or Settings.from_env()
    @asynccontextmanager
    async def lifespan(app:FastAPI):
        app.state.runtime=Runtime.build(config)
        drain(app.state.runtime)
        yield
    app=FastAPI(title="MAJURI API",version=__version__,description="Two Knocks · 감정 기록, 표현 연습, 비공개 편지",
                lifespan=lifespan,docs_url="/docs" if config.environment!="production" else None,
                redoc_url="/redoc" if config.environment!="production" else None,
                openapi_url="/openapi.json" if config.environment!="production" else None)
    app.add_middleware(PrivacyMiddleware)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request:Request,exc:StarletteHTTPException):
        detail=exc.detail
        if isinstance(detail,dict) and "code" in detail:
            return error(exc.status_code,detail["code"],detail.get("message","요청을 처리하지 못했어요."),headers=exc.headers)
        return error(exc.status_code,"http_error","요청을 처리하지 못했어요.",headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request:Request,exc:RequestValidationError):
        # Do not echo invalid input, personal notes, or tokens in errors.
        fields=[{"field":".".join(str(x) for x in e["loc"]),"type":e["type"]} for e in exc.errors()]
        return error(422,"validation_error","입력 값을 확인해 주세요.",fields=fields)

    @app.exception_handler(Exception)
    async def unexpected_error(request:Request,exc:Exception):
        return error(500,"internal_error","잠시 후 다시 시도해 주세요.")

    @app.get("/healthz",tags=["System"])
    def health(): return {"status":"ok","version":__version__}
    @app.get("/readyz",tags=["System"])
    def ready(request:Request):
        try:
            with runtime(request).db.transaction() as db: db.one("SELECT 1 AS ok")
        except Exception:
            return error(503,"not_ready","서버를 준비하고 있어요.")
        return {"status":"ready"}
    for router in (authentication.router,moods.router,conversations.router,media.router,letters.router,sharing.router,records.router):
        app.include_router(router,prefix="/v1")
    app.include_router(sharing.public_router)
    return app

app=create_app()
