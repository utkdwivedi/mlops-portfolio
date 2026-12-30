"""Isolated reliability exercise only. This module is excluded from the serving image."""
import os
from fastapi import HTTPException
import app.main as main

app=main.app
release=os.environ["RELEASE"]
if release=="fault":
    def unavailable(points,request):
        raise HTTPException(503,"Intentional canary failure")
    main.run=unavailable


@app.middleware("http")
async def mark(request,call_next):
    response=await call_next(request)
    response.headers["X-Release"]=release
    return response
