"""
scraper.py – Récupère le contenu des pages Microsoft Learn.

Concept pédagogique :
    Microsoft Learn est une source publique. On scrape les modules pour alimenter
    notre base de connaissances. En production, on préfèrerait l'API officielle ou
    des PDF exportés car le scraping est fragile face aux mises à jour du site.

    Remarque : respecter les CGU de Microsoft Learn. Usage éducatif uniquement.
"""
import time
import logging
from typing import Optional

import requests
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; AzureCertCoach/1.0; educational-use)"
    )
}

# Délai poli entre les requêtes (secondes)
POLITE_DELAY = 1.5


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
def _fetch_page(url: str) -> Optional[str]:
    """Télécharge une page HTML avec retry automatique."""
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    return resp.text


def extract_text_from_learn_page(url: str) -> dict:
    """
    Extrait le texte principal d'une page Microsoft Learn.

    Retourne un dict avec :
        - title     : titre du module
        - text      : contenu texte nettoyé
        - url       : URL source
        - sub_pages : liens vers les unités du module
    """
    logger.info(f"Scraping: {url}")
    html = _fetch_page(url)
    if not html:
        return {}

    soup = BeautifulSoup(html, "lxml")

    # Titre du module
    title_tag = soup.find("h1") or soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else "Untitled"

    # Contenu principal : div#main-column ou article
    main = (
        soup.find("div", id="main-column")
        or soup.find("main")
        or soup.find("article")
    )
    if not main:
        main = soup

    # Supprimer les nav, footer, scripts, styles
    for tag in main.find_all(["nav", "footer", "script", "style", "aside"]):
        tag.decompose()

    text = main.get_text(separator=" ", strip=True)

    # Récupérer les liens vers les unités du learning path
    sub_pages = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/training/modules/" in href or "/training/units/" in href:
            full = href if href.startswith("http") else f"https://learn.microsoft.com{href}"
            if full not in sub_pages:
                sub_pages.append(full)

    return {"title": title, "text": text, "url": url, "sub_pages": sub_pages}


def scrape_learning_path(path_url: str, max_units: int = 30) -> list[dict]:
    """
    Scrape un learning path complet et ses unités.

    Args:
        path_url  : URL du learning path Microsoft Learn
        max_units : nombre maximum d'unités à scraper (pour les tests)

    Returns:
        Liste de dicts {title, text, url} pour chaque unité
    """
    results = []
    path_data = extract_text_from_learn_page(path_url)
    if not path_data:
        return results

    # Page parente
    results.append(
        {
            "title": path_data["title"],
            "text": path_data["text"],
            "url": path_data["url"],
        }
    )

    # Unités
    for unit_url in path_data.get("sub_pages", [])[:max_units]:
        time.sleep(POLITE_DELAY)
        unit_data = extract_text_from_learn_page(unit_url)
        if unit_data and unit_data.get("text"):
            results.append(
                {
                    "title": unit_data["title"],
                    "text": unit_data["text"],
                    "url": unit_data["url"],
                }
            )

    logger.info(f"Scraped {len(results)} pages from {path_url}")
    return results
