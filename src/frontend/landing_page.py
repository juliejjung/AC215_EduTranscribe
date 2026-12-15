from __future__ import annotations

import base64
from pathlib import Path

import streamlit as st
from core.navigation import DASHBOARD_PAGE


# ============================================================
# ASSETS
# ============================================================

CURRENT_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = CURRENT_DIR.parent

LOGO_CANDIDATES = [
    FRONTEND_DIR / "assets" / "logo_header.png",
    Path.cwd() / "assets" / "logo_header.png",
    Path.cwd() / "src" / "frontend" / "assets" / "logo_header.png",
]

LOGO_PATH = next(
    (p for p in LOGO_CANDIDATES if p.is_file()),
    None,
)

if LOGO_PATH:
    logo_b64 = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
    logo_html = (
        f'<img class="brand-logo" '
        f'src="data:image/png;base64,{logo_b64}" '
        f'alt="EduTranscribe">'
    )
else:
    logo_html = """
    <div class="brand-fallback">
        <strong>Edu</strong>Transcribe
    </div>
    """


# ============================================================
# NAVIGATION
# ============================================================

if st.query_params.get("start") == "1":
    st.query_params.clear()
    st.switch_page(DASHBOARD_PAGE)


# ============================================================
# PAGE HTML
# ============================================================

PAGE_HTML = r"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=Caveat:wght@600;700&display=swap');

:root {
    --navy: #061b3d;
    --navy-deep: #031632;
    --gold: #ffc52e;
    --ink: #0a2147;
    --muted: #53647a;
    --teal: #16a99d;
}

/* ================= STREAMLIT RESET ================= */

html, body, .stApp,
[data-testid="stAppViewContainer"] {
    margin: 0 !important;
    padding: 0 !important;
    background: #fff !important;
    font-family: 'Manrope', Arial, sans-serif !important;
}

[data-testid="stMain"],
[data-testid="stMainBlockContainer"],
[data-testid="stAppViewBlockContainer"],
[data-testid="stMain"] > div {
    width: 100% !important;
    max-width: none !important;
    margin: 0 !important;
    padding: 0 !important;
}

[data-testid="stMain"] {
    margin-top: 0 !important;
    padding-top: 0 !important;
}

header, [data-testid="stHeader"],
[data-testid="stToolbar"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"],
[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"],
footer {
    display: none !important;
}

/* ================= PAGE STRUCTURE ================= */

* {
    box-sizing: border-box;
}

.landing {
    width: 100%;
    min-height: 100vh;
    min-height: 100svh;
    display: flex;
    flex-direction: column;
    background: #fff;
    color: var(--ink);
    overflow: hidden;
}

/* ================= HERO ================= */

.hero {
    position: relative;
    isolation: isolate;
    overflow: hidden;
    flex: 0 0 auto;
    min-height: 420px;
    padding: 14px clamp(32px, 5vw, 80px) 26px;
    color: white;

    background:
        radial-gradient(
            circle at 73% 32%,
            rgba(48, 91, 151, .34) 0 185px,
            transparent 187px
        ),
        radial-gradient(
            circle at 49% 116%,
            rgba(38, 83, 145, .27) 0 220px,
            transparent 222px
        ),
        linear-gradient(
            112deg,
            #031632 0%,
            #08234b 57%,
            #0b2b55 100%
        );
}

.hero::before {
    content: "";
    position: absolute;
    z-index: -1;
    width: 490px;
    height: 490px;
    border-radius: 50%;
    right: 12%;
    top: -355px;
    background: rgba(75, 125, 190, .13);
}

.hero-inner {
    width: 100%;
    max-width: 1480px;
    margin: 0 auto;
}

/* ================= LOGO ================= */

.brand-row {
    height: 62px;
    display: flex;
    align-items: center;
    margin-bottom: 9px;
}

.brand-logo {
    display: block;
    width: 280px;
    height: 58px;
    max-width: 42vw;
    object-fit: contain;
    object-position: left center;
}

.brand-fallback {
    display: flex;
    align-items: center;
    color: white;
    font-size: 29px;
    font-weight: 800;
    letter-spacing: -.8px;
}

.brand-fallback strong {
    color: var(--gold);
}

/* ================= HERO LAYOUT ================= */

.hero-layout {
    display: grid;
    grid-template-columns: minmax(0, 1.03fr) minmax(430px, .97fr);
    align-items: center;
    gap: clamp(24px, 3vw, 55px);
}

.hero-copy {
    max-width: 710px;
}

.eyebrow {
    color: var(--gold);
    font-size: 13px;
    font-weight: 800;
    letter-spacing: 2.2px;
    text-transform: uppercase;
    margin: 0 0 12px;
}

.hero h1 {
    margin: 0 0 16px;
    color: white;
    font-size: clamp(37px, 3.25vw, 52px);
    line-height: 1.12;
    letter-spacing: -2.2px;
    font-weight: 800;
    white-space: nowrap;
}

.hero-description {
    max-width: 690px;
    margin: 0;
    color: #e6edf7;
    font-size: clamp(15px, 1.22vw, 18px);
    line-height: 1.68;
    font-weight: 500;
}

.hero-description strong {
    color: var(--gold);
    font-weight: 800;
}

/* ================= BUTTON ================= */

.cta-row {
    margin-top: 23px;
}

.get-started {
    display: inline-flex;
    min-width: 250px;
    min-height: 59px;
    padding: 0 30px;
    align-items: center;
    justify-content: center;
    gap: 12px;
    border-radius: 999px;
    color: var(--navy) !important;
    background: var(--gold);
    text-decoration: none !important;
    font-size: 17px;
    font-weight: 800;
    box-shadow: 0 8px 22px rgba(255, 197, 46, .18);
    transition: transform .18s ease, background .18s ease;
}

.get-started:hover {
    transform: translateY(-2px);
    background: #ffd45f;
}

.get-started .arrow {
    font-size: 22px;
}

/* ================= HERO ILLUSTRATION ================= */
/* HTML/CSS illustration instead of inline SVG */

.hero-art {
    position: relative;
    width: 100%;
    max-width: 660px;
    height: 285px;
    justify-self: end;
}

.art-circle {
    position: absolute;
    width: 270px;
    height: 270px;
    left: 25%;
    top: 5px;
    border-radius: 50%;
    background: rgba(66, 112, 167, .20);
}

.art-spark {
    position: absolute;
    color: var(--gold);
    font-size: 34px;
    font-weight: 800;
}

.spark-one {
    top: 4px;
    left: 10%;
}

.spark-two {
    bottom: -2px;
    right: 2%;
}

.paper {
    position: absolute;
    z-index: 2;
    left: 2%;
    top: 77px;
    width: 49%;
    height: 135px;
    padding: 38px 12px 20px;
    border-radius: 17px;
    background: linear-gradient(145deg, #fff, #f1f5fb);
    box-shadow: 0 12px 30px rgba(0, 12, 35, .28);
    transform: rotate(-7deg);
}

.paper-lines {
    position: absolute;
    inset: 20px 18px;
    border-top: 1px solid #dce8f5;
    border-bottom: 1px solid #dce8f5;
}

.handwriting {
    position: relative;
    color: #202a3a;
    font-family: 'Caveat', cursive;
    font-size: clamp(25px, 2.4vw, 39px);
    font-weight: 700;
    text-align: center;
    white-space: nowrap;
}

.output-cards {
    position: absolute;
    z-index: 3;
    right: 0;
    top: 32px;
    width: 43%;
    display: flex;
    flex-direction: column;
    gap: 20px;
}

.output-card {
    min-height: 96px;
    padding: 15px 19px;
    border-radius: 18px;
    box-shadow: 0 10px 25px rgba(0, 12, 35, .20);
}

.output-card.verbatim {
    background: #e5f2ff;
}

.output-card.readable {
    background: #fff3dc;
}

.output-label {
    color: #10284c;
    font-size: 14px;
    font-weight: 800;
    margin-bottom: 12px;
}

.output-example {
    color: #10284c;
    font-size: clamp(15px, 1.35vw, 20px);
    font-weight: 800;
    white-space: nowrap;
}

.art-arrow {
    position: absolute;
    z-index: 4;
    left: 49%;
    color: var(--gold);
    font-size: 29px;
    font-weight: 800;
}

.arrow-one {
    top: 73px;
    color: #9bd8ff;
}

.arrow-two {
    top: 184px;
}

/* ================= MAIN CONTENT ================= */

.content {
    width: min(92%, 1480px);
    margin: 0 auto;
    flex: 1 0 auto;
    display: flex;
    flex-direction: column;
    justify-content: space-evenly;
    padding: 22px 0 25px;
}

.content-grid {
    display: grid;
    grid-template-columns: minmax(0, 1.2fr) minmax(0, .92fr);
    gap: 28px;
    align-items: stretch;
}

.section-title {
    color: var(--ink);
    margin: 0 0 15px;
    font-size: clamp(21px, 1.8vw, 28px);
    line-height: 1.25;
    letter-spacing: -.9px;
    font-weight: 800;
}

/* ================= TRANSCRIPTION CARDS ================= */

.transcription-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
}

.transcription-card {
    min-height: 165px;
    display: flex;
    align-items: flex-start;
    gap: 13px;
    padding: 20px 18px;
    border-radius: 17px;
    transition: transform .18s ease, box-shadow .18s ease;
}

.transcription-card:hover,
.workflow-card:hover {
    transform: translateY(-3px);
    box-shadow: 0 9px 22px rgba(13, 39, 76, .08);
}

.verbatim-card {
    background: linear-gradient(145deg, #eaf6fd, #e2f2fc);
    border: 1px solid #dcecf7;
}

.readable-card {
    background: linear-gradient(145deg, #fff8eb, #fff2dc);
    border: 1px solid #f4ead5;
}

.card-icon {
    flex: 0 0 34px;
    margin-top: 2px;
}

.card-icon svg {
    width: 32px;
    height: 32px;
}

.card-label {
    margin: 1px 0 9px;
    color: var(--ink);
    font-size: 13px;
    font-weight: 800;
    letter-spacing: .35px;
}

.card-example {
    margin: 0 0 10px;
    color: var(--ink);
    font-size: 20px;
    line-height: 1.3;
    font-weight: 800;
}

.card-description {
    color: #52647a;
    font-size: 14px;
    line-height: 1.6;
    font-weight: 500;
}

/* ================= WORKFLOW ================= */

.workflow-section {
    padding-left: 26px;
    border-left: 1px solid #dce3ec;
}

.workflow-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 11px;
}

.workflow-card {
    min-height: 165px;
    padding: 19px 7px 14px;
    text-align: center;
    border: 1px solid #eef1f5;
    border-radius: 17px;
    background: #f5f7fa;
    transition: transform .18s ease, box-shadow .18s ease;
}

.workflow-icon {
    height: 39px;
    margin-bottom: 9px;
    display: flex;
    align-items: center;
    justify-content: center;
}

.workflow-icon svg {
    width: 33px;
    height: 33px;
}

.workflow-title {
    color: var(--ink);
    font-size: 18px;
    line-height: 1.35;
    font-weight: 800;
    white-space: nowrap;
}

.workflow-number {
    display: inline-flex;
    width: 24px;
    height: 24px;
    margin-right: 4px;
    align-items: center;
    justify-content: center;
    border-radius: 50%;
    background: var(--gold);
    color: var(--navy);
    font-size: 13px;
    font-weight: 800;
    vertical-align: -2px;
}

.workflow-description {
    margin-top: 9px;
    color: #5c6b80;
    font-size: 14px;
    font-weight: 500;
}

/* ================= PERFORMANCE ================= */

.performance {
    width: 100%;
    margin-top: 22px;
    padding: 19px 21px 12px;
    border: 1px solid #edf0f4;
    border-radius: 20px;
    background: linear-gradient(115deg, #f5f7fa, #f0f3f7);
}

.performance-grid {
    display: grid;
    grid-template-columns: 1.3fr repeat(4, .76fr) 1.45fr;
    align-items: center;
    gap: 0;
}

.performance-title {
    color: var(--ink);
    font-size: clamp(21px, 1.85vw, 28px);
    line-height: 1.2;
    letter-spacing: -.8px;
    font-weight: 800;
    white-space: nowrap;
}

.metric {
    min-width: 0;
    padding: 1px 7px;
    text-align: center;
    border-right: 1px solid #c8d1dc;
}

.metric-value {
    color: var(--navy);
    font-size: clamp(23px, 2.05vw, 31px);
    line-height: 1.2;
    letter-spacing: -1px;
    font-weight: 800;
}

.metric-label {
    margin-top: 5px;
    color: #586981;
    font-size: 13px;
    font-weight: 600;
    white-space: nowrap;
}

.teacher-message {
    display: flex;
    align-items: center;
    gap: 11px;
    margin-left: 15px;
    padding: 13px;
    border-radius: 15px;
    background: linear-gradient(120deg, #def7f0, #d8f2ec);
}

.teacher-icon {
    flex: 0 0 auto;
    color: var(--teal);
    font-size: 34px;
    line-height: 1;
}

.teacher-title {
    color: var(--navy);
    font-size: 13px;
    line-height: 1.4;
    font-weight: 800;
    white-space: nowrap;
}

.teacher-description {
    margin-top: 3px;
    color: #53677c;
    font-size: 12px;
    line-height: 1.45;
    font-weight: 600;
}

.performance-note {
    padding: 10px 5px 0;
    color: #8190a3;
    font-size: 11px;
    line-height: 1.4;
}

/* ================= SHORT DESKTOP SCREENS ================= */

@media (min-width: 1101px) and (max-height: 850px) {
    .hero {
        min-height: 375px;
        padding-top: 9px;
        padding-bottom: 19px;
    }

    .brand-row {
        height: 54px;
        margin-bottom: 4px;
    }

    .brand-logo {
        height: 51px;
    }

    .hero-art {
        height: 245px;
        transform: scale(.92);
        transform-origin: center right;
    }

    .content {
        justify-content: center;
        gap: 25px;
        padding-top: 20px;
        padding-bottom: 20px;
    }

    .transcription-card,
    .workflow-card {
        min-height: 145px;
    }

    .performance {
        margin-top: 0;
        padding-top: 15px;
        padding-bottom: 9px;
    }
}

/* ================= TABLET ================= */

@media (max-width: 1100px) {
    .hero-layout {
        grid-template-columns: minmax(0, 1fr) minmax(320px, .9fr);
        gap: 18px;
    }

    .hero h1 {
        white-space: normal;
        font-size: clamp(34px, 4vw, 46px);
    }

    .hero-art {
        transform: scale(.95);
        transform-origin: center right;
    }

    .content {
        justify-content: flex-start;
        gap: 28px;
        padding: 25px 0;
    }

    .content-grid {
        grid-template-columns: 1fr;
        gap: 25px;
    }

    .workflow-section {
        padding-left: 0;
        border-left: 0;
    }

    .performance-grid {
        grid-template-columns: repeat(4, 1fr);
        row-gap: 14px;
    }

    .performance-title {
        grid-column: span 4;
    }

    .teacher-message {
        grid-column: span 4;
        margin-left: 0;
    }
}

/* ================= MOBILE ================= */

@media (max-width: 700px) {
    .hero {
        min-height: auto;
        padding: 14px 6% 24px;
    }

    .brand-row {
        height: 52px;
        margin-bottom: 14px;
    }

    .brand-logo {
        width: 220px;
        max-width: 75vw;
        height: 48px;
    }

    .hero-layout {
        grid-template-columns: 1fr;
    }

    .hero h1 {
        white-space: normal;
        font-size: 37px;
        letter-spacing: -1.4px;
    }

    .hero-description {
        font-size: 15px;
    }

    .cta-row {
        margin-top: 20px;
    }

    .get-started {
        min-width: 220px;
        min-height: 54px;
    }

    .hero-art {
        width: 100%;
        max-width: 480px;
        height: 235px;
        margin: 0 auto;
        transform: scale(.95);
        transform-origin: center;
    }

    .paper {
        top: 65px;
        height: 110px;
    }

    .output-cards {
        top: 25px;
        gap: 13px;
    }

    .output-card {
        min-height: 85px;
        padding: 12px;
    }

    .output-label {
        font-size: 11px;
        margin-bottom: 9px;
    }

    .output-example {
        font-size: 13px;
    }

    .content {
        width: 90%;
        padding: 23px 0 25px;
        gap: 24px;
    }

    .transcription-grid {
        grid-template-columns: 1fr;
    }

    .workflow-grid {
        gap: 7px;
    }

    .workflow-card {
        min-height: 140px;
        padding-left: 3px;
        padding-right: 3px;
    }

    .workflow-title {
        font-size: 13px;
    }

    .workflow-description {
        font-size: 11px;
    }

    .performance-grid {
        grid-template-columns: 1fr 1fr;
        row-gap: 14px;
    }

    .performance-title,
    .teacher-message {
        grid-column: span 2;
    }

    .metric:nth-of-type(3) {
        border-right: 0;
    }

    .metric-label {
        font-size: 11px;
    }

    .teacher-message {
        margin-left: 0;
    }
}

@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
        transition-duration: .01ms !important;
        animation-duration: .01ms !important;
    }
}
</style>


<div class="landing">

    <!-- ================= HERO ================= -->

    <section class="hero">
        <div class="hero-inner">

            <div class="brand-row">
                __LOGO_PLACEHOLDER__
            </div>

            <div class="hero-layout">

                <div class="hero-copy">

                    <div class="eyebrow">
                        AI-ASSISTED WRITING ASSESSMENT
                    </div>

                    <h1>Helping Little Hands Write.</h1>

                    <p class="hero-description">
                        An AI tool to read young children's handwriting,
                        helping teachers spend less time deciphering
                        writing and more time
                        <strong>understanding student ideas.</strong>
                    </p>

                    <div class="cta-row">
                        <a class="get-started" href="?start=1">
                            Get Started <span class="arrow">→</span>
                        </a>
                    </div>

                </div>


                <!-- CSS-BASED HERO ILLUSTRATION -->

                <div class="hero-art">

                    <div class="art-circle"></div>

                    <div class="art-spark spark-one">✦</div>
                    <div class="art-spark spark-two">✦</div>

                    <div class="paper">
                        <div class="paper-lines"></div>
                        <div class="handwriting">
                            I lik my dog.
                        </div>
                    </div>

                    <div class="art-arrow arrow-one">↗</div>
                    <div class="art-arrow arrow-two">↘</div>

                    <div class="output-cards">

                        <div class="output-card verbatim">
                            <div class="output-label">Verbatim</div>
                            <div class="output-example">
                                "I lik my dog."
                            </div>
                        </div>

                        <div class="output-card readable">
                            <div class="output-label">Adult-readable</div>
                            <div class="output-example">
                                "I like my dog."
                            </div>
                        </div>

                    </div>
                </div>

            </div>
        </div>
    </section>


    <!-- ================= MAIN CONTENT ================= -->

    <main class="content">

        <div class="content-grid">

            <!-- TRANSCRIPTIONS -->

            <section>

                <h2 class="section-title">
                    Two Transcriptions. One Teacher in Control.
                </h2>

                <div class="transcription-grid">

                    <article class="transcription-card verbatim-card">

                        <div class="card-icon">
                            <svg viewBox="0 0 36 36" fill="none">
                                <path d="M7 25.5L24.8 7.7l5.5 5.5L12.5 31H7v-5.5Z"
                                      stroke="#16a99d"
                                      stroke-width="2.5"
                                      stroke-linejoin="round"/>
                                <path d="M21.5 11l5.5 5.5M7 31l7-1.5"
                                      stroke="#16a99d"
                                      stroke-width="2.5"
                                      stroke-linecap="round"/>
                            </svg>
                        </div>

                        <div>
                            <div class="card-label">01 · VERBATIM</div>
                            <div class="card-example">"I lik my dog."</div>
                            <div class="card-description">
                                Preserves the student's original spelling,
                                wording, and punctuation, including mistakes.
                            </div>
                        </div>

                    </article>


                    <article class="transcription-card readable-card">

                        <div class="card-icon">
                            <svg viewBox="0 0 36 36" fill="none">
                                <path d="M4.5 7.5h27v22h-27zM4.5 13h27M4.5 18.5h27M4.5 24h27"
                                      stroke="#e6ad22"
                                      stroke-width="2.2"
                                      stroke-linejoin="round"/>
                                <path d="M9 4.5h18"
                                      stroke="#e6ad22"
                                      stroke-width="2.2"
                                      stroke-linecap="round"/>
                            </svg>
                        </div>

                        <div>
                            <div class="card-label">02 · ADULT-READABLE</div>
                            <div class="card-example">"I like my dog."</div>
                            <div class="card-description">
                                Clarifies what the student intended to
                                communicate while preserving the meaning
                                of their ideas.
                            </div>
                        </div>

                    </article>

                </div>
            </section>


            <!-- WORKFLOW -->

            <section class="workflow-section">

                <h2 class="section-title">How It Works.</h2>

                <div class="workflow-grid">

                    <article class="workflow-card">

                        <div class="workflow-icon" style="color:#3997e9">
                            <svg viewBox="0 0 48 48"
                                 fill="none"
                                 stroke="currentColor"
                                 stroke-width="2.2"
                                 stroke-linecap="round"
                                 stroke-linejoin="round">
                                <path d="M13 7.5h15l7 7V29" opacity=".55"/>
                                <path d="M28 7.5v7h7"/>
                                <path d="M24 34V19m-6 6 6-6 6 6"/>
                                <path d="M8 31v8h32v-8"/>
                                <path d="M13 12h7" opacity=".55"/>
                            </svg>
                        </div>

                        <div class="workflow-title">
                            <span class="workflow-number">1</span>Upload
                        </div>

                        <div class="workflow-description">
                            Student writing
                        </div>

                    </article>


                    <article class="workflow-card">

                        <div class="workflow-icon" style="color:#eab52b">
                            <svg viewBox="0 0 48 48"
                                 fill="none"
                                 stroke="currentColor"
                                 stroke-width="2.1"
                                 stroke-linecap="round"
                                 stroke-linejoin="round">
                                <path d="M13 6.5h17l6 6V41H13z" opacity=".9"/>
                                <path d="M30 6.5v7h6"/>
                                <path d="M19 21h11M19 27h11M19 33h8"/>
                                <path d="M8 13v27h22" opacity=".45"/>
                                <path d="m35 20 1.7 3.5 3.8.6-2.8 2.7.7 3.8-3.4-1.8-3.4 1.8.7-3.8-2.8-2.7 3.8-.6z"
                                      fill="currentColor" stroke="none" opacity=".85"/>
                            </svg>
                        </div>

                        <div class="workflow-title">
                            <span class="workflow-number">2</span>Transcribe
                        </div>

                        <div class="workflow-description">
                            Two versions
                        </div>

                    </article>


                    <article class="workflow-card">

                        <div class="workflow-icon" style="color:#16a99d">
                            <svg viewBox="0 0 48 48"
                                 fill="none"
                                 stroke="currentColor"
                                 stroke-width="2.2"
                                 stroke-linecap="round"
                                 stroke-linejoin="round">
                                <path d="M12 7.5h17l7 7V39H12z"/>
                                <path d="M29 7.5v7h7"/>
                                <path d="M18 21h9M18 26h6"/>
                                <circle cx="31.5" cy="32" r="9" fill="#f5f7fa"/>
                                <path d="m27.5 32 2.7 2.7 5.4-6"
                                      stroke-width="2.6"/>
                            </svg>
                        </div>

                        <div class="workflow-title">
                            <span class="workflow-number">3</span>Review
                        </div>

                        <div class="workflow-description">
                            Teacher approval
                        </div>

                    </article>

                </div>
            </section>

        </div>


        <!-- ================= PERFORMANCE ================= -->

        <section class="performance">

            <div class="performance-grid">

                <div class="performance-title">
                    Model Performance.
                </div>

                <div class="metric">
                    <div class="metric-value">3.17%</div>
                    <div class="metric-label">Verbatim CER</div>
                </div>

                <div class="metric">
                    <div class="metric-value">12.50%</div>
                    <div class="metric-label">Verbatim WER</div>
                </div>

                <div class="metric">
                    <div class="metric-value">2.17%</div>
                    <div class="metric-label">Readable CER</div>
                </div>

                <div class="metric">
                    <div class="metric-value">5.71%</div>
                    <div class="metric-label">Readable WER</div>
                </div>

                <div class="teacher-message">

                    <div class="teacher-icon">◇</div>

                    <div>
                        <div class="teacher-title">
                            AI-assisted. Teacher-guided.
                        </div>

                        <div class="teacher-description">
                            Teachers always have the final say.
                        </div>
                    </div>

                </div>

            </div>

            <div class="performance-note">
                Development sample results. CER = Character Error Rate;
                WER = Word Error Rate. Lower values indicate better
                transcription accuracy.
            </div>

        </section>

    </main>

</div>
"""

st.html(PAGE_HTML.replace("__LOGO_PLACEHOLDER__", logo_html))
