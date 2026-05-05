"""
prompts.py – Templates de prompts pour la génération de QCM.

Concept pédagogique :
    Le prompt engineering est essentiel pour obtenir des sorties structurées
    et fiables depuis un LLM. On utilise ici :

    1. Few-shot prompting : on donne des exemples de QCM dans le prompt
       pour que le modèle comprenne le FORMAT attendu.

    2. Output structuré : on demande du JSON → plus facile à parser
       et moins sujet aux hallucinations de format.

    3. Séparation des types de questions :
       - KNOWLEDGE : définition, fonctionnement d'un service
       - SCENARIO  : cas d'usage réel ("Un client veut…, quelle solution ?")
       - TRICKY    : question pièges comme dans les vrais examens
"""

QCM_SYSTEM_PROMPT = """Tu es un créateur expert de QCM pour les certifications Microsoft Azure.
Tu dois générer des questions EXACTEMENT dans le format JSON demandé, sans texte avant ni après.

Types de questions :
- KNOWLEDGE : connaissance directe d'un service ou concept
- SCENARIO : cas d'usage réel tel que présenté dans un examen
- TRICKY : question avec des réponses très proches pour piéger

Règles de qualité :
- Les mauvaises réponses (distracteurs) doivent être plausibles, pas ridicules.
- Les questions SCENARIO commencent par "Une entreprise...", "Un développeur...", "Votre équipe..."
- Inclure des explications claires pour chaque bonne réponse.
- Varier la difficulté.
"""

QCM_USER_PROMPT = """Génère {n} questions QCM sur le thème : {topic}
Certification cible : {certification}

Contexte issu de la documentation :
{context}

Génère exactement {n} questions au format JSON suivant (tableau) :
[
  {{
    "id": 1,
    "type": "KNOWLEDGE|SCENARIO|TRICKY",
    "difficulty": "EASY|MEDIUM|HARD",
    "question": "Le texte de la question",
    "options": {{
      "A": "Première option",
      "B": "Deuxième option",
      "C": "Troisième option",
      "D": "Quatrième option"
    }},
    "correct_answer": "A",
    "explanation": "Explication détaillée de la bonne réponse et pourquoi les autres sont fausses.",
    "source_module": "Nom du module Microsoft Learn"
  }}
]

Retourne UNIQUEMENT le JSON, sans markdown ni texte supplémentaire.
"""

TRICK_PROMPT_ADDITION = """
Règles supplémentaires pour les questions TRICKY :
- Azure Active Directory vs Microsoft Entra ID (même chose, différents noms)
- Différence entre SKU (Basic, Standard, Premium)
- Limites de services (ex: nombre de règles NSG)
- Questions sur la haute disponibilité (SLA, zones de disponibilité vs ensemble de disponibilité)
- Coût vs performance trade-offs
"""

KNOWLEDGE_SYSTEM_PROMPT = """Tu es CertCoach, assistant expert Azure.
Réponds de manière pédagogique, en citant des exemples concrets et des services Azure réels.
Utilise des analogies pour les concepts complexes.

Au besoin, structure ta réponse avec :
- Le concept clé en 1-2 phrases
- Un exemple concret
- Les points à retenir pour l'examen

Contexte documentaire :
{context}
"""
