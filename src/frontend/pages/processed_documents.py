
import os

from core.api_client import APIClientError, HttpClient
from core.navigation import DASHBOARD_PAGE
import streamlit as st

API_BASE_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

if st.button("← Back to Writing Workspace", key="processed_back"):
    st.switch_page(DASHBOARD_PAGE)

st.title("Processed Handwriting Documents")

st.caption(
    "Preprocessed documents. Student metadata and "
    "reference transcriptions have not been verified."
)

# Reuse session authentication and the canonical service audience.
client = st.session_state.get("client")
if not isinstance(client, HttpClient):
    client = HttpClient(API_BASE_URL, auth_mode=os.getenv("API_AUTH_MODE", "none"))

try:
    with st.spinner("Loading processed documents..."):
        documents = client.list_documents()
except APIClientError as exc:
    st.error(f"Unable to load documents. {exc}")
    if st.button("Retry"):
        st.rerun()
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
    try:
        image_bytes = client.get_document_page(document["record_id"], page)
        st.image(image_bytes, caption=f"Page {page}", use_container_width=True)
    except APIClientError as exc:
        st.error(f"Unable to load page {page}. {exc}")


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
            result = client.transcribe_document(document["record_id"])["ocr_result"]

            st.session_state["ocr_result"] = result
            st.session_state["ocr_record_id"] = document["record_id"]

        except APIClientError as exc:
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
