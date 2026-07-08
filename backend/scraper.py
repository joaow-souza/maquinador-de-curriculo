import logging
import random
import time
import hashlib
import xml.etree.ElementTree as ET
from pathlib import Path
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36 Edg/123.0.0.0",
]


def get_headers():
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
    }


def delay():
    time.sleep(random.uniform(2.0, 4.0))


def vaga_id(titulo: str, empresa: str) -> str:
    key = f"{titulo.lower().strip()}|{empresa.lower().strip()}"
    return hashlib.md5(key.encode()).hexdigest()


# ── LinkedIn ──────────────────────────────────────────────────────────────────

def scrape_linkedin(keyword: str, location: str) -> list[dict]:
    logger.info(f"[LINKEDIN] Buscando: '{keyword}' em '{location}'")
    vagas = []
    try:
        session = requests.Session()
        session.headers.update(get_headers())
        location_map = {
            "curitiba": "Curitiba, Paraná, Brasil",
            "remoto": "Remote",
            "brasil": "Brasil",
        }
        loc = location_map.get(location.lower(), location)
        url = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
        params = {"keywords": keyword, "location": loc, "start": 0, "count": 25}
        resp = session.get(url, params=params, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        cards = soup.find_all("li")
        logger.info(f"[LINKEDIN] Encontradas {len(cards)} vagas para '{keyword}'")
        for card in cards:
            try:
                titulo_el = card.find("h3", class_="base-search-card__title")
                empresa_el = card.find("h4", class_="base-search-card__subtitle")
                local_el = card.find("span", class_="job-search-card__location")
                link_el = card.find("a", class_="base-card__full-link")
                if not titulo_el:
                    continue
                titulo = titulo_el.get_text(strip=True)
                empresa = empresa_el.get_text(strip=True) if empresa_el else "Não informado"
                local = local_el.get_text(strip=True) if local_el else location
                link = link_el["href"] if link_el else ""
                vagas.append({
                    "titulo": titulo,
                    "empresa": empresa,
                    "localidade": local,
                    "descricao": "",
                    "url": link.split("?")[0] if link else "",
                    "fonte": "linkedin",
                    "keyword_busca": keyword,
                    "salario": None,
                    "_dedup_key": vaga_id(titulo, empresa),
                })
            except Exception:
                continue
        delay()
    except Exception as e:
        logger.error(f"[LINKEDIN] Erro ao buscar '{keyword}': {e}")
    return vagas


# ── Indeed RSS ────────────────────────────────────────────────────────────────

def scrape_indeed(keyword: str, location: str) -> list[dict]:
    """Usa o feed RSS do Indeed BR — muito menos bloqueado que o HTML."""
    logger.info(f"[INDEED] Buscando: '{keyword}' em '{location}'")
    vagas = []
    try:
        session = requests.Session()
        session.headers.update({
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "application/rss+xml, application/xml, text/xml, */*",
        })
        location_map = {"curitiba": "Curitiba, PR", "remoto": "", "brasil": ""}
        loc = location_map.get(location.lower(), location)
        params = {"q": keyword, "l": loc, "sort": "date", "limit": 25}
        resp = session.get("https://br.indeed.com/rss", params=params, timeout=20)
        resp.raise_for_status()

        root = ET.fromstring(resp.content)
        items = root.findall(".//item")
        logger.info(f"[INDEED] Encontradas {len(items)} vagas para '{keyword}'")

        for item in items:
            def tag(name):
                el = item.find(name)
                return el.text.strip() if el is not None and el.text else ""

            titulo = tag("title")
            empresa = tag("source") or tag("{http://purl.org/dc/elements/1.1/}creator") or "Não informado"
            link = tag("link")
            descricao_raw = tag("description")
            descricao = BeautifulSoup(descricao_raw, "html.parser").get_text(" ", strip=True) if descricao_raw else ""
            local_raw = tag("title")  # título do Indeed costuma ter "- Curitiba"
            local = location

            if titulo:
                vagas.append({
                    "titulo": titulo,
                    "empresa": empresa,
                    "localidade": local,
                    "descricao": descricao,
                    "url": link,
                    "fonte": "indeed",
                    "keyword_busca": keyword,
                    "salario": None,
                    "_dedup_key": vaga_id(titulo, empresa),
                })
        delay()
    except Exception as e:
        logger.error(f"[INDEED] Erro ao buscar '{keyword}': {e}")
    return vagas


# ── Infojobs ──────────────────────────────────────────────────────────────────

def scrape_infojobs(keyword: str, location: str) -> list[dict]:
    logger.info(f"[INFOJOBS] Buscando: '{keyword}' em '{location}'")
    vagas = []
    try:
        session = requests.Session()
        headers = get_headers()
        headers["Referer"] = "https://www.infojobs.com.br/"
        session.headers.update(headers)

        params = {"palabra": keyword, "page": 1}
        if location.lower() not in ("remoto", "brasil", "remote"):
            params["provincia"] = location

        resp = session.get("https://www.infojobs.com.br/empregos.aspx", params=params, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Tenta múltiplos seletores (layout do Infojobs muda com frequência)
        cards = (
            soup.find_all("li", attrs={"data-jobid": True})
            or soup.find_all("div", attrs={"data-jobid": True})
            or soup.find_all("article", class_=lambda c: c and "offer" in (c or "").lower())
            or soup.select("ul.ij-OfferList li")
            or soup.select("[class*='OfferCard']")
        )
        logger.info(f"[INFOJOBS] Encontradas {len(cards)} vagas para '{keyword}'")

        for card in cards:
            try:
                titulo_el = (
                    card.find("a", attrs={"data-jobid": True})
                    or card.find("h2")
                    or card.find("h3")
                )
                empresa_el = card.find(class_=lambda c: c and any(x in (c or "") for x in ("company", "employer", "empresa")))
                local_el = card.find(class_=lambda c: c and any(x in (c or "") for x in ("location", "city", "cidade")))
                link_el = card.find("a", href=True)
                if not titulo_el:
                    continue
                titulo = titulo_el.get_text(strip=True)
                empresa = empresa_el.get_text(strip=True) if empresa_el else "Não informado"
                local = local_el.get_text(strip=True) if local_el else location
                href = link_el["href"] if link_el else ""
                full_url = f"https://www.infojobs.com.br{href}" if href.startswith("/") else href
                vagas.append({
                    "titulo": titulo,
                    "empresa": empresa,
                    "localidade": local,
                    "descricao": "",
                    "url": full_url,
                    "fonte": "infojobs",
                    "keyword_busca": keyword,
                    "salario": None,
                    "_dedup_key": vaga_id(titulo, empresa),
                })
            except Exception:
                continue
        delay()
    except Exception as e:
        logger.error(f"[INFOJOBS] Erro ao buscar '{keyword}': {e}")
    return vagas


# ── Fetch descrição LinkedIn ──────────────────────────────────────────────────

def fetch_linkedin_description(url: str) -> str:
    """Busca a descrição completa de uma vaga do LinkedIn pela URL."""
    if not url or "linkedin.com" not in url:
        return ""
    try:
        session = requests.Session()
        session.headers.update({
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8",
        })
        resp = session.get(url, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Tenta múltiplos seletores — o LinkedIn muda o HTML com frequência
        desc_el = (
            soup.find("div", class_="show-more-less-html__markup")
            or soup.find("div", class_=lambda c: c and "description__text" in (c or ""))
            or soup.find("section", class_=lambda c: c and "description" in (c or ""))
            or soup.find("div", {"class": lambda c: c and "job-details" in (c or "")})
        )

        if desc_el:
            text = desc_el.get_text(separator="\n", strip=True)
            logger.info(f"[LINKEDIN] Descrição obtida: {len(text)} chars de {url}")
            return text

        # Fallback: tenta extrair JSON-LD embutido na página
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                import json as _json
                data = _json.loads(script.string or "")
                desc = data.get("description", "")
                if desc:
                    text = BeautifulSoup(desc, "html.parser").get_text("\n", strip=True)
                    logger.info(f"[LINKEDIN] Descrição via JSON-LD: {len(text)} chars")
                    return text
            except Exception:
                continue

        logger.warning(f"[LINKEDIN] Não encontrou descrição em {url}")
        return ""
    except Exception as e:
        logger.warning(f"[LINKEDIN] Erro ao buscar descrição de {url}: {e}")
        return ""


# ── Dedup + main ──────────────────────────────────────────────────────────────

def deduplicate(vagas: list[dict], existing_keys: set[str]) -> list[dict]:
    seen = set()
    result = []
    for v in vagas:
        key = v.get("_dedup_key", "")
        if key and key not in seen and key not in existing_keys:
            seen.add(key)
            result.append(v)
    return result


def scrape_all(keywords: list[str], locations: list[str], existing_keys: set[str] = None) -> list[dict]:
    if existing_keys is None:
        existing_keys = set()

    all_vagas = []
    # Indeed e Infojobs bloqueiam via IP/403 — só LinkedIn funciona de forma confiável
    scrapers = [scrape_linkedin]

    for keyword in keywords:
        for location in locations:
            for scraper in scrapers:
                try:
                    vagas = scraper(keyword, location)
                    all_vagas.extend(vagas)
                except Exception as e:
                    logger.error(f"Scraper {scraper.__name__} falhou: {e}")

    logger.info(f"Total bruto: {len(all_vagas)} vagas antes da deduplicação")
    unique = deduplicate(all_vagas, existing_keys)
    logger.info(f"Total após deduplicação: {len(unique)} vagas novas")
    return unique
