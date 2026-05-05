"""
indexer.py – Crée l'index Azure AI Search et indexe les chunks vectorisés.

Concept pédagogique :
    1. On crée un index avec un champ vector (1536 ou 3072 dims selon le modèle).
    2. On génère les embeddings via Azure OpenAI (text-embedding-3-large).
    3. On pousse les documents dans l'index.
    4. La recherche hybride (keyword + vector) donne les meilleurs résultats pour du RAG.

Architecture :
    Document → Chunker → Embedder → Azure AI Search Index
                                         ↑
                                    (HNSW vector index)
"""
import logging
import uuid
from typing import Any

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
    SearchableField,
    VectorSearch,
    VectorSearchProfile,
)
from openai import AzureOpenAI

from src.config import (
    AZURE_SEARCH_ENDPOINT,
    AZURE_SEARCH_API_KEY,
    AZURE_SEARCH_INDEX_NAME,
    AZURE_OPENAI_ENDPOINT,
    AZURE_OPENAI_API_KEY,
    AZURE_OPENAI_EMBED_DEPLOYMENT,
    AZURE_OPENAI_API_VERSION,
)
from src.ingestion.chunker import Chunk

logger = logging.getLogger(__name__)

# Dimension pour text-embedding-3-large
VECTOR_DIMENSIONS = 3072


def get_index_client() -> SearchIndexClient:
    return SearchIndexClient(
        endpoint=AZURE_SEARCH_ENDPOINT,
        credential=AzureKeyCredential(AZURE_SEARCH_API_KEY),
    )


def get_search_client() -> SearchClient:
    return SearchClient(
        endpoint=AZURE_SEARCH_ENDPOINT,
        index_name=AZURE_SEARCH_INDEX_NAME,
        credential=AzureKeyCredential(AZURE_SEARCH_API_KEY),
    )


def create_index_if_not_exists() -> None:
    """
    Crée l'index Azure AI Search avec support hybride (texte + vecteur).

    Schéma de l'index :
        id            – clé unique
        text          – contenu textuel (full-text search)
        certification – ex: AZ-900, AI-102
        module_title  – titre du module Microsoft Learn
        source_url    – URL d'origine
        chunk_index   – position du chunk dans le document
        embedding     – vecteur float32 (HNSW)
    """
    client = get_index_client()

    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SearchableField(name="text", type=SearchFieldDataType.String, analyzer_name="en.lucene"),
        SimpleField(name="certification", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="module_title", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="source_url", type=SearchFieldDataType.String),
        SimpleField(name="chunk_index", type=SearchFieldDataType.Int32),
        SearchField(
            name="embedding",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=VECTOR_DIMENSIONS,
            vector_search_profile_name="hnsw-profile",
        ),
    ]

    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw-algo")],
        profiles=[VectorSearchProfile(name="hnsw-profile", algorithm_configuration_name="hnsw-algo")],
    )

    index = SearchIndex(
        name=AZURE_SEARCH_INDEX_NAME,
        fields=fields,
        vector_search=vector_search,
    )

    existing = [i.name for i in client.list_indexes()]
    if AZURE_SEARCH_INDEX_NAME not in existing:
        client.create_index(index)
        logger.info(f"Index '{AZURE_SEARCH_INDEX_NAME}' créé.")
    else:
        logger.info(f"Index '{AZURE_SEARCH_INDEX_NAME}' existe déjà.")


def embed_texts(texts: list[str]) -> list[list[float]]:
    """
    Génère les embeddings via Azure OpenAI.

    Astuce : on envoie par batch de 16 pour ne pas dépasser les rate limits.
    """
    openai_client = AzureOpenAI(
        azure_endpoint=AZURE_OPENAI_ENDPOINT,
        api_key=AZURE_OPENAI_API_KEY,
        api_version=AZURE_OPENAI_API_VERSION,
    )

    all_embeddings = []
    batch_size = 16

    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        response = openai_client.embeddings.create(
            input=batch,
            model=AZURE_OPENAI_EMBED_DEPLOYMENT,
        )
        all_embeddings.extend([item.embedding for item in response.data])

    return all_embeddings


def index_chunks(chunks: list[Chunk]) -> int:
    """
    Génère les embeddings et indexe les chunks dans Azure AI Search.

    Returns:
        Nombre de documents indexés.
    """
    if not chunks:
        return 0

    # Générer les embeddings
    texts = [c.text for c in chunks]
    logger.info(f"Génération de {len(texts)} embeddings...")
    embeddings = embed_texts(texts)

    # Préparer les documents
    documents: list[dict[str, Any]] = []
    for chunk, embedding in zip(chunks, embeddings):
        documents.append(
            {
                "id": str(uuid.uuid4()),
                "text": chunk.text,
                "certification": chunk.certification,
                "module_title": chunk.module_title,
                "source_url": chunk.source_url,
                "chunk_index": chunk.chunk_index,
                "embedding": embedding,
            }
        )

    # Uploader par batch de 100 (limite Azure AI Search)
    search_client = get_search_client()
    uploaded = 0
    for i in range(0, len(documents), 100):
        batch = documents[i : i + 100]
        results = search_client.upload_documents(documents=batch)
        uploaded += sum(1 for r in results if r.succeeded)

    logger.info(f"{uploaded}/{len(chunks)} chunks indexés.")
    return uploaded
