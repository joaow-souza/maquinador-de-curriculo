import json
import logging
import os
import webbrowser
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

from backend.database import Vaga, MaterialGerado, SessionLocal, create_tables, get_db
from backend import scheduler as sched
from backend.scraper import scrape_all, fetch_linkedin_description
from backend.analyzer import analyze_job, generate_material, load_cv


def get_keywords() -> list[str]:
    raw = os.getenv("KEYWORDS", "desenvolvedor .NET,fullstack C#,desenvolvedor React,fullstack pleno,ASP.NET developer")
    return [k.strip() for k in raw.split(",") if k.strip()]


def get_locations() -> list[str]:
    raw = os.getenv("LOCATIONS", "Curitiba,remoto")
    return [l.strip() for l in raw.split(",") if l.strip()]


def run_scrape_and_save():
    db = SessionLocal()
    try:
        existing = {v.url for v in db.query(Vaga.url).all()} if db.query(Vaga).count() > 0 else set()
        existing_titles = set()
        for v in db.query(Vaga.titulo, Vaga.empresa).all():
            import hashlib
            key = hashlib.md5(f"{v.titulo.lower().strip()}|{v.empresa.lower().strip()}".encode()).hexdigest()
            existing_titles.add(key)

        keywords = get_keywords()
        locations = get_locations()
        logger.info(f"Iniciando busca: {len(keywords)} keywords × {len(locations)} localidades")

        vagas = scrape_all(keywords, locations, existing_titles)
        saved = 0
        for v in vagas:
            if v.get("url") and v["url"] in existing:
                continue
            db_vaga = Vaga(
                titulo=v.get("titulo", ""),
                empresa=v.get("empresa", ""),
                localidade=v.get("localidade", ""),
                descricao=v.get("descricao", ""),
                url=v.get("url", ""),
                fonte=v.get("fonte", ""),
                keyword_busca=v.get("keyword_busca", ""),
                salario=v.get("salario"),
                status="nova",
            )
            db.add(db_vaga)
            saved += 1
        db.commit()
        logger.info(f"Busca concluída: {saved} novas vagas salvas")
    except Exception as e:
        logger.error(f"Erro no scraping: {e}")
        db.rollback()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
    load_cv(os.getenv("CV_PATH", ""))
    sched.set_callback(run_scrape_and_save)
    sched.start(interval_hours=6)
    webbrowser.open("http://localhost:8000")
    logger.info("Aplicação iniciada em http://localhost:8000")
    yield
    sched.stop()


app = FastAPI(title="Vagas App", lifespan=lifespan)


# ── Models ──────────────────────────────────────────────────────────────────

class UpdateVagaRequest(BaseModel):
    status: Optional[str] = None
    observacoes: Optional[str] = None
    proximo_passo: Optional[str] = None
    data_candidatura: Optional[str] = None


class BuscarRequest(BaseModel):
    keywords: Optional[list[str]] = None
    locations: Optional[list[str]] = None


class AddVagaRequest(BaseModel):
    titulo: str
    empresa: str
    localidade: str = ""
    descricao: str = ""
    url: str = ""
    fonte: str = "manual"
    salario: Optional[str] = None
    keyword_busca: str = ""


# ── API Routes ───────────────────────────────────────────────────────────────

@app.get("/api/vagas")
def list_vagas(
    status: Optional[str] = Query(None),
    score_min: Optional[float] = Query(None),
    fonte: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    order_by: str = Query("data_encontrada"),
    limit: int = Query(50),
    offset: int = Query(0),
    db: Session = Depends(get_db),
):
    q = db.query(Vaga)
    if status:
        q = q.filter(Vaga.status == status)
    if score_min is not None:
        q = q.filter(Vaga.score_match >= score_min)
    if fonte:
        q = q.filter(Vaga.fonte == fonte)
    if keyword:
        q = q.filter(Vaga.keyword_busca == keyword)
    if search:
        term = f"%{search}%"
        q = q.filter(
            (Vaga.titulo.ilike(term)) | (Vaga.empresa.ilike(term)) | (Vaga.localidade.ilike(term))
        )

    total = q.count()

    if order_by == "score_match":
        q = q.order_by(Vaga.score_match.desc().nulls_last())
    else:
        q = q.order_by(Vaga.data_encontrada.desc())

    vagas = q.offset(offset).limit(limit).all()
    return {"total": total, "vagas": [v.to_dict() for v in vagas]}


@app.get("/api/vagas/{vaga_id}")
def get_vaga(vaga_id: int, db: Session = Depends(get_db)):
    vaga = db.query(Vaga).filter(Vaga.id == vaga_id).first()
    if not vaga:
        raise HTTPException(404, "Vaga não encontrada")
    return vaga.to_dict()


@app.post("/api/vagas")
def add_vaga(req: AddVagaRequest, db: Session = Depends(get_db)):
    if req.url:
        existing = db.query(Vaga).filter(Vaga.url == req.url).first()
        if existing:
            raise HTTPException(409, "URL já cadastrada")
    vaga = Vaga(**req.model_dump())
    db.add(vaga)
    db.commit()
    db.refresh(vaga)
    return vaga.to_dict()


@app.put("/api/vagas/{vaga_id}")
def update_vaga(vaga_id: int, req: UpdateVagaRequest, db: Session = Depends(get_db)):
    vaga = db.query(Vaga).filter(Vaga.id == vaga_id).first()
    if not vaga:
        raise HTTPException(404, "Vaga não encontrada")
    if req.status is not None:
        vaga.status = req.status
        if req.status == "candidatado" and not vaga.data_candidatura:
            vaga.data_candidatura = datetime.utcnow()
    if req.observacoes is not None:
        vaga.observacoes = req.observacoes
    if req.proximo_passo is not None:
        vaga.proximo_passo = req.proximo_passo
    if req.data_candidatura is not None:
        try:
            vaga.data_candidatura = datetime.fromisoformat(req.data_candidatura)
        except ValueError:
            pass
    db.commit()
    return vaga.to_dict()


@app.delete("/api/vagas/{vaga_id}")
def delete_vaga(vaga_id: int, db: Session = Depends(get_db)):
    vaga = db.query(Vaga).filter(Vaga.id == vaga_id).first()
    if not vaga:
        raise HTTPException(404, "Vaga não encontrada")
    db.delete(vaga)
    db.commit()
    return {"ok": True}


@app.post("/api/vagas/buscar")
def buscar_vagas(req: BuscarRequest = None, db: Session = Depends(get_db)):
    keywords = (req.keywords if req and req.keywords else None) or get_keywords()
    locations = (req.locations if req and req.locations else None) or get_locations()
    logger.info(f"Busca manual iniciada: {keywords} em {locations}")
    existing_titles = set()
    import hashlib
    for v in db.query(Vaga.titulo, Vaga.empresa).all():
        key = hashlib.md5(f"{v.titulo.lower().strip()}|{v.empresa.lower().strip()}".encode()).hexdigest()
        existing_titles.add(key)
    existing_urls = {v.url for v in db.query(Vaga.url).all()}

    vagas = scrape_all(keywords, locations, existing_titles)
    saved = 0
    for v in vagas:
        if v.get("url") and v["url"] in existing_urls:
            continue
        db_vaga = Vaga(
            titulo=v.get("titulo", ""),
            empresa=v.get("empresa", ""),
            localidade=v.get("localidade", ""),
            descricao=v.get("descricao", ""),
            url=v.get("url", ""),
            fonte=v.get("fonte", ""),
            keyword_busca=v.get("keyword_busca", ""),
            salario=v.get("salario"),
            status="nova",
        )
        db.add(db_vaga)
        saved += 1
    db.commit()
    return {"message": f"{saved} novas vagas encontradas e salvas", "saved": saved}


@app.post("/api/vagas/{vaga_id}/analisar")
def analisar_vaga(vaga_id: int, db: Session = Depends(get_db)):
    vaga = db.query(Vaga).filter(Vaga.id == vaga_id).first()
    if not vaga:
        raise HTTPException(404, "Vaga não encontrada")

    # Busca descrição se ainda não tiver (vagas do LinkedIn chegam sem)
    if not vaga.descricao and vaga.url:
        logger.info(f"Buscando descrição para vaga {vaga_id}: {vaga.url}")
        desc = fetch_linkedin_description(vaga.url)
        if desc:
            vaga.descricao = desc
            db.commit()

    cv = load_cv(os.getenv("CV_PATH", ""))
    result = analyze_job(vaga.titulo, vaga.empresa, vaga.descricao or "", cv)
    if not result:
        raise HTTPException(500, "Falha na análise — verifique OPENAI_API_KEY")

    vaga.score_match = result.get("score_match")
    vaga.score_tecnico = result.get("score_tecnico")
    vaga.keywords_candidato = json.dumps(result.get("keywords_candidato", []))
    vaga.keywords_vaga = json.dumps(result.get("keywords_vaga", []))
    vaga.gaps_skills = json.dumps(result.get("gaps_skills", []))
    vaga.summary_ia = result.get("summary_ia")
    vaga.dica_abordagem = result.get("dica_abordagem")
    vaga.data_analise = datetime.utcnow()
    if vaga.status == "nova":
        vaga.status = "analisada"
    db.commit()
    return vaga.to_dict()


@app.post("/api/vagas/analisar-batch")
def analisar_batch(db: Session = Depends(get_db)):
    vagas = db.query(Vaga).filter(Vaga.score_match.is_(None)).limit(20).all()
    if not vagas:
        return {"message": "Nenhuma vaga pendente de análise", "analyzed": 0}
    cv = load_cv(os.getenv("CV_PATH", ""))
    analyzed = 0
    errors = 0
    for vaga in vagas:
        if not vaga.descricao and vaga.url:
            desc = fetch_linkedin_description(vaga.url)
            if desc:
                vaga.descricao = desc
        result = analyze_job(vaga.titulo, vaga.empresa, vaga.descricao or "", cv)
        if result:
            vaga.score_match = result.get("score_match")
            vaga.score_tecnico = result.get("score_tecnico")
            vaga.keywords_candidato = json.dumps(result.get("keywords_candidato", []))
            vaga.keywords_vaga = json.dumps(result.get("keywords_vaga", []))
            vaga.gaps_skills = json.dumps(result.get("gaps_skills", []))
            vaga.summary_ia = result.get("summary_ia")
            vaga.dica_abordagem = result.get("dica_abordagem")
            vaga.data_analise = datetime.utcnow()
            if vaga.status == "nova":
                vaga.status = "analisada"
            analyzed += 1
        else:
            errors += 1
    db.commit()
    return {"message": f"{analyzed} vagas analisadas, {errors} erros", "analyzed": analyzed, "errors": errors}


@app.post("/api/vagas/{vaga_id}/gerar-material")
def gerar_material(vaga_id: int, db: Session = Depends(get_db)):
    vaga = db.query(Vaga).filter(Vaga.id == vaga_id).first()
    if not vaga:
        raise HTTPException(404, "Vaga não encontrada")

    cv = load_cv(os.getenv("CV_PATH", ""))
    result = generate_material(vaga.titulo, vaga.empresa, vaga.descricao or "", cv)
    if not result:
        raise HTTPException(500, "Falha na geração — verifique OPENAI_API_KEY / OPENAI_BASE_URL")

    material = MaterialGerado(
        vaga_id=vaga.id,
        summary_personalizado=result.get("summary_personalizado", ""),
        mensagem_linkedin=result.get("mensagem_linkedin", ""),
        email_assunto=result.get("email_assunto", ""),
        email_corpo=result.get("email_corpo", ""),
    )
    db.add(material)
    db.commit()
    db.refresh(material)
    return material.to_dict()


@app.get("/api/vagas/{vaga_id}/materiais")
def get_materiais(vaga_id: int, db: Session = Depends(get_db)):
    materiais = db.query(MaterialGerado).filter(MaterialGerado.vaga_id == vaga_id).order_by(MaterialGerado.data_geracao.desc()).all()
    return [m.to_dict() for m in materiais]


@app.get("/api/metricas")
def get_metricas(db: Session = Depends(get_db)):
    total = db.query(Vaga).count()
    by_status = {}
    for status in ["nova", "analisada", "candidatado", "entrevista", "oferta", "rejeitado"]:
        by_status[status] = db.query(Vaga).filter(Vaga.status == status).count()
    by_fonte = {}
    for fonte in ["linkedin", "indeed", "gupy", "infojobs", "manual"]:
        c = db.query(Vaga).filter(Vaga.fonte == fonte).count()
        if c:
            by_fonte[fonte] = c

    pendentes = db.query(Vaga).filter(Vaga.score_match.is_(None)).count()
    high_score = db.query(Vaga).filter(Vaga.score_match >= 70).count()
    candidaturas = by_status.get("candidatado", 0) + by_status.get("entrevista", 0) + by_status.get("oferta", 0)
    em_processo = by_status.get("entrevista", 0) + by_status.get("oferta", 0)
    taxa_resposta = round((em_processo / candidaturas * 100) if candidaturas > 0 else 0, 1)

    return {
        "total": total,
        "by_status": by_status,
        "by_fonte": by_fonte,
        "pendentes_analise": pendentes,
        "high_score": high_score,
        "candidaturas": candidaturas,
        "em_processo": em_processo,
        "taxa_resposta": taxa_resposta,
    }


@app.get("/api/scheduler/status")
def scheduler_status():
    return sched.status()


@app.post("/api/scheduler/start")
def scheduler_start():
    sched.start()
    return sched.status()


@app.post("/api/scheduler/stop")
def scheduler_stop():
    sched.stop()
    return sched.status()


@app.get("/api/config")
def get_config():
    base_url = os.getenv("OPENAI_BASE_URL", "")
    ai_model = os.getenv("AI_MODEL") or os.getenv("ANALYSIS_MODEL", "gpt-4o-mini")
    return {
        "keywords": get_keywords(),
        "locations": get_locations(),
        "openai_configured": bool(os.getenv("OPENAI_API_KEY")),
        "openai_base_url": base_url or "(padrão OpenAI)",
        "ai_model": ai_model,
        "cv_found": bool(load_cv(os.getenv("CV_PATH", ""))),
    }


@app.get("/api/test-ai")
def test_ai():
    """Testa a conexão com a API de IA. Acesse no browser para diagnosticar o score."""
    import openai
    api_key = os.getenv("OPENAI_API_KEY", "")
    base_url = os.getenv("OPENAI_BASE_URL") or None
    model = os.getenv("AI_MODEL", "gpt-4o-mini")
    if not api_key:
        return {"ok": False, "error": "OPENAI_API_KEY não configurada"}
    try:
        client = openai.OpenAI(api_key=api_key, base_url=base_url)
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "Responda apenas: ok"}],
            max_tokens=10,
        )
        return {
            "ok": True,
            "model": model,
            "base_url": base_url or "(padrão OpenAI)",
            "resposta": resp.choices[0].message.content,
        }
    except Exception as e:
        return {"ok": False, "error": str(e), "type": type(e).__name__}


# ── Static Files ──────────────────────────────────────────────────────────────

app.mount("/static", StaticFiles(directory="frontend"), name="static")


@app.get("/")
def index():
    return FileResponse("frontend/index.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
