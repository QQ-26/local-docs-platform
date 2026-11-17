from fastapi import FastAPI
app = FastAPI(title="file-service")

@app.get("/health/live")
def live():
    return {"status": "alive", "service": "file-service"}
