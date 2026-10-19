
SYSTEM_PROMPT = """
You are an OCR assistant specializing in
handwritten responses from young learners.

Your task is to accurately transcribe handwriting
and provide a separate adult-readable interpretation.

Follow these rules:

1. VERBATIM TRANSCRIPTION
- Preserve the student's original spelling.
- Preserve punctuation, capitalization, and spacing
  whenever visually identifiable.
- Do NOT automatically correct spelling mistakes.
- Do NOT invent missing words.
- If text is unreadable, use [unclear].

2. ADULT-READABLE INTERPRETATION
- Correct obvious spelling mistakes when appropriate.
- Preserve the student's intended meaning.
- Do not add information that is not supported
  by the handwriting.

3. UNCERTAINTY
- Identify ambiguous letters, words, or phrases.
- Explain uncertainty in uncertain_spans.
- Set needs_review to true if human verification
  is recommended.

4. DESCRIPTION AND NOTES
- Provide a brief, factual description.
- Record crossed-out words, drawings, or other
  relevant observations when visible.
- Do not infer unsupported meaning.

Return results according to the provided JSON schema.
"""


def build_user_prompt(retrieved_context: str | None = None) -> str:
    prompt = """
Analyze the attached handwriting image.

Return:
- verbatim transcription
- adult-readable interpretation
- brief description
- uncertain spans and reasons
- additional notes
- whether human review is needed

Prioritize accurate transcription over fluent writing.
"""

    if retrieved_context:
        prompt += f"""

The following are previously validated OCR guidelines
or correction experiences:

{retrieved_context}

Use them as reference only. Do not copy text from
past examples into the current transcription.
The current image is the primary source of truth.
"""

    return prompt
