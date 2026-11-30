
import os

import requests
import streamlit as st

API_BASE_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

st.title("Processed Handwriting Documents")

st.caption(
    "Preprocessed documents. Student metadata and "
    "reference transcriptions have not been verified."
)

try:
    response = requests.get(
        f"{API_BASE_URL}/documents",
        timeout=30,
    )
    response.raise_for_status()
    documents = response.json()

except requests.RequestException as exc:
    st.error(f"Cannot connect to backend: {exc}")
    st.stop()

st.success(f"Loaded {len(documents)} documents")

if not documents:
    st.info("No documents available.")
    st.stop()

selected = st.selectbox(
    "Select a document",
    options=range(len(documents)),
    format_func=lambda i: (
        f"Document {i + 1} — "
        f"{documents[i]['instrument']} "
        f"({documents[i]['num_pages']} pages)"
    ),
)

document = documents[selected]

st.write("Pages:", document["num_pages"])
st.write("Metadata matching:", document["match_status"])

for page in range(1, document["num_pages"] + 1):
    image_response = requests.get(
        f"{API_BASE_URL}/documents/"
        f"{document['record_id']}/pages/{page}",
        timeout=60,
    )

    if image_response.ok:
        st.image(
            image_response.content,
            caption=f"Page {page}",
            use_container_width=True,
        )
    else:
        st.error(f"Failed to load page {page}")


st.divider()

st.subheader("AI Handwriting Transcription")

st.warning(
    "Only transcribe documents approved for processing "
    "by the external AI provider."
)

if st.button("Transcribe Document", type="primary",
             disabled=os.getenv("ENABLE_OCR_ACTION", "false").lower() != "true"):
    with st.spinner("Transcribing handwriting..."):
        try:
            response = requests.post(
                f"{API_BASE_URL}/documents/"
                f"{document['record_id']}/transcribe",
                timeout=180,
            )
            response.raise_for_status()
            result = response.json()["ocr_result"]

            st.session_state["ocr_result"] = result
            st.session_state["ocr_record_id"] = document["record_id"]

        except requests.RequestException as exc:
            st.error(f"Transcription failed: {exc}")

if (
    st.session_state.get("ocr_record_id")
    == document["record_id"]
):
    result = st.session_state.get("ocr_result")

    if result:
        st.markdown("**Verbatim transcription**")
        st.text_area(
            "Original student writing",
            value=result["verbatim"],
            height=150,
        )

        st.markdown("**Adult-readable interpretation**")
        st.text_area(
            "Interpretation",
            value=result["adult_readable"],
            height=150,
        )

        if result.get("needs_review"):
            st.warning("AI recommends human review.")

        if result.get("uncertain_spans"):
            st.write("Uncertain text:")
            st.json(result["uncertain_spans"])
