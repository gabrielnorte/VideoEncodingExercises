from fastapi import FastAPI

from app.routers import color, dwt_battle, ffmpeg, health, image, jpeg

app = FastAPI(title="Practice 1")
app.include_router(health.router)
app.include_router(color.router)
app.include_router(ffmpeg.router)
app.include_router(image.router)
app.include_router(jpeg.router)
app.include_router(dwt_battle.router)
