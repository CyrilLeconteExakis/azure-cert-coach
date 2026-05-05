"""
ingest_docs.py – Script d'ingestion des documents Microsoft Learn dans Azure AI Search.

Utilisation :
    python scripts/ingest_docs.py --cert AZ-900
    python scripts/ingest_docs.py --cert ALL
    python scripts/ingest_docs.py --cert AI-102 --max-units 15

Ce script :
    1. Crée l'index Azure AI Search s'il n'existe pas
    2. Scrape les learning paths Microsoft Learn pour la certification
    3. Découpe les textes en chunks
    4. Génère les embeddings via Azure OpenAI
    5. Indexe les chunks dans Azure AI Search
    6. Ingère aussi les cas d'usage depuis data/use_cases/

Conseil : lancer ce script une fois, puis relancer seulement
          quand la doc est mise à jour (nouveau service, changement de certification).
"""
import argparse
import json
import logging
import sys
from pathlib import Path

# Ajouter la racine du projet au path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import MSLEARN_PATHS, SUPPORTED_CERTIFICATIONS
from src.ingestion.scraper import scrape_learning_path
from src.ingestion.chunker import chunk_text
from src.ingestion.indexer import create_index_if_not_exists, index_chunks

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)
logger = logging.getLogger("ingest")


def ingest_use_cases(certification: str) -> int:
    """
    Ingère les cas d'usage depuis data/use_cases/<CERT>.json.

    Format attendu du JSON :
    [
      {
        "title": "Titre du cas d'usage",
        "content": "Description du scénario et de la solution recommandée...",
        "tags": ["storage", "blob", "redundancy"]
      }
    ]
    """
    use_case_file = Path(__file__).parent.parent / "data" / "use_cases" / f"{certification}.json"
    if not use_case_file.exists():
        logger.info(f"Pas de fichier de cas d'usage pour {certification}")
        return 0

    with open(use_case_file, "r", encoding="utf-8") as f:
        cases = json.load(f)

    all_chunks = []
    for case in cases:
        chunks = chunk_text(
            text=case["content"],
            source_url="data/use_cases/local",
            certification=certification,
            module_title=f"[USE CASE] {case['title']}",
        )
        all_chunks.extend(chunks)

    count = index_chunks(all_chunks)
    logger.info(f"{count} chunks de cas d'usage indexés pour {certification}")
    return count


def ingest_certification(certification: str, max_units: int = 30) -> None:
    """Pipeline complet d'ingestion pour une certification."""
    paths = MSLEARN_PATHS.get(certification, [])
    if not paths:
        logger.warning(f"Aucun learning path configuré pour {certification}. "
                       f"Ajoute les URLs dans src/config.py → MSLEARN_PATHS.")
        return

    logger.info(f"=== Ingestion {certification} ({len(paths)} learning paths) ===")
    total_chunks = 0

    for path_url in paths:
        logger.info(f"Scraping learning path : {path_url}")
        pages = scrape_learning_path(path_url, max_units=max_units)

        for page in pages:
            if not page.get("text"):
                continue
            chunks = chunk_text(
                text=page["text"],
                source_url=page["url"],
                certification=certification,
                module_title=page["title"],
            )
            count = index_chunks(chunks)
            total_chunks += count
            logger.info(f"  ✓ {page['title'][:60]} → {count} chunks")

    # Cas d'usage
    ingest_use_cases(certification)

    logger.info(f"=== {certification} terminé : {total_chunks} chunks au total ===")


def main():
    parser = argparse.ArgumentParser(description="Ingestion des docs Azure Cert Coach")
    parser.add_argument(
        "--cert",
        type=str,
        default="AZ-900",
        help="Code certification (ex: AZ-900) ou ALL pour tout ingérer",
    )
    parser.add_argument(
        "--max-units",
        type=int,
        default=30,
        help="Nombre max d'unités par learning path (défaut: 30)",
    )
    args = parser.parse_args()

    # Créer l'index si nécessaire
    logger.info("Vérification / création de l'index Azure AI Search…")
    create_index_if_not_exists()

    if args.cert.upper() == "ALL":
        for cert in SUPPORTED_CERTIFICATIONS:
            ingest_certification(cert, args.max_units)
    else:
        cert = args.cert.upper()
        if cert not in SUPPORTED_CERTIFICATIONS:
            logger.error(f"Certification inconnue : {cert}. Valeurs possibles : {list(SUPPORTED_CERTIFICATIONS.keys())}")
            sys.exit(1)
        ingest_certification(cert, args.max_units)


if __name__ == "__main__":
    main()
