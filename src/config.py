"""
config.py – Centralise tous les paramètres issus des variables d'environnement.
"""
import os
from dotenv import load_dotenv

load_dotenv()


# ── Azure OpenAI ──────────────────────────────────────────────
AZURE_OPENAI_ENDPOINT = os.environ["AZURE_OPENAI_ENDPOINT"]
AZURE_OPENAI_API_KEY = os.environ["AZURE_OPENAI_API_KEY"]
AZURE_OPENAI_CHAT_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-4o")
AZURE_OPENAI_EMBED_DEPLOYMENT = os.getenv(
    "AZURE_OPENAI_EMBED_DEPLOYMENT", "text-embedding-3-large"
)
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview")

# ── Azure AI Search ───────────────────────────────────────────
AZURE_SEARCH_ENDPOINT = os.environ["AZURE_SEARCH_ENDPOINT"]
AZURE_SEARCH_API_KEY = os.environ["AZURE_SEARCH_API_KEY"]
AZURE_SEARCH_INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX_NAME", "azure-cert-knowledge")

# ── Azure Blob Storage ────────────────────────────────────────
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "")
AZURE_STORAGE_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER_NAME", "cert-documents")

# ── Paramètres RAG ────────────────────────────────────────────
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))
TOP_K = int(os.getenv("TOP_K", "5"))

# ── Certifications supportées ─────────────────────────────────
SUPPORTED_CERTIFICATIONS = {
    "AZ-900": "Azure Fundamentals",
    "AZ-104": "Azure Administrator",
    "AZ-204": "Developing Solutions for Microsoft Azure",
    "AZ-305": "Azure Solutions Architect Expert",
    "AI-900": "Azure AI Fundamentals",
    "AI-102": "Azure AI Engineer Associate",
    "DP-900": "Azure Data Fundamentals",
    "DP-203": "Azure Data Engineer Associate",
    "SC-900": "Security, Compliance, and Identity Fundamentals",
}

# ── URLs Microsoft Learn par certification ────────────────────
MSLEARN_PATHS = {
    "AZ-900": [
        "https://learn.microsoft.com/en-us/training/paths/azure-fundamentals-describe-azure-architecture-services/",
        "https://learn.microsoft.com/en-us/training/paths/describe-azure-compute-networking-services/",
        "https://learn.microsoft.com/en-us/training/paths/describe-azure-storage-services/",
        "https://learn.microsoft.com/en-us/training/paths/describe-azure-identity-access-security/",
        "https://learn.microsoft.com/en-us/training/paths/describe-azure-management-governance/",
    ],
    "AI-900": [
        "https://learn.microsoft.com/en-us/training/paths/get-started-with-artificial-intelligence-on-azure/",
        "https://learn.microsoft.com/en-us/training/paths/explore-computer-vision-microsoft-azure/",
        "https://learn.microsoft.com/en-us/training/paths/explore-natural-language-processing/",
        "https://learn.microsoft.com/en-us/training/paths/explore-fundamentals-of-generative-ai/",
    ],
    "AI-102": [
        "https://learn.microsoft.com/en-us/training/paths/prepare-for-ai-engineering/",
        "https://learn.microsoft.com/en-us/training/paths/provision-manage-azure-cognitive-services/",
        "https://learn.microsoft.com/en-us/training/paths/process-translate-text-azure-cognitive-services/",
        "https://learn.microsoft.com/en-us/training/paths/create-conversational-ai-solutions/",
        "https://learn.microsoft.com/en-us/training/paths/create-computer-vision-solutions-azure-cognitive-services/",
    ],
    "AZ-104": [
        "https://learn.microsoft.com/en-us/training/paths/az-104-manage-identities-governance/",
        "https://learn.microsoft.com/en-us/training/paths/az-104-manage-storage/",
        "https://learn.microsoft.com/en-us/training/paths/az-104-manage-compute-resources/",
        "https://learn.microsoft.com/en-us/training/paths/az-104-manage-virtual-networks/",
        "https://learn.microsoft.com/en-us/training/paths/az-104-monitor-backup-resources/",
    ],
}
