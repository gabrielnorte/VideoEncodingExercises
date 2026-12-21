from fastapi import FastAPI

from app.routers import color, dwt_battle, ffmpeg, health, image, jpeg

# Seminar 2 / 3 video endpoints (defined in second_seminar.py and third_seminar.py)
from second_seminar import router as seminar2_router
from third_seminar import router as seminar3_router

app = FastAPI(title="Practice 1")
app.include_router(health.router)
app.include_router(color.router)
app.include_router(ffmpeg.router)
app.include_router(image.router)
app.include_router(jpeg.router)
app.include_router(dwt_battle.router)
app.include_router(seminar2_router, tags=["seminar 2 - video"])
app.include_router(seminar3_router, tags=["seminar 3 - codecs"])
