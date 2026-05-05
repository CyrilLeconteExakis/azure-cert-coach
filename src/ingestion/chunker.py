"""
chunker.py – Découpe des textes longs en chunks avec chevauchement.

Concept pédagogique :
    Le chunking est une étape CRITIQUE du RAG. Si les chunks sont trop grands,
    le LLM reçoit trop de contexte non pertinent. Trop petits, on perd le contexte
    sémantique. Un chevauchement (overlap) permet de ne pas couper en milieu d'idée.
"""
import re
from dataclasses import dataclass
from typing import Iterator

import tiktoken

from src.config import CHUNK_SIZE, CHUNK_OVERLAP


@dataclass
class Chunk:
    text: str
    source_url: str
    certification: str
    module_title: str
    chunk_index: int
    token_count: int


def _count_tokens(text: str, model: str = "text-embedding-3-large") -> int:
    """Compte les tokens pour éviter de dépasser les limites du modèle d'embedding."""
    try:
        enc = tiktoken.encoding_for_model(model)
    except KeyError:
        enc = tiktoken.get_encoding("cl100k_base")
    return len(enc.encode(text))


def split_into_sentences(text: str) -> list[str]:
    """Découpe un texte en phrases pour des chunks respectueux du sens."""
    # Simplifié : on coupe aux fins de phrases et aux sauts de ligne doubles
    sentences = re.split(r"(?<=[.!?])\s+|\n{2,}", text)
    return [s.strip() for s in sentences if s.strip()]


def chunk_text(
    text: str,
    source_url: str,
    certification: str,
    module_title: str,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> list[Chunk]:
    """
    Découpe `text` en chunks de taille ~chunk_size caractères
    avec un chevauchement de ~chunk_overlap caractères.

    Approche sentence-aware : on ne coupe pas une phrase en deux.
    """
    sentences = split_into_sentences(text)
    chunks: list[Chunk] = []
    current_chars = 0
    current_sentences: list[str] = []
    idx = 0

    for sentence in sentences:
        current_sentences.append(sentence)
        current_chars += len(sentence) + 1  # +1 pour l'espace

        if current_chars >= chunk_size:
            chunk_text_str = " ".join(current_sentences)
            chunks.append(
                Chunk(
                    text=chunk_text_str,
                    source_url=source_url,
                    certification=certification,
                    module_title=module_title,
                    chunk_index=idx,
                    token_count=_count_tokens(chunk_text_str),
                )
            )
            idx += 1

            # Overlap : on garde les dernières phrases pour le prochain chunk
            overlap_chars = 0
            keep = []
            for s in reversed(current_sentences):
                if overlap_chars < chunk_overlap:
                    keep.insert(0, s)
                    overlap_chars += len(s) + 1
                else:
                    break
            current_sentences = keep
            current_chars = overlap_chars

    # Dernier chunk résiduel
    if current_sentences:
        chunk_text_str = " ".join(current_sentences)
        chunks.append(
            Chunk(
                text=chunk_text_str,
                source_url=source_url,
                certification=certification,
                module_title=module_title,
                chunk_index=idx,
                token_count=_count_tokens(chunk_text_str),
            )
        )

    return chunks
