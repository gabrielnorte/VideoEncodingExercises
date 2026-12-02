from fastapi import FastAPI

app = FastAPI(title="Practice 1")


@app.get("/health")
def health():
    return {"status": "ok"}