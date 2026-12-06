"""FastAPI entry point:  uvicorn app.main:app --host 127.0.0.1 --port 8000  (run from source/backend)."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.config import get_settings
from app.tracing.logger import trace

app = FastAPI(title="Tariff Tutor — Utility Bill Decoder", version="1.0.0",
              description="Extracts K-Electric / LESCO / IESCO bill details and answers questions about them.")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_list, allow_methods=["GET", "POST"],
                   allow_headers=["*"])
app.include_router(router)


@app.exception_handler(HTTPException)
async def http_err(_: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": {"code": exc.status_code, "message": exc.detail}})


@app.exception_handler(RequestValidationError)
async def val_err(_: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"error": {"code": 422, "message": "Invalid request.",
                                                            "details": [e.get("msg") for e in exc.errors()][:5]}})


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    trace("api_unhandled", path=request.url.path, error=repr(exc)[:500])
    return JSONResponse(status_code=500, content={"error": {"code": 500, "message": "Internal error. See backend logs."}})
