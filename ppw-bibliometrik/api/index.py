# =============================================================================
# api/index.py — backend FastAPI (dipakai Vercel dan server kampus)
#
#   GET  /api/health   -> cek server hidup
#   POST /api/crawl    -> crawling OpenAlex (kedalaman 1) + analisis, hasil JSON
#
# Lokal / server kampus:  uvicorn api.index:app --host 0.0.0.0 --port 8000
# =============================================================================
import os
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _bibliometrik import DEFAULT_N, MAX_N, crawl_and_analyze  # noqa: E402
from _kueri import DEFAULT_PRESET, KUERI, daftar_preset  # noqa: E402

app = FastAPI(title="PPW Analisis Bibliometrik Berbasis Graf")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class CrawlReq(BaseModel):
    # Kueri tidak dikirim dari website: hanya nama preset yang ada di api/_kueri.py
    preset: str = Field(DEFAULT_PRESET, max_length=40)
    n: int = Field(DEFAULT_N, ge=3, le=MAX_N)          # jumlah paper per sumber
    sources: list[str] = Field(default_factory=lambda: ["openalex", "scopus"])
    min_cocite: int = Field(2, ge=1, le=10)


@app.get("/api/kueri")
def kueri():
    return {"default": DEFAULT_PRESET, "presets": daftar_preset()}


@app.post("/api/crawl")
def crawl(req: CrawlReq):
    if req.preset not in KUERI:
        raise HTTPException(400, f"Preset '{req.preset}' tidak ada. Pilihan: {', '.join(KUERI)}")
    try:
        return crawl_and_analyze(req.preset, req.n, req.min_cocite, sources=req.sources,
                                 log=lambda *_: None)
    except RuntimeError as e:
        raise HTTPException(502, str(e))


@app.get("/api/health")
def health():
    return {"ok": True, "api_key": bool(os.environ.get("OPENALEX_API_KEY")),
            "scopus_key": bool(os.environ.get("SCOPUS_API_KEY"))}


# Saat dijalankan dengan uvicorn (bukan Vercel), sajikan juga folder public/
PUBLIC = Path(__file__).resolve().parent.parent / "public"
if not os.environ.get("VERCEL") and PUBLIC.exists():
    app.mount("/", StaticFiles(directory=str(PUBLIC), html=True), name="static")
