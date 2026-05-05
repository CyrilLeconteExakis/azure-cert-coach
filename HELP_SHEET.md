| Fichier                       | Rôle	                                                                                               | Statut dans le projet                                                        |
|-------------------------------|------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|
| src/config.py                 | Centralise toute la configuration (lecture des variables d'env injectées par ACA/Key Vault)          | À adapter, sera le seul fichier de config de l'app                           |
| src/app.py	                | Interface Streamlit (chat + QCM + stats)                                                             | Point d'entrée de l'UI — à construire                                        |
| src/agent/rag.py	            | Moteur RAG : embed la question → recherche hybride AI Search → génère la réponse GPT-4o avec sources | Cœur de l'app — à implémenter (étape 3 du brief)                             | 
| src/agent/qcm_generator.py	| Génère les QCM en JSON via RAG + LLM, mélange les questions                                          | À implémenter (étape 4)                                                      |
| src/agent/prompts.py	        | Templates de prompts (few-shot, JSON structuré, 3 types de questions)                                | À affiner selon les résultats obtenus                                        |
| src/ingestion/scraper.py	    | Scrape les pages MS Learn (BeautifulSoup + rate limiting)                                            | Point de départ pour l'étape 1 - récrire en Container Apps Job               |
| src/ingestion/chunker.py	    | Découpe les textes en chunks avec overlap (tiktoken)                                                 | Référence uniquement - Text Split Skill d'AI Search qui fait ça              |
| src/ingestion/indexer.py	    | Crée l'index AI Search et pousse les chunks vectorisés                                               | Référence uniquement — remplacé par l'Integrated Vectorization               |
| scripts/ingest_docs.py        | Orchestrateur CLI du pipeline scraper → chunker → indexer                                            | Référence uniquement — remplacé par le Container Apps Job + l'Indexer natif  |


En résumé : src/ingestion/ et scripts/ sont des références pédagogiques pour comprendre ce qu'Azure fait en coulisses. Il ne faut implémenter que src/scraper/ (version Job) et src/ml/ (clustering + fine-tuning) depuis zéro.