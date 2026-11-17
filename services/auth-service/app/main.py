from fastapi import FastAPI
app = FastAPI(title="auth-service")

@app.get("/health/live")
def live():
    return {"status": "alive", "service": "auth-service"}