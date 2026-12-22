from fastapi import FastAPI

app = FastAPI(title="COD Order Verification Agent")


@app.get("/health")
def health():
    return {"status": "ok"}
