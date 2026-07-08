import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

_cv_text_cache: str = ""


def _make_client():
    """Cria o cliente openai apontando para opencode ou OpenAI direto."""
    import openai
    api_key = os.getenv("OPENAI_API_KEY", "")
    base_url = os.getenv("OPENAI_BASE_URL") or None
    return openai.OpenAI(api_key=api_key, base_url=base_url)


def _analysis_model() -> str:
    return os.getenv("ANALYSIS_MODEL") or os.getenv("AI_MODEL", "gpt-4o-mini")


def _material_model() -> str:
    return os.getenv("MATERIAL_MODEL") or os.getenv("AI_MODEL", "gpt-4o-mini")


def _strip_markdown_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        parts = text.split("```")
        text = parts[1] if len(parts) > 1 else text
        if text.startswith("json"):
            text = text[4:]
    return text.strip()


def load_cv(cv_path: str = None) -> str:
    global _cv_text_cache
    if _cv_text_cache:
        return _cv_text_cache

    paths_to_try = []
    if cv_path:
        paths_to_try.append(cv_path)

    base = Path(__file__).resolve().parent.parent  # vagas-app/
    paths_to_try.extend([
        str(base.parent / "cv.pdf"),
        str(base.parent / "cv.html"),
        str(base / "cv.pdf"),
        str(base / "cv.html"),
        str(Path.cwd().parent / "cv.pdf"),
        str(Path.cwd().parent / "cv.html"),
        str(Path.cwd() / "cv.pdf"),
        str(Path.cwd() / "cv.html"),
    ])
    logger.info(f"Procurando CV em: {paths_to_try}")

    for path in paths_to_try:
        if not Path(path).exists():
            continue
        try:
            if path.endswith(".pdf"):
                import pdfplumber
                with pdfplumber.open(path) as pdf:
                    text = "\n".join(page.extract_text() or "" for page in pdf.pages)
            elif path.endswith(".html") or path.endswith(".htm"):
                from bs4 import BeautifulSoup as _BS
                html = Path(path).read_text(encoding="utf-8", errors="ignore")
                text = _BS(html, "html.parser").get_text(separator="\n")
            else:
                text = Path(path).read_text(encoding="utf-8", errors="ignore")
            _cv_text_cache = text.strip()
            logger.info(f"CV carregado de {path} ({len(_cv_text_cache)} chars)")
            return _cv_text_cache
        except Exception as e:
            logger.warning(f"Erro ao ler CV {path}: {e}")

    logger.warning("Currículo não encontrado — análise será genérica")
    return ""


def analyze_job(titulo: str, empresa: str, descricao: str, cv_text: str = None) -> dict:
    if not os.getenv("OPENAI_API_KEY", ""):
        logger.warning("OPENAI_API_KEY não configurada — pulando análise")
        return {}

    if cv_text is None:
        cv_text = load_cv(os.getenv("CV_PATH", ""))

    client = _make_client()
    model = _analysis_model()
    logger.info(f"Analisando vaga com modelo '{model}'")

    system_prompt = """Você é um especialista em recrutamento tech. Analise a compatibilidade entre um currículo e uma vaga de emprego.

Retorne APENAS um JSON válido com esta estrutura exata:
{
  "score_match": <0-100>,
  "score_tecnico": <0-100>,
  "keywords_candidato": ["skill1", "skill2"],
  "keywords_vaga": ["req1", "req2"],
  "gaps_skills": ["gap1", "gap2"],
  "summary_ia": "3-4 linhas descrevendo o fit candidato-vaga de forma personalizada",
  "dica_abordagem": "1-2 linhas com dica estratégica para esta candidatura"
}

Critérios:
- score_match: compatibilidade geral (experiência + skills + senioridade + tipo de vaga)
- score_tecnico: apenas as tecnologias e habilidades técnicas
- keywords_candidato: skills do candidato relevantes para esta vaga
- keywords_vaga: principais requisitos da vaga
- gaps_skills: o que a vaga pede que o candidato não tem explicitamente no CV
- summary_ia: escreva em primeira pessoa como se fosse o candidato, personalizado para esta vaga específica
- dica_abordagem: dica prática e específica para abordar este processo seletivo"""

    user_prompt = f"""VAGA:
Cargo: {titulo}
Empresa: {empresa}
Descrição: {descricao[:3000] if descricao else 'Não disponível'}

CURRÍCULO:
{cv_text[:4000] if cv_text else 'Currículo não disponível — use perfil genérico de desenvolvedor .NET/React sênior'}"""

    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "user", "content": f"{system_prompt}\n\n{user_prompt}"},
            ],
            temperature=0.3,
            max_tokens=4000,
            timeout=120,
        )
        msg = resp.choices[0].message
        logger.info(f"Campos da resposta: {list(msg.model_dump().keys())}")
        # Modelos de raciocínio (kimi, deepseek, qwen) retornam em reasoning_content
        raw = (
            msg.content
            or getattr(msg, "reasoning_content", None)
            or (msg.model_dump().get("reasoning_content"))
            or ""
        )
        logger.info(f"Resposta IA análise ({len(raw)} chars): {raw[:300]}")
        if not raw:
            logger.error(f"Resposta vazia. Dump completo: {msg.model_dump()}")
            return {}
        return json.loads(_strip_markdown_json(raw))
    except json.JSONDecodeError as e:
        logger.error(f"Erro ao parsear JSON da análise: {e}\nConteúdo: {raw[:500]}")
        return {}
    except Exception as e:
        logger.error(f"Erro na análise ({type(e).__name__}): {e}")
        return {}


def generate_material(titulo: str, empresa: str, descricao: str, cv_text: str = None) -> dict:
    if not os.getenv("OPENAI_API_KEY", ""):
        logger.warning("OPENAI_API_KEY não configurada — pulando geração de material")
        return {}

    if cv_text is None:
        cv_text = load_cv(os.getenv("CV_PATH", ""))

    client = _make_client()
    model = _material_model()
    logger.info(f"Gerando material com modelo '{model}'")

    prompt = f"""Gere material de candidatura para a vaga abaixo. Seja conciso.

VAGA: {titulo} | {empresa}
{('Descrição: ' + descricao[:1500]) if descricao else ''}

CURRÍCULO (resumo):
{cv_text[:2000] if cv_text else 'Desenvolvedor .NET/C#/React, pleno/sênior, Curitiba'}

Retorne SOMENTE este JSON (sem markdown, sem explicações):
{{"summary_personalizado":"2-3 frases em 1ª pessoa destacando fit com a vaga","mensagem_linkedin":"3 linhas diretas ao recrutador mencionando a stack da vaga","email_assunto":"assunto curto do email","email_corpo":"email objetivo: saudação + 1 parágrafo de experiência relevante + CTA"}}"""

    raw = ""
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.4,
            max_tokens=8000,
            timeout=120,
        )
        choice = resp.choices[0]
        finish = choice.finish_reason
        raw = choice.message.content or ""
        logger.info(f"Material: {len(raw)} chars, finish_reason={finish}")
        if not raw:
            logger.error(f"Resposta vazia. Dump: {choice.model_dump()}")
            return {}
        return json.loads(_strip_markdown_json(raw))
    except json.JSONDecodeError as e:
        logger.error(f"Erro ao parsear JSON do material: {e}\nConteúdo: {raw[:800]}")
        return {}
    except Exception as e:
        logger.error(f"Erro na geração de material ({type(e).__name__}): {e}")
        return {}
