"""
qcm_generator.py – Génère des QCM de préparation à la certification Azure.

Flux :
    1. Rechercher dans l'index les chunks pertinents pour le topic demandé
    2. Injecter ces chunks dans le prompt (RAG)
    3. Demander au LLM de générer les questions au format JSON
    4. Parser et valider le JSON retourné
    5. Mélanger les questions pour éviter les biais d'ordre

Concept pédagogique :
    Pourquoi RAG + QCM ?
    Sans RAG, le LLM génère des questions génériques.
    Avec RAG sur la doc Microsoft Learn, les questions sont
    ancrées dans la vraie matière d'examen.
"""
import json
import logging
import random
from dataclasses import dataclass, field
from typing import Literal

from openai import AzureOpenAI

from src.agent.prompts import QCM_SYSTEM_PROMPT, QCM_USER_PROMPT, TRICK_PROMPT_ADDITION
from src.agent.rag import hybrid_search
from src.config import (
    AZURE_OPENAI_ENDPOINT,
    AZURE_OPENAI_API_KEY,
    AZURE_OPENAI_CHAT_DEPLOYMENT,
    AZURE_OPENAI_API_VERSION,
    TOP_K,
)

logger = logging.getLogger(__name__)

QuestionType = Literal["KNOWLEDGE", "SCENARIO", "TRICKY"]
Difficulty = Literal["EASY", "MEDIUM", "HARD"]


@dataclass
class QCMQuestion:
    id: int
    type: QuestionType
    difficulty: Difficulty
    question: str
    options: dict[str, str]
    correct_answer: str
    explanation: str
    source_module: str
    user_answer: str | None = None

    @property
    def is_correct(self) -> bool:
        return self.user_answer == self.correct_answer


@dataclass
class QCMSession:
    certification: str
    topic: str
    questions: list[QCMQuestion] = field(default_factory=list)
    score: int = 0
    total: int = 0

    def compute_score(self) -> dict:
        answered = [q for q in self.questions if q.user_answer is not None]
        correct = sum(1 for q in answered if q.is_correct)
        return {
            "correct": correct,
            "total": len(answered),
            "percent": round(correct / len(answered) * 100, 1) if answered else 0,
            "by_type": {
                t: {
                    "correct": sum(1 for q in answered if q.type == t and q.is_correct),
                    "total": sum(1 for q in answered if q.type == t),
                }
                for t in ("KNOWLEDGE", "SCENARIO", "TRICKY")
            },
        }


def _parse_qcm_json(raw: str) -> list[dict]:
    """
    Parse robuste du JSON retourné par le LLM.
    Le LLM peut parfois ajouter des backticks markdown → on les nettoie.
    """
    # Nettoyer les blocs markdown ```json ... ```
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        cleaned = "\n".join(lines[1:-1]) if lines[-1] == "```" else "\n".join(lines[1:])

    # Chercher le tableau JSON
    start = cleaned.find("[")
    end = cleaned.rfind("]") + 1
    if start == -1 or end == 0:
        raise ValueError(f"Aucun tableau JSON trouvé dans la réponse : {cleaned[:200]}")

    return json.loads(cleaned[start:end])


def generate_qcm(
    certification: str,
    topic: str,
    n_questions: int = 10,
    include_tricky: bool = True,
) -> QCMSession:
    """
    Génère un QCM complet sur un topic.

    Args:
        certification  : ex "AZ-900", "AI-102"
        topic          : sujet spécifique ex "Azure Storage", "Virtual Networks"
        n_questions    : nombre de questions à générer (5-20 recommandé)
        include_tricky : inclure des questions de type piège

    Returns:
        QCMSession prête à être utilisée
    """
    # 1. Retrieval : chercher le contexte pertinent
    search_query = f"{topic} {certification} Azure certification"
    results = hybrid_search(
        query=search_query,
        certification_filter=certification,
        top_k=min(TOP_K + 3, 8),  # plus de contexte pour la génération
    )

    if not results:
        # Fallback sans filtre de certification
        results = hybrid_search(query=search_query, top_k=8)

    context = "\n\n---\n\n".join(
        f"[{r.module_title}]\n{r.text}" for r in results
    )

    # 2. Construction du prompt
    system = QCM_SYSTEM_PROMPT
    if include_tricky:
        system += TRICK_PROMPT_ADDITION

    user_msg = QCM_USER_PROMPT.format(
        n=n_questions,
        topic=topic,
        certification=certification,
        context=context[:8000],  # limite de tokens du contexte
    )

    # 3. Appel LLM
    openai_client = AzureOpenAI(
        azure_endpoint=AZURE_OPENAI_ENDPOINT,
        api_key=AZURE_OPENAI_API_KEY,
        api_version=AZURE_OPENAI_API_VERSION,
    )

    response = openai_client.chat.completions.create(
        model=AZURE_OPENAI_CHAT_DEPLOYMENT,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.7,    # un peu de créativité pour varier les questions
        max_tokens=4000,
        response_format={"type": "json_object"},  # forcer JSON mode (GPT-4o)
    )

    raw = response.choices[0].message.content

    # 4. Parse et validation
    try:
        # GPT-4o en json_object peut wrapper dans une clé
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            # Chercher la liste dans les valeurs
            questions_data = next(
                (v for v in parsed.values() if isinstance(v, list)), []
            )
        else:
            questions_data = parsed
    except json.JSONDecodeError:
        questions_data = _parse_qcm_json(raw)

    questions = []
    for i, q in enumerate(questions_data[:n_questions], 1):
        try:
            questions.append(
                QCMQuestion(
                    id=i,
                    type=q.get("type", "KNOWLEDGE"),
                    difficulty=q.get("difficulty", "MEDIUM"),
                    question=q["question"],
                    options=q["options"],
                    correct_answer=q["correct_answer"],
                    explanation=q["explanation"],
                    source_module=q.get("source_module", "Microsoft Learn"),
                )
            )
        except KeyError as e:
            logger.warning(f"Question {i} mal formée, champ manquant : {e}")

    # 5. Mélanger les questions
    random.shuffle(questions)
    for i, q in enumerate(questions, 1):
        q.id = i

    return QCMSession(
        certification=certification,
        topic=topic,
        questions=questions,
    )
