from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from prosody_engine import analyze_poem

app = FastAPI(title="Persian Prosody API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://zahrajafarian.freepage.cc",
        "https://zahrajafarianpoet.wuaze.com",
    ],
    allow_credentials=False,
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["*"],
)


class PoemInput(BaseModel):
    text: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze")
def analyze(payload: PoemInput):
    return analyze_poem(payload.text)
