import os
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI()

origins = [
    "https://nckh-demo-live-translate.vercel.app",
    "http://localhost:3000",
    "http://localhost:3001"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
DEEPL_API_KEY = ("f466a25e-2a1f-46ca-9581-14a1294e21da:fx")
DEEPL_API_URL = "https://api-free.deepl.com/v2/translate"

class translateRrequest(BaseModel):
    text: str

class translateResponse(BaseModel):
    translated_text: str

@app.get("/")
async def root():
    return{"message":"Dang chay"}

@app.post("/translate", response_model=translateResponse)
async def translate(request: translateRrequest):
    text = request.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="khong co text")
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                DEEPL_API_URL,
                headers={"Authorization": f"DeepL-Auth-Key {DEEPL_API_KEY}"},
                data={"text": text,"source_lang": "EN", "target_lang": "VI"},
            )
            if response.status_code != 200:
                print(f"[Lỗi DeepL]: {response.status_code} - {response.text}")
                raise HTTPException(status_code=502, detail="Lỗi gọi DeepL")

        data = response.json()
        translated_text = data["translations"][0]["text"]
        return translateResponse(translated_text=translated_text)

    except HTTPException:
        raise
    except Exception as e:
        print(f"[Lỗi gọi DeepL]: {e}")
        raise HTTPException(status_code=502, detail=f"Lỗi: {e}")