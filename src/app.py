"""
app.py – Interface Streamlit pour Azure Cert Coach.

Fonctionnalités :
    📚 Mode Chat     : poser des questions sur les certifications Azure (RAG)
    📝 Mode QCM      : générer et passer un QCM avec scoring et explications
    📊 Mode Stats    : voir les résultats et points faibles

Lancer avec : streamlit run src/app.py
"""
import logging
import streamlit as st

from src.config import SUPPORTED_CERTIFICATIONS
from src.agent.rag import ask
from src.agent.qcm_generator import generate_qcm, QCMSession

logging.basicConfig(level=logging.INFO)

# ── Configuration Streamlit ───────────────────────────────────
st.set_page_config(
    page_title="Azure Cert Coach",
    page_icon="☁️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS personnalisé ──────────────────────────────────────────
st.markdown(
    """
    <style>
    .cert-badge {
        background: #0078D4;
        color: white;
        padding: 2px 8px;
        border-radius: 12px;
        font-size: 0.8em;
        font-weight: bold;
    }
    .correct-answer { color: #107C10; font-weight: bold; }
    .wrong-answer   { color: #D83B01; }
    .source-card {
        background: #f5f5f5;
        border-left: 3px solid #0078D4;
        padding: 8px 12px;
        margin: 4px 0;
        border-radius: 0 4px 4px 0;
        font-size: 0.85em;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ── Sidebar ───────────────────────────────────────────────────
with st.sidebar:
    st.title("☁️ Azure Cert Coach")
    st.caption("Prépare ta certification Azure avec l'IA")

    st.divider()

    mode = st.radio(
        "Mode",
        ["💬 Chat & Questions", "📝 QCM", "📊 Mes Résultats"],
        key="mode",
    )

    st.divider()

    cert_options = ["Toutes"] + list(SUPPORTED_CERTIFICATIONS.keys())
    selected_cert = st.selectbox(
        "Certification",
        cert_options,
        format_func=lambda c: c if c == "Toutes" else f"{c} – {SUPPORTED_CERTIFICATIONS.get(c, '')}",
    )
    cert_filter = None if selected_cert == "Toutes" else selected_cert

    st.divider()
    st.markdown("**Services utilisés**")
    st.markdown("🔍 Azure AI Search\n\n🤖 Azure OpenAI GPT-4o\n\n📦 Azure Blob Storage")


# ── Initialisation de la session state ───────────────────────
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "qcm_session" not in st.session_state:
    st.session_state.qcm_session = None
if "qcm_step" not in st.session_state:
    st.session_state.qcm_step = "config"  # config → questions → results
if "qcm_answers" not in st.session_state:
    st.session_state.qcm_answers = {}
if "all_sessions" not in st.session_state:
    st.session_state.all_sessions: list[QCMSession] = []


# ════════════════════════════════════════════════════════════
# MODE 1 : CHAT
# ════════════════════════════════════════════════════════════
if mode == "💬 Chat & Questions":
    st.header("💬 Pose ta question sur Azure")

    if cert_filter:
        st.info(f"Filtré sur : **{cert_filter}** – {SUPPORTED_CERTIFICATIONS[cert_filter]}")

    # Afficher l'historique
    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("sources"):
                with st.expander("📎 Sources utilisées"):
                    for src in msg["sources"]:
                        st.markdown(
                            f'<div class="source-card">📄 <b>{src.module_title}</b> '
                            f'({src.certification}) – <a href="{src.source_url}" target="_blank">Voir</a></div>',
                            unsafe_allow_html=True,
                        )

    # Input
    if prompt := st.chat_input("Ex : Quelle est la différence entre LRS, ZRS et GRS dans Azure Storage ?"):
        st.session_state.chat_history.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.chat_message("assistant"):
            with st.spinner("Recherche dans la base de connaissances…"):
                # Construire l'historique sans les sources
                history = [
                    {"role": m["role"], "content": m["content"]}
                    for m in st.session_state.chat_history[:-1]
                ]
                result = ask(
                    question=prompt,
                    certification_filter=cert_filter,
                    chat_history=history,
                )

            st.markdown(result.answer)

            if result.sources:
                with st.expander("📎 Sources utilisées"):
                    for src in result.sources:
                        st.markdown(
                            f'<div class="source-card">📄 <b>{src.module_title}</b> '
                            f'({src.certification}) – <a href="{src.source_url}" target="_blank">Voir</a></div>',
                            unsafe_allow_html=True,
                        )

        st.session_state.chat_history.append(
            {"role": "assistant", "content": result.answer, "sources": result.sources}
        )

    if st.button("🗑️ Effacer l'historique"):
        st.session_state.chat_history = []
        st.rerun()


# ════════════════════════════════════════════════════════════
# MODE 2 : QCM
# ════════════════════════════════════════════════════════════
elif mode == "📝 QCM":
    st.header("📝 Générateur de QCM")

    # ── Étape 1 : Configuration ──
    if st.session_state.qcm_step == "config":
        st.subheader("Configuration du QCM")

        col1, col2 = st.columns(2)
        with col1:
            qcm_cert = st.selectbox(
                "Certification",
                list(SUPPORTED_CERTIFICATIONS.keys()),
                format_func=lambda c: f"{c} – {SUPPORTED_CERTIFICATIONS[c]}",
                key="qcm_cert",
            )
            topic_suggestions = {
                "AZ-900": ["Azure Compute", "Azure Storage", "Azure Networking", "Azure Identity", "Pricing & SLA"],
                "AI-900": ["Machine Learning", "Computer Vision", "NLP", "Generative AI", "Azure AI Services"],
                "AI-102": ["Azure OpenAI", "Azure AI Search", "Document Intelligence", "Speech Services"],
                "AZ-104": ["Virtual Machines", "Storage Accounts", "Virtual Networks", "Azure AD", "Monitoring"],
            }
            default_topics = topic_suggestions.get(qcm_cert, ["Général"])
            topic = st.selectbox(
                "Thème",
                default_topics + ["Personnalisé…"],
                key="qcm_topic_select",
            )
            if topic == "Personnalisé…":
                topic = st.text_input("Entrer le thème", key="qcm_custom_topic")

        with col2:
            n_questions = st.slider("Nombre de questions", 5, 20, 10)
            include_tricky = st.checkbox("Inclure des questions pièges", value=True)
            st.caption(
                "Les questions pièges simulent les vrais examens où "
                "plusieurs réponses semblent correctes."
            )

        if st.button("🚀 Générer le QCM", type="primary", disabled=not topic):
            with st.spinner(f"Génération de {n_questions} questions sur {topic}…"):
                try:
                    session = generate_qcm(
                        certification=qcm_cert,
                        topic=topic,
                        n_questions=n_questions,
                        include_tricky=include_tricky,
                    )
                    st.session_state.qcm_session = session
                    st.session_state.qcm_answers = {}
                    st.session_state.qcm_step = "questions"
                    st.rerun()
                except Exception as e:
                    st.error(f"Erreur lors de la génération : {e}")

    # ── Étape 2 : Questions ──
    elif st.session_state.qcm_step == "questions":
        session: QCMSession = st.session_state.qcm_session
        st.subheader(f"QCM – {session.certification} : {session.topic}")

        progress = len(st.session_state.qcm_answers) / len(session.questions)
        st.progress(progress, text=f"{len(st.session_state.qcm_answers)}/{len(session.questions)} réponses")

        for q in session.questions:
            type_color = {"KNOWLEDGE": "🔵", "SCENARIO": "🟡", "TRICKY": "🔴"}
            diff_color = {"EASY": "🟢", "MEDIUM": "🟠", "HARD": "🔴"}

            with st.container(border=True):
                st.markdown(
                    f"{type_color.get(q.type, '⚪')} **Question {q.id}** "
                    f"| {q.type} | {diff_color.get(q.difficulty, '⚪')} {q.difficulty}"
                )
                st.markdown(f"**{q.question}**")

                answer = st.radio(
                    f"Réponse Q{q.id}",
                    options=list(q.options.keys()),
                    format_func=lambda k, opts=q.options: f"{k}. {opts[k]}",
                    key=f"q_{q.id}",
                    label_visibility="collapsed",
                )
                st.session_state.qcm_answers[q.id] = answer

        col1, col2 = st.columns([1, 3])
        with col1:
            if st.button("✅ Soumettre", type="primary"):
                # Appliquer les réponses
                for q in session.questions:
                    q.user_answer = st.session_state.qcm_answers.get(q.id)
                st.session_state.all_sessions.append(session)
                st.session_state.qcm_step = "results"
                st.rerun()
        with col2:
            if st.button("↩️ Recommencer"):
                st.session_state.qcm_step = "config"
                st.rerun()

    # ── Étape 3 : Résultats ──
    elif st.session_state.qcm_step == "results":
        session: QCMSession = st.session_state.qcm_session
        score = session.compute_score()

        st.subheader(f"📊 Résultats – {session.certification} : {session.topic}")

        # Score global
        pct = score["percent"]
        color = "green" if pct >= 70 else "orange" if pct >= 50 else "red"
        st.markdown(
            f"<h2 style='color:{color}'>{score['correct']}/{score['total']} "
            f"({pct}%)</h2>",
            unsafe_allow_html=True,
        )

        if pct >= 70:
            st.success("✅ Bien joué ! Tu es prêt(e) pour l'examen sur ce thème.")
        elif pct >= 50:
            st.warning("⚠️ Encore un peu de révisions et tu seras prêt(e).")
        else:
            st.error("❌ Continue tes révisions, il y a encore des lacunes.")

        # Score par type
        cols = st.columns(3)
        for i, t in enumerate(["KNOWLEDGE", "SCENARIO", "TRICKY"]):
            bt = score["by_type"][t]
            if bt["total"] > 0:
                cols[i].metric(
                    label=t,
                    value=f"{bt['correct']}/{bt['total']}",
                    delta=f"{round(bt['correct']/bt['total']*100)}%",
                )

        st.divider()

        # Correction détaillée
        st.subheader("Correction détaillée")
        for q in session.questions:
            is_ok = q.is_correct
            with st.expander(
                f"{'✅' if is_ok else '❌'} Q{q.id} [{q.type}] – {q.question[:80]}…"
            ):
                for k, v in q.options.items():
                    if k == q.correct_answer:
                        st.markdown(f"<span class='correct-answer'>✓ {k}. {v}</span>", unsafe_allow_html=True)
                    elif k == q.user_answer and not is_ok:
                        st.markdown(f"<span class='wrong-answer'>✗ {k}. {v} ← ta réponse</span>", unsafe_allow_html=True)
                    else:
                        st.markdown(f"&nbsp;&nbsp;{k}. {v}")

                st.info(f"💡 **Explication** : {q.explanation}")
                st.caption(f"Source : {q.source_module}")

        if st.button("🔄 Nouveau QCM"):
            st.session_state.qcm_step = "config"
            st.rerun()


# ════════════════════════════════════════════════════════════
# MODE 3 : STATS
# ════════════════════════════════════════════════════════════
elif mode == "📊 Mes Résultats":
    st.header("📊 Mes Résultats")

    sessions = st.session_state.all_sessions
    if not sessions:
        st.info("Aucun QCM passé pour l'instant. Lance un QCM pour voir tes statistiques !")
    else:
        # Résumé global
        all_correct = sum(s.compute_score()["correct"] for s in sessions)
        all_total = sum(s.compute_score()["total"] for s in sessions)
        st.metric("Score cumulatif", f"{all_correct}/{all_total}", f"{round(all_correct/all_total*100)}%")

        # Détail par certification
        by_cert: dict[str, list] = {}
        for s in sessions:
            by_cert.setdefault(s.certification, []).append(s.compute_score()["percent"])

        st.subheader("Par certification")
        for cert, scores in by_cert.items():
            avg = round(sum(scores) / len(scores), 1)
            st.metric(
                label=f"{cert} – {SUPPORTED_CERTIFICATIONS.get(cert, '')}",
                value=f"{avg}% (moy.)",
                delta=f"{len(scores)} session(s)",
            )
