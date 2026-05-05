"""
rag.py – Moteur de recherche RAG (Retrieval-Augmented Generation).

Concept pédagogique :
    RAG = Retrieval + Augmented + Generation

    Étapes :
        1. RETRIEVAL : on transforme la question en vecteur (embedding)
           puis on cherche dans l'index les K chunks les plus proches
           (recherche hybride : score BM25 + cosine similarity).

        2. AUGMENTATION : on injecte ces chunks dans le prompt système
           comme "contexte" pour le LLM.

        3. GENERATION : le LLM génère une réponse fondée uniquement
           sur ce contexte → moins d'hallucinations.

    Avantage vs Fine-tuning :
        - Pas besoin de ré-entraîner le modèle pour mettre à jour la KB.
        - Sources citables (on sait d'où vient l'info).
        - Coût bien moindre.
"""
import logging
from dataclasses import dataclass

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizableTextQuery
from openai import AzureOpenAI

from src.config import (
    AZURE_SEARCH_ENDPOINT,
    AZURE_SEARCH_API_KEY,
    AZURE_SEARCH_INDEX_NAME,
    AZURE_OPENAI_ENDPOINT,
    AZURE_OPENAI_API_KEY,
    AZURE_OPENAI_CHAT_DEPLOYMENT,
    AZURE_OPENAI_EMBED_DEPLOYMENT,
    AZURE_OPENAI_API_VERSION,
    TOP_K,
)
from src.ingestion.indexer import embed_texts

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    text: str
    source_url: str
    module_title: str
    certification: str
    score: float


@dataclass
class RAGResponse:
    answer: str
    sources: list[SearchResult]
    context_used: str


def hybrid_search(
    query: str,
    certification_filter: str | None = None,
    top_k: int = TOP_K,
) -> list[SearchResult]:
    """
    Recherche hybride (full-text BM25 + vecteur cosine).

    La recherche hybride est la meilleure pratique pour le RAG car :
    - BM25 est fort sur les mots exacts (noms de services, acronymes)
    - La recherche vectorielle capture la similarité sémantique

    Args:
        query               : question de l'utilisateur
        certification_filter: filtre optionnel (ex: "AZ-900")
        top_k               : nombre de résultats
    """
    search_client = SearchClient(
        endpoint=AZURE_SEARCH_ENDPOINT,
        index_name=AZURE_SEARCH_INDEX_NAME,
        credential=AzureKeyCredential(AZURE_SEARCH_API_KEY),
    )

    # Embedding de la query pour la recherche vectorielle
    query_vector = embed_texts([query])[0]

    # Filtre OData optionnel
    odata_filter = None
    if certification_filter:
        odata_filter = f"certification eq '{certification_filter}'"

    # Recherche hybride avec RRF (Reciprocal Rank Fusion)
    vector_query = VectorizableTextQuery(
        text=query,
        k_nearest_neighbors=top_k,
        fields="embedding",
    )

    results = search_client.search(
        search_text=query,         # full-text BM25
        vector_queries=[vector_query],  # vecteur cosine
        filter=odata_filter,
        select=["text", "source_url", "module_title", "certification"],
        top=top_k,
    )

    return [
        SearchResult(
            text=r["text"],
            source_url=r["source_url"],
            module_title=r["module_title"],
            certification=r["certification"],
            score=r.get("@search.score", 0.0),
        )
        for r in results
    ]


SYSTEM_PROMPT = """Tu es CertCoach, un expert Azure certifié qui aide les développeurs
à se préparer aux certifications Microsoft Azure.

Règles :
- Réponds UNIQUEMENT en te basant sur le contexte fourni.
- Si tu ne trouves pas l'information dans le contexte, dis-le clairement.
- Cite les sources (module_title) quand c'est pertinent.
- Sois précis et pédagogique. Utilise des exemples concrets quand c'est utile.
- Pour les questions techniques, donne des exemples de commandes ou de code Azure CLI / Bicep si pertinent.
- Réponds en français sauf si l'utilisateur écrit en anglais.

Contexte issu de la base de connaissances :
{context}
"""


def ask(
    question: str,
    certification_filter: str | None = None,
    chat_history: list[dict] | None = None,
) -> RAGResponse:
    """
    Point d'entrée principal du RAG.

    Args:
        question            : question de l'utilisateur
        certification_filter: restreindre la recherche à une certification
        chat_history        : historique de conversation (pour le contexte multi-tour)

    Returns:
        RAGResponse avec la réponse et les sources utilisées
    """
    # 1. RETRIEVAL
    search_results = hybrid_search(query=question, certification_filter=certification_filter)

    if not search_results:
        return RAGResponse(
            answer="Je n'ai pas trouvé d'informations pertinentes dans ma base de connaissances. "
                   "Essaie de reformuler ta question ou de lancer l'ingestion des documents.",
            sources=[],
            context_used="",
        )

    # 2. AUGMENTATION : construction du contexte
    context_parts = []
    for i, r in enumerate(search_results, 1):
        context_parts.append(
            f"[Source {i} – {r.module_title} ({r.certification})]\n{r.text}"
        )
    context = "\n\n---\n\n".join(context_parts)

    # 3. GENERATION
    openai_client = AzureOpenAI(
        azure_endpoint=AZURE_OPENAI_ENDPOINT,
        api_key=AZURE_OPENAI_API_KEY,
        api_version=AZURE_OPENAI_API_VERSION,
    )

    messages = [{"role": "system", "content": SYSTEM_PROMPT.format(context=context)}]

    # Historique de conversation (multi-turn)
    if chat_history:
        messages.extend(chat_history[-6:])  # garde les 3 derniers échanges

    messages.append({"role": "user", "content": question})

    response = openai_client.chat.completions.create(
        model=AZURE_OPENAI_CHAT_DEPLOYMENT,
        messages=messages,
        temperature=0.3,   # basse température = réponses factuelles
        max_tokens=1500,
    )

    answer = response.choices[0].message.content

    return RAGResponse(
        answer=answer,
        sources=search_results,
        context_used=context,
    )
