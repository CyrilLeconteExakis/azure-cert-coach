# ☁️ Azure Cert Coach – Brief Projet Alternant

> **Document de cadrage** — À lire attentivement avant de commencer.  
> Ce brief décrit le contexte, le besoin, l'architecture cible et les étapes de réalisation.  
> L'objectif est que tu construises toi-même la solution, en cherchant la documentation, en faisant des choix techniques et en les justifiant.

---

## 1. Contexte

Les certifications Microsoft Azure (AZ-900, AI-102, AZ-104, etc.) sont des jalons importants pour tout profil cloud.  
Préparer une certification demande de maîtriser à la fois des **concepts théoriques** (services, architectures, SLA) et des **cas d'usage pratiques** tels qu'on les retrouve dans les QCM d'examen ("Une entreprise veut… quelle solution Azure recommandes-tu ?").

Microsoft met à disposition une excellente documentation sur [Microsoft Learn](https://learn.microsoft.com), mais il n'existe pas d'outil qui :
- réponde à des questions précises en citant la source exacte
- génère des QCM personnalisés sur un thème donné
- adapte le niveau et le type de questions à l'apprenant

---

## 2. Besoin

Tu dois concevoir et développer **Azure Cert Coach**, une application web qui permet à un apprenant de :

| Fonctionnalité                             | Description                                                                                                           |
|--------------------------------------------|-----------------------------------------------------------------------------------------------------------------------|
| **Scraping automatique**                   | Collecter la documentation Microsoft Learn de façon automatique et programmatique, et la déposer dans le cloud        |
| **Chat documentaire**                      | Poser une question sur une certification Azure et recevoir une réponse sourcée depuis la documentation collectée      |
| **Générateur de QCM**                      | Choisir une certification, un thème et un nombre de questions, puis passer un QCM avec correction et explications     |
| **Clustering de la base de connaissances** | Visualiser les thèmes qui se dégagent naturellement des documents ingérés, grâce au Machine Learning non supervisé    |
| **Fine-tuning du modèle**                  | Améliorer la qualité des réponses en entraînant un modèle sur les paires question/réponse produites par l'application |
| **Suivi de progression**                   | Visualiser son score par type de question (connaissance, scénario, question piège)                                    |                 

La particularité de cette application : les réponses et les questions doivent être **ancrées dans la vraie documentation Azure**, pas générées de mémoire par le LLM. C'est ce qu'on appelle le pattern **RAG (Retrieval-Augmented Generation)**.

---

## 3. Architecture cible

L'ensemble de l'application et des traitements doit tourner **dans Azure**. Aucune commande ne s'exécute sur ta machine en production : ni l'interface, ni le scraping, ni le ML.

```
┌───────────────────────────────────────────────────────────────────────────┐
│                              Resource Group                               │
│                                                                           │
│  ┌───────────────────────────────────────────────────────────────────┐    │
│  │               Azure Container Apps Environment                    │    │
│  │                                                                   │    │
│  │  ┌────────────────────────────────────────────────────────────┐   │    │
│  │  │  Container App  « cert-coach-ui »                          │   │    │
│  │  │  Streamlit (HTTPS)  –  scale-to-zero                       │   │    │
│  │  └────────────────────────────┬───────────────────────────────┘   │    │
│  │                               │ Managed Identity                  │    │
│  │  ┌────────────────────────────────────────────────────────────┐   │    │
│  │  │  Container Apps Job  « scraper-job »                       │   │    │
│  │  │  Python – scrape MS Learn → pousse .txt dans Blob Storage  │   │    │
│  │  │  Schedule (cron) ou déclenchement manuel                   │   │    │
│  │  └────────────────────────────┬───────────────────────────────┘   │    │
│  └───────────────────────────────┼───────────────────────────────────┘    │
│                                  │ Managed Identity                       │
│      ┌───────────────────────────▼────────────────────────┐               │
│      │              Azure Key Vault                       │               │
│      │  Endpoints + clés (zéro secret dans le code)       │               │
│      └────────────────────────────────────────────────────┘               │
│                                                                           │
│  ┌──────────────┐  ┌────────────────────────────────┐  ┌────────────────┐ │
│  │ Azure OpenAI │  │      Azure AI Search           │  │  Blob Storage  │ │
│  │ GPT-4o       │  │  Indexer ← Blob Storage        │  │  Documents .txt│ │
│  │ Embeddings   │◄─┤  Skillset (Text Split)         │◄─│  (produits par │ │
│  │ (app + index)│  │  Embedding Skill → OpenAI      │  │  scraper-job)  │ │
│  └──────────────┘  │  Index hybride BM25 + vecteur  │  └────────────────┘ │
│                    └────────────────────────────────┘                     │
│                                                                           │
│  ┌─────────────────────────┐  ┌──────────────────────────────────────┐    │
│  │    Azure Machine        │  │  Application Insights + LA Workspace │    │
│  │    Learning Workspace   │  │  Logs, traces, latences              │    │
│  │    Clustering + Fine-   │  └──────────────────────────────────────┘    │
│  │    tuning experiments   │                                              │
│  └─────────────────────────┘  ┌──────────────────────────────────────┐    │
│  ┌─────────────────────────┐  │  Azure Container Registry            │    │
│  │    Azure ML Compute     │  │  Images Docker versionées            │    │
│  │    (Cluster ou Instance)│  └──────────────────────────────────────┘    │
│  └─────────────────────────┘                                              │
└───────────────────────────────────────────────────────────────────────────┘
```

### Ce qui change par rapport à une architecture "on-prem + Azure"

| Avant (hybride)                    | Après (full Azure)                                          | Impact                                        |
|------------------------------------|-------------------------------------------------------------|-----------------------------------------------|
| `scraper.py` exécuté localement    | **Container Apps Job** sur schedule                         | Zéro machine allumée, exécution reproductible |
| `streamlit run` sur le poste       | **Container App** avec URL HTTPS publique                   | Accessible depuis n'importe où                |
| `chunker.py` + `indexer.py` Python | **AI Search Indexer + Skillset** (Integrated Vectorization) | Zéro code d'ingestion                         |
| Expériences ML en local            | **Azure ML Workspace**                                      | Tracking, versioning, reproductibilité        |
| Clés dans `.env`                   | **Azure Key Vault + Managed Identity**                      | Zéro secret en clair                          |
| Image Docker construite localement | **Azure Container Registry**                                | Image versionnée, déployée depuis Azure       |
| Logs dans le terminal              | **Application Insights**                                    | Observabilité centralisée                     |

### Ce que fait Azure AI Search Integrated Vectorization à ta place

```
Blob Storage (fichiers .txt produits par le scraper)
        │
        ▼
  AI Search Indexer          ← lit les blobs, se déclenche sur schedule ou manuellement
        │
        ▼
  Skillset
   ├── Text Split Skill       ← découpe en chunks (taille et overlap configurables)
   └── Azure OpenAI Skill     ← appelle text-embedding-3-large pour chaque chunk
        │
        ▼
  Index Azure AI Search      ← chunks + vecteurs stockés, prêts pour la recherche hybride
```

Tout cela se configure via le portail Azure ou Bicep — **aucun `.py` de chunking/indexation nécessaire**.

### Services à provisionner

| Service                              | SKU de départ                                               | Rôle                                                          |
|--------------------------------------|-------------------------------------------------------------|---------------------------------------------------------------|
| **Azure OpenAI**                     | S0                                                          | Chat GPT-4o + embeddings (appelés aussi par l'Indexer)        |
| **Azure AI Search**                  | Free ou Basic                                               | Index hybride + Indexer + Skillset + Integrated Vectorization |
| **Azure Blob Storage**               | Standard LRS                                                | Dépôt des documents produits par le scraper                   |
| **Azure Key Vault**                  | Standard                                                    | Secrets et endpoints, accès via Managed Identity              |
| **Azure Container Registry**         | Basic                                                       | Images Docker (UI + scraper-job)                              |
| **Azure Container Apps Environment** | Consumption                                                 | Héberge le Container App UI et le Container Apps Job          |
| **Container App** (UI)               | Consumption                                                 | Interface Streamlit, scale-to-zero                            |
| **Container Apps Job** (scraper)     | Consumption                                                 | Scraping planifié de Microsoft Learn                          |
| **Azure Machine Learning Workspace** | Basic                                                       | Tracking des expériences clustering et fine-tuning            |
| **Azure ML Compute**                 | Standard_DS2_v2                                             | Exécution des jobs ML (clustering, fine-tuning)               |
| **Application Insights**             | Pay-as-you-go                                               | Logs, traces, métriques                                       |
| **Log Analytics Workspace**          | Pay-as-you-go                                               | Backend pour Application Insights                             |

> 💡 **Managed Identity** : le Container App et le Container Apps Job accèdent à Key Vault, Blob Storage et Azure OpenAI via leur identité managée. L'Indexer AI Search accède à Azure OpenAI via sa propre identité managée. Zéro clé dans le code.

---

## 4. Concepts à maîtriser

Avant de coder, assure-toi de comprendre ces concepts. Pour chacun, cherche la documentation officielle et note ta compréhension dans un fichier `NOTES.md`.

### 4.1 Embeddings & similarité vectorielle

- Qu'est-ce qu'un embedding de texte ?
- Pourquoi `text-embedding-3-large` plutôt que `ada-002` ?
- Comment mesure-t-on la similarité entre deux vecteurs (cosine similarity) ?
- Quelle est la dimension des vecteurs produits par `text-embedding-3-large` ?

📖 Lire : [Azure OpenAI Embeddings](https://learn.microsoft.com/azure/ai-services/openai/concepts/understand-embeddings)

### 4.2 Chunking (découpage des documents)

- Pourquoi ne peut-on pas envoyer tout un document au LLM en une fois ?
- Qu'est-ce que le **chunk overlap** et pourquoi est-il utile ?
- Quelle taille de chunk est adaptée pour du contenu pédagogique ?

### 4.3 Recherche hybride dans Azure AI Search

- Quelle est la différence entre la recherche **full-text (BM25)** et la recherche **vectorielle** ?
- Qu'est-ce que le **Reciprocal Rank Fusion (RRF)** ?
- Dans quels cas la recherche vectorielle seule est-elle insuffisante ?

📖 Lire : [Hybrid search in Azure AI Search](https://learn.microsoft.com/azure/search/hybrid-search-overview)

### 4.4 Le pattern RAG

- Quelles sont les 3 étapes du RAG (Retrieval → Augmentation → Generation) ?
- Quelle est la différence entre RAG et fine-tuning ?
- Qu'est-ce que le "grounding" d'un LLM ?

📖 Lire : [RAG overview Azure](https://learn.microsoft.com/azure/search/retrieval-augmented-generation-overview)

### 4.5 Prompt engineering

- Qu'est-ce que le **few-shot prompting** ?
- Pourquoi utiliser une **température basse** pour des réponses factuelles ?
- Comment forcer un LLM à répondre en JSON structuré ?

### 4.6 Web scraping éthique

- Qu'est-ce qu'un fichier `robots.txt` et comment le lire avant de scraper ?
- Pourquoi faut-il ajouter un délai (**rate limiting**) entre les requêtes ?
- Comment rendre un scraper **idempotent** (ré-exécuté plusieurs fois sans dupliquer les données) ?
- Quelle est la différence entre `requests`/`httpx` et `Selenium`/`Playwright` pour le scraping ?

### 4.7 Machine Learning non supervisé – Clustering

- Qu'est-ce que l'algorithme **K-Means** ? Comment choisit-on le nombre de clusters ?
- Qu'est-ce que le **silhouette score** ? Comment l'utilise-t-on pour évaluer un clustering ?
- À quoi sert **UMAP** (ou t-SNE) ? Quelle est la différence avec une ACP (PCA) ?
- Pourquoi applique-t-on une réduction de dimension **avant** une visualisation 2D ?

📖 Lire : [scikit-learn Clustering](https://scikit-learn.org/stable/modules/clustering.html) | [UMAP documentation](https://umap-learn.readthedocs.io)

### 4.8 Fine-tuning vs RAG vs Prompt Engineering

- Dans quel cas le fine-tuning est-il préférable au RAG ?
- Qu'est-ce que la **catastrophic forgetting** lors du fine-tuning ?
- Quelles données faut-il préparer pour fine-tuner un modèle de chat Azure OpenAI ? (format JSONL)
- Qu'est-ce qu'un **experiment** dans Azure ML ? À quoi servent les **runs** et les **metrics** ?

📖 Lire : [Azure OpenAI Fine-tuning](https://learn.microsoft.com/azure/ai-services/openai/how-to/fine-tuning) | [Azure ML concepts](https://learn.microsoft.com/azure/machine-learning/concept-azure-machine-learning-v2)

---

## 5. Guide de réalisation

Voici les grandes étapes du projet. À chaque étape, des **questions à te poser** pour guider ta réflexion. Il n'y a pas de solution unique : argumente tes choix.

---

### Étape 0 – Infrastructure Azure (IaC)

**Objectif** : Provisionner **tous** les services Azure de façon reproductible via du code (**Bicep** ou **Terraform**).

**Questions :**
- Quelle est la différence entre Bicep et Terraform ? Lequel utilises-tu et pourquoi ?
- Comment configures-tu la **Managed Identity** du Container App pour qu'elle ait accès au Key Vault en lecture seule ? (cherche : "Key Vault Secrets User role")
- Quelle est la différence entre une **System-Assigned** et une **User-Assigned** Managed Identity ?
- Comment passes-tu les secrets du Key Vault en variables d'environnement dans un Container Apps Job ?
- Comment ajoutes-tu un **Azure ML Workspace** en Bicep et lui associes-tu un compte de stockage et un Key Vault ?
- Pourquoi n'y a-t-il **pas de fichier `.env`** dans cette architecture ?

**Livrables :**
- Fichiers d'infrastructure dans un dossier `infra/` déployant tous les services listés en section 3
- Aucune clé en dur dans les fichiers IaC
- Resource Group avec tag `project=cert-coach`

📖 Lire : [Bicep overview](https://learn.microsoft.com/azure/azure-resource-manager/bicep/overview) | [Managed Identity + Key Vault](https://learn.microsoft.com/azure/key-vault/general/authenticate-with-a-managed-identity) | [Azure ML Bicep](https://learn.microsoft.com/azure/machine-learning/how-to-create-workspace-template)

---

### Étape 1 – Scraper Python (Container Apps Job)

**Objectif** : Écrire un script Python qui scrape les pages Microsoft Learn d'une certification donnée et pousse les fichiers texte dans Azure Blob Storage. Ce script tourne comme un **Container Apps Job** sur un planning cron.

#### 1a – Écrire le scraper

- Parcourir le plan de cours d'une certification sur `learn.microsoft.com` (ex : AZ-900)
- Extraire le contenu textuel propre de chaque page (sans navigation, publicités, etc.)
- Nettoyer et sauvegarder chaque page en `.txt` avec un nommage reproductible (ex: `az900_module1_unit2.txt`)
- Implémenter le **rate limiting** (délai entre requêtes) et respecter le `robots.txt`

**Questions :**
- Comment identifies-tu les URLs à scraper pour une certification donnée ? (cherche : sitemap MS Learn, table des matières)
- Quelle bibliothèque utilises-tu pour parser le HTML ? (`BeautifulSoup`, `lxml`…) Pourquoi ?
- Comment rends-tu le scraper **idempotent** ? (si un fichier existe déjà dans Blob avec le même nom, ne pas le ré-écrire)
- Comment testes-tu ton scraper localement avant de le déployer ?

#### 1b – Pousser dans Blob Storage via Managed Identity

Le scraper doit s'authentifier auprès de Blob Storage **sans clé d'accès dans le code** : utilise `azure-identity` + `DefaultAzureCredential`.

**Questions :**
- Quel rôle RBAC faut-il assigner à la Managed Identity du Job pour qu'elle puisse écrire dans Blob Storage ? (cherche : "Storage Blob Data Contributor")
- Comment utilises-tu `DefaultAzureCredential` de façon à ce que ça fonctionne **en local** (avec `az login`) ET **en production** (avec Managed Identity) sans changer le code ?

#### 1c – Containeriser et déployer comme Container Apps Job

**Questions :**
- Quelle est la différence entre un **Container App** (long-running) et un **Container Apps Job** (exécution ponctuelle) ?
- Comment configures-tu un Job avec un **schedule cron** (ex: tous les lundis à 2h) ?
- Comment consultes-tu les logs d'exécution d'un Job depuis le portail ?

**Livrables :**
- `src/scraper/scraper.py` + `src/scraper/Dockerfile`
- Image poussée dans ACR : `az acr build --registry <acr> --image scraper-job:latest src/scraper/`
- Container Apps Job déployé, exécution manuelle réussie et fichiers `.txt` présents dans Blob Storage

📖 Lire : [Azure Container Apps Jobs](https://learn.microsoft.com/azure/container-apps/jobs) | [DefaultAzureCredential](https://learn.microsoft.com/azure/developer/python/sdk/authentication-overview) | [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/bs4/doc/)

---

### Étape 2 – Base de connaissances via Azure AI Search Integrated Vectorization

**Objectif** : Alimenter l'index vectoriel **sans écrire de code de chunking/indexation**. Toute la chaîne est déléguée à des services Azure natifs, à partir des fichiers `.txt` produits par le scraper.

#### 2a – Configurer l'Indexer, le Skillset et l'Integrated Vectorization

Azure AI Search peut **automatiquement** :
1. Lire les fichiers depuis Blob Storage (**Data Source**)
2. Les découper en chunks (**Text Split Skill** dans un Skillset)
3. Appeler Azure OpenAI pour générer les embeddings de chaque chunk (**Azure OpenAI Embedding Skill**)
4. Les stocker dans l'index vectoriel (**Index** avec champ vector HNSW)

**Questions :**
- Qu'est-ce qu'une **Data Source** dans AI Search ? Quelle est la différence avec un index ?
- Qu'est-ce qu'un **Skillset** ? À quoi servent les paramètres `maximumPageLength` et `pageOverlapLength` du Text Split Skill ?
- Comment configures-tu l'**Azure OpenAI Embedding Skill** pour qu'il appelle ton déploiement `text-embedding-3-large` ?
- Comment déclenches-tu l'indexer automatiquement quand de nouveaux fichiers arrivent dans Blob Storage ?
- Comment sais-tu que l'indexation s'est bien passée (statut, logs d'exécution) ?

**Livrables :**
- Index AI Search créé avec les bons champs (text, vector, certification, source_url…)
- Skillset configuré (Text Split + Azure OpenAI Embedding)
- Indexer exécuté avec succès et index requêtable depuis le portail (onglet "Search Explorer")

📖 Lire : [Integrated Vectorization](https://learn.microsoft.com/azure/search/vector-search-integrated-vectorization) | [Text Split Skill](https://learn.microsoft.com/azure/search/cognitive-search-skill-textsplit) | [Azure OpenAI Embedding Skill](https://learn.microsoft.com/azure/search/cognitive-search-skill-azure-openai-embedding)

---

### Étape 3 – Moteur de recherche RAG

**Objectif** : Implémenter la logique de recherche et de génération de réponse.

Ce module prend une question en entrée et retourne une réponse + les sources utilisées.

**Questions :**
- Comment construis-tu le prompt système pour "grounded" le LLM dans le contexte ?
- Quelle valeur de `top_k` (nombre de chunks retournés) choisis-tu ? Comment valides-tu ce choix ?
- Comment gères-tu une conversation multi-tour (historique) sans dépasser la fenêtre de contexte ?
- Comment informes-tu l'utilisateur quand la réponse n'est pas dans la base ?

**Livrables :**
- Module `src/agent/rag.py` avec une fonction `ask(question, filter_cert) → (answer, sources)`
- Démonstration en ligne de commande : `python -c "from src.agent.rag import ask; print(ask('Qu\'est-ce que ZRS ?'))"`

---

### Étape 4 – Générateur de QCM

**Objectif** : Générer des QCM de qualité "examen" à partir de la base de connaissances.

Les questions doivent être de 3 types :
- **KNOWLEDGE** : définition, fonctionnement d'un service
- **SCENARIO** : cas d'usage réel ("Une entreprise veut X, quelle solution Azure ?")
- **TRICKY** : questions pièges similaires aux vrais examens (noms similaires, confusions de SKU, etc.)

**Questions :**
- Comment structures-tu le prompt pour obtenir du JSON valide et parseable systématiquement ?
- Pourquoi une température plus élevée pour la génération de QCM que pour le chat ?
- Comment t'assures-tu que les "distracteurs" (mauvaises réponses) sont plausibles et pas ridicules ?
- Comment **enregistres-tu** les paires question/réponse générées pour les réutiliser lors du fine-tuning (étape 6) ?

**Format de sortie attendu du LLM :**
```json
[
  {
    "type": "SCENARIO",
    "difficulty": "MEDIUM",
    "question": "Une équipe veut stocker 50 TB de logs d'audit pendant 7 ans à moindre coût. Quelle solution ?",
    "options": { "A": "...", "B": "...", "C": "...", "D": "..." },
    "correct_answer": "C",
    "explanation": "..."
  }
]
```

**Livrables :**
- Module `src/agent/qcm_generator.py`
- Génération fonctionnelle depuis la ligne de commande
- Les paires Q/R sont sauvegardées dans un fichier JSONL (`data/finetune/pairs.jsonl`)

---

### Étape 5 – Clustering de la base de connaissances (ML non supervisé)

**Objectif** : Appliquer du Machine Learning non supervisé sur les embeddings de l'index pour **découvrir automatiquement les thèmes** qui composent la base de connaissances, et visualiser ces clusters dans l'interface.

#### 5a – Récupérer les embeddings depuis AI Search

Les embeddings sont déjà calculés et stockés dans l'index AI Search (champ `vector`). Récupère-les via l'API Search.

**Questions :**
- Comment récupères-tu tous les vecteurs d'un index AI Search avec l'API REST ou le SDK Python ?
- Combien de vecteurs as-tu ? Quelle est leur dimension ?

#### 5b – Clustering K-Means + sélection du nombre de clusters

```python
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

# Cherche le bon nombre de clusters (méthode du coude + silhouette score)
scores = []
for k in range(2, 20):
    km = KMeans(n_clusters=k, random_state=42)
    labels = km.fit_predict(embeddings)
    scores.append(silhouette_score(embeddings, labels))
```

**Questions :**
- Qu'est-ce que la **méthode du coude (elbow method)** ? En quoi est-elle complémentaire du silhouette score ?
- Comment **nommes-tu** les clusters automatiquement ? (piste : envoie quelques textes du cluster à GPT-4o et demande-lui un label)
- Comment sauvegardes-tu les résultats de l'expérience dans **Azure ML** (paramètres k, score, labels) ?

#### 5c – Réduction dimensionnelle et visualisation

```python
import umap
reducer = umap.UMAP(n_components=2, random_state=42)
embedding_2d = reducer.fit_transform(embeddings)
```

**Questions :**
- Pourquoi ne peut-on pas visualiser directement des vecteurs de dimension 1536 ?
- Quelle est la différence entre UMAP et t-SNE en termes de préservation de la structure globale ?
- Comment affiches-tu le scatter plot dans Streamlit de façon interactive (hover = titre du chunk) ? (piste : `plotly`)

**Livrables :**
- `src/ml/clustering.py` : script exécutable comme **Azure ML Job**
- Expérience loguée dans Azure ML (paramètres, métriques, graphiques)
- Onglet "Clusters" dans l'interface Streamlit avec la visualisation 2D interactive

📖 Lire : [scikit-learn KMeans](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.KMeans.html) | [UMAP](https://umap-learn.readthedocs.io) | [Azure ML Jobs](https://learn.microsoft.com/azure/machine-learning/how-to-train-model)

---

### Étape 6 – Fine-tuning du modèle

**Objectif** : Utiliser les paires question/réponse collectées (étape 4) pour affiner un modèle sur le domaine des certifications Azure, et comparer sa performance avec le modèle de base.

#### 6a – Préparer le dataset de fine-tuning

Les paires question/réponse sauvegardées en étape 4 doivent être converties au format JSONL attendu par Azure OpenAI :

```jsonl
{"messages": [{"role": "system", "content": "Tu es un expert des certifications Azure."}, {"role": "user", "content": "<question>"}, {"role": "assistant", "content": "<réponse>"}]}
```

**Questions :**
- Combien de paires faut-il minimum pour un fine-tuning efficace ? (cherche la doc Azure OpenAI fine-tuning)
- Comment splits-tu en train/validation ?
- Comment vérifies-tu que le dataset est bien formaté avant de le soumettre ?

#### 6b – Soumettre le job de fine-tuning

Le fine-tuning se fait depuis **Azure OpenAI Studio** (interface web) ou via l'API. Tu suivras l'expérience depuis **Azure ML** pour avoir un tracking centralisé.

**Questions :**
- Quels hyperparamètres contrôles-tu lors du fine-tuning Azure OpenAI (`n_epochs`, `batch_size`, `learning_rate_multiplier`) ?
- Comment logues-tu la loss de training dans Azure ML pour comparer plusieurs runs ?
- Comment **déploies-tu** le modèle fine-tuné et l'appelles-tu dans ton RAG à la place du modèle de base ?

#### 6c – Évaluation et comparaison

**Questions :**
- Comment compares-tu objectivement un modèle fine-tuné vs le modèle de base ?
- Dans quels cas le fine-tuning a-t-il amélioré les réponses ? Dans quels cas est-il moins pertinent que le RAG seul ?

**Livrables :**
- `src/ml/finetune_prep.py` : prépare et valide le dataset JSONL
- Dataset uploadé dans Azure OpenAI Studio, job de fine-tuning lancé
- Expérience loguée dans Azure ML avec métriques de comparaison
- Note dans `NOTES.md` : fine-tuning vs RAG — bilan des avantages/inconvénients observés

📖 Lire : [Azure OpenAI Fine-tuning](https://learn.microsoft.com/azure/ai-services/openai/how-to/fine-tuning) | [Azure ML experiment tracking](https://learn.microsoft.com/azure/machine-learning/how-to-log-view-metrics)

---

### Étape 7 – Interface utilisateur

**Objectif** : Créer une interface web fonctionnelle, **containerisée et déployée sur Azure Container Apps**, avec les modules des étapes précédentes.

Tu es libre du framework : **Streamlit** (recommandé), Gradio, ou FastAPI + frontend minimal.

**L'interface doit proposer :**
1. Un **chat** avec filtrage par certification et affichage des sources
2. Un **formulaire** de configuration du QCM (certification, thème, nb de questions)
3. La **correction du QCM** avec score et explications
4. Un **onglet "Clusters"** avec la visualisation 2D interactive des thèmes de la base
5. Un **tableau de bord** des résultats (score par type de question)

**Questions sur l'UI :**
- Comment persistes-tu l'historique de conversation pendant la session ?
- Comment affiches-tu les sources de manière lisible sans surcharger l'interface ?
- Comment intègres-tu le graphique Plotly du clustering dans Streamlit (`st.plotly_chart`) ?

**Questions sur la containerisation :**
- Comment construis-tu un `Dockerfile` minimal pour une app Streamlit ? (cherche "multi-stage build Python")
- Comment passes-tu les variables d'environnement (lues depuis Key Vault) au Container App ?
- Pourquoi utilise-t-on `scale-to-zero` ? Quel est l'impact sur le cold start ?

**Livrables :**
- `Dockerfile` à la racine du projet (pour l'UI)
- Image poussée dans ACR : `az acr build --registry <acr> --image cert-coach-ui:latest .`
- Container App déployé avec une URL HTTPS publique

---

### Étape 8 (bonus) – Qualité & Observabilité

- **Application Insights** : instrumenter l'app pour logguer les questions, les sources retournées et la latence de chaque appel OpenAI et Search. Créer un dashboard dans le portail.
- **Évaluer la qualité du RAG** : comparer les réponses avec différents paramètres (chunk size, top_k). Cherche "RAGAS evaluation framework".
- **CI/CD avec GitHub Actions** : à chaque push sur `main`, builder les images, les pousser dans ACR et redéployer.
- **Mise à jour de la base** : déclencher le scraper-job depuis le portail — sans toucher au code ni à la machine locale.

---

## 6. Cas d'usage à rédiger

Une partie du travail consiste à **rédiger toi-même des cas d'usage** qui seront ingérés dans la base de connaissances. Ces cas d'usage doivent ressembler aux scénarios des vrais examens.

Exemple de cas d'usage bien rédigé :

```json
{
  "title": "Choisir la redondance de stockage appropriée",
  "content": "Une entreprise de e-commerce opère uniquement en Europe de l'Ouest et stocke ses images produits dans Azure Blob Storage. Elle a besoin d'une haute disponibilité en cas de panne d'un datacenter, mais pas d'une réplication géographique. La solution recommandée est Zone-Redundant Storage (ZRS). ZRS réplique les données dans 3 zones de disponibilité de la même région. LRS (Locally Redundant Storage) réplique dans un seul datacenter : moins résilient. GRS (Geo-Redundant Storage) réplique dans une deuxième région : plus cher et inutile ici.",
  "tags": ["storage", "redundancy", "ZRS", "LRS", "GRS"]
}
```

**Travail demandé** : Rédiger au moins **10 cas d'usage** couvrant les thèmes principaux de la certification choisie. Stocker dans `data/use_cases/<CERT>.json`.

---

## 7. Prochaines étapes (pour aller plus loin)

Ces extensions ne font pas partie du barème principal mais montrent comment pousser le projet plus loin.

### Option B – Classifieur de difficulté (ML supervisé)

Une fois que tu as collecté suffisamment de paires QCM + labels de difficulté (EASY / MEDIUM / HARD), tu peux entraîner un **classifieur supervisé** qui prédit automatiquement la difficulté d'une question.

- **Features** : embedding de la question + longueur + présence de mots-clés
- **Modèle** : `scikit-learn` (Random Forest, SVM, ou Gradient Boosting)
- **Tracking** : expérience dans Azure ML (accuracy, matrice de confusion)
- **Intégration** : le classifieur tourne à la génération pour valider/corriger le label de difficulté produit par le LLM

Piste : cherche "text classification scikit-learn" et "Azure ML custom model deployment".

### Option D – Enrichissement NER des chunks

Avant l'indexation, enrichir les chunks avec des **entités nommées** (noms de services Azure, SKUs, régions) pour améliorer la recherche par facettes.

- **Bibliothèque** : `spaCy` avec un modèle pré-entraîné + fine-tuning sur du vocabulaire Azure
- **Intégration** : un **Custom Skill** dans le Skillset Azure AI Search appelle un endpoint Python (Azure Function ou Container App) qui retourne les entités extraites
- **Résultat** : champ `entities` dans l'index → filtrage possible par service dans le RAG

Piste : cherche "Azure AI Search custom skill" et "spaCy NER training".

---

## 9. Structure de rendu attendue

```
azure-cert-coach/
├── src/
│   ├── app.py                  ← point d'entrée de l'UI (Streamlit)
│   ├── config.py               ← lit les variables d'env (injectées depuis Key Vault)
│   ├── scraper/
│   │   ├── scraper.py          ← scrape MS Learn → pousse dans Blob Storage
│   │   └── Dockerfile          ← image pour le Container Apps Job
│   ├── ml/
│   │   ├── clustering.py       ← K-Means + UMAP, lancé comme Azure ML Job
│   │   └── finetune_prep.py    ← prépare et valide le dataset JSONL pour fine-tuning
│   └── agent/
│       ├── rag.py              ← recherche hybride AI Search + génération GPT-4o
│       ├── qcm_generator.py    ← génération de QCM via RAG + LLM
│       └── prompts.py          ← templates de prompts
├── data/
│   ├── use_cases/              ← tes cas d'usage (.json) → uploadés dans Blob Storage
│   └── finetune/
│       └── pairs.jsonl         ← paires Q/R collectées, formatées pour fine-tuning
├── infra/                      ← Bicep ou Terraform (tous les services, y compris Azure ML)
├── tests/                      ← (bonus) tests unitaires
├── Dockerfile                  ← image pour le Container App UI
├── NOTES.md                    ← tes notes de recherche et choix techniques
├── requirements.txt
└── README.md                   ← instructions pour déployer et tester
```

> ⚠️ **Pas de fichier `.env` en production.** Les secrets sont dans **Azure Key Vault**, référencés par les Container Apps/Jobs via Managed Identity. Un fichier `.env.local` peut exister pour le développement local uniquement, jamais commité.

---

## 10. Ressources de démarrage

| Sujet                            | Lien                                                                                    |
|----------------------------------|-----------------------------------------------------------------------------------------|
| Azure OpenAI Quickstart          | https://learn.microsoft.com/azure/ai-services/openai/quickstart                         |
| RAG pattern sur Azure            | https://learn.microsoft.com/azure/search/retrieval-augmented-generation-overview        |
| **Integrated Vectorization**     | https://learn.microsoft.com/azure/search/vector-search-integrated-vectorization         |
| Text Split Skill                 | https://learn.microsoft.com/azure/cognitive-search/cognitive-search-skill-textsplit     |
| Hybrid search (BM25 + vector)    | https://learn.microsoft.com/azure/search/hybrid-search-overview                         |
| Azure Container Apps Jobs        | https://learn.microsoft.com/azure/container-apps/jobs                                   |
| DefaultAzureCredential (Python)  | https://learn.microsoft.com/azure/developer/python/sdk/authentication-overview          |
| BeautifulSoup (scraping)         | https://www.crummy.com/software/BeautifulSoup/bs4/doc/                                  |
| httpx (requêtes HTTP async)      | https://www.python-httpx.org/                                                           |
| scikit-learn Clustering          | https://scikit-learn.org/stable/modules/clustering.html                                 |
| UMAP documentation               | https://umap-learn.readthedocs.io                                                       |
| Azure OpenAI Fine-tuning         | https://learn.microsoft.com/azure/ai-services/openai/how-to/fine-tuning                 |
| Azure ML concepts & Jobs         | https://learn.microsoft.com/azure/machine-learning/concept-azure-machine-learning-v2    |
| Azure ML experiment tracking     | https://learn.microsoft.com/azure/machine-learning/how-to-log-view-metrics              |
| Bicep en 30 min                  | https://learn.microsoft.com/azure/azure-resource-manager/bicep/learn-bicep              |
| Managed Identity + Key Vault     | https://learn.microsoft.com/azure/key-vault/general/authenticate-with-a-managed-identity|
| Azure Container Apps overview    | https://learn.microsoft.com/azure/container-apps/overview                               |
| Secrets dans Container Apps      | https://learn.microsoft.com/azure/container-apps/manage-secrets                         |
| Streamlit Get Started            | https://docs.streamlit.io/get-started                                                   |
| Microsoft Learn (certifications) | https://learn.microsoft.com/certifications/                                             |

---

## 11. Questions de compréhension

Pour voir si tu as bien compris l'ensemble du projet, répond à ces questions :

1. Pourquoi avons-nous besoin du RAG ici ? Qu'est-ce que le LLM ferait sans cela ?
2. Explique le pipeline complet, depuis le scraping jusqu'à la réponse de l'utilisateur dans l'interface.
3. Ton scraper est déployé comme Container Apps Job. Quelle est la différence avec un Container App classique ? Pourquoi ce choix ?
4. Comment as-tu respecté le `robots.txt` de Microsoft Learn ? Comment as-tu limité la charge sur leurs serveurs ?
5. Quel paramètre contrôle la taille des chunks dans le Text Split Skill ? Quelle valeur as-tu choisie et pourquoi ?
6. Comment as-tu choisi le nombre de clusters K ? Montre le graphique du silhouette score ou de la méthode du coude.
7. Que représentent concrètement les clusters que tu as trouvés ? Donne 2 exemples de clusters et leurs thèmes.
8. Quelle est la différence entre RAG et fine-tuning ? Dans ce projet, à quoi sert chacun ?
9. Qu'as-tu observé lors du fine-tuning : les réponses ont-elles changé ? Dans quel sens ?
10. Comment fonctionne la Managed Identity dans ton architecture ? Trace le chemin d'un appel depuis le scraper-job jusqu'à Blob Storage, sans qu'aucune clé ne soit dans le code.
11. Comment mets-tu à jour la base de connaissances quand une nouvelle certification sort ? Décris les étapes sans ouvrir de terminal sur ta machine.

---

*Bonne chance ! N'hésite pas à poser des questions sur le cadrage, mais les choix techniques t'appartiennent.*
