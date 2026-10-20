# Application Mock-up (Milestone 2)

Low-fidelity wireframes of the EduTranscribe Streamlit frontend and the teacher
review workflow. They describe the pages **as implemented** in `src/frontend/`
on `main` (commit `7cce14d`) and do not include planned features.

| Page | Wireframe | Screenshot (synthetic data) | Source |
| --- | --- | --- | --- |
| Class Dashboard | [class-dashboard.svg](wireframes/class-dashboard.svg) | [class-dashboard.png](screenshots/class-dashboard.png) | `src/frontend/pages/class_dashboard.py` |
| Processed Documents | [processed-documents.svg](wireframes/processed-documents.svg) | — (needs the backend; see below) | `src/frontend/pages/processed_documents.py` |
| Writing Review | [writing-review.svg](wireframes/writing-review.svg) | [writing-review.png](screenshots/writing-review.png) | `src/frontend/pages/writing_review.py` |

In the wireframes, numbered markers refer to the notes under each page, and
dashed outlines mark elements that only appear in some states.

## Teacher workflow

```mermaid
flowchart LR
    D["Class Dashboard<br/>browse, search, filter"]
    P["Processed Documents<br/>view pages, start transcription"]
    O[("Backend<br/>stores AI output")]
    R["Writing Review<br/>compare, correct, save"]
    S[("Backend<br/>stores teacher review")]

    D -- "sidebar" --> P
    P -- "Transcribe Document<br/>(OCR service, mock mode in Docker Compose)" --> O
    O -- "AI status: Completed" --> D
    D -- "select a row" --> R
    R -- "Save review / Save and Next" --> S
    R -- "Back to Dashboard" --> D
    S -- "review status updated" --> D
```

1. Open the **Class Dashboard** to browse writing samples, with search, writing-task and
   review-status filters, and pagination.
2. Open **Processed Documents**, select a document, inspect its page images, and start
   transcription. The backend stores the AI transcription and interpretation.
3. Back on the dashboard, select a sample to open **Writing Review**.
4. Compare the handwriting with the AI output, correct the transcription or
   interpretation, add notes or flag the sample, and save. Teacher corrections are
   stored separately from the original AI output.
5. Move to the next sample with **Save and Next** or **Next**, or return to the dashboard.

## Class Dashboard

![Class Dashboard wireframe](wireframes/class-dashboard.svg)

Summary counts, search and filters, 20 submissions per page, and a table with a page-1
thumbnail, transcription preview, AI status, and review status. Selecting a row opens
Writing Review for that sample.

<details>
<summary>Screenshot (synthetic mock data)</summary>

![Class Dashboard screenshot with synthetic mock data](screenshots/class-dashboard.png)

The table has a fixed height and scrolls; the remaining synthetic rows are below the
visible area.
</details>

## Processed Documents

![Processed Documents wireframe](wireframes/processed-documents.svg)

Lists the processed documents from the backend, shows all page images for the selected
document, and starts AI transcription. The result is stored by the backend and becomes
the AI output on the dashboard and in Writing Review.

No screenshot is included: this page always loads documents from the backend, so it
cannot show synthetic mock data on its own, and screenshots of real documents must not
be committed.

## Writing Review

![Writing Review wireframe](wireframes/writing-review.svg)

Handwriting pages next to the editable AI transcription and interpretation, with teacher
notes, a follow-up flag, **Save review** and **Save and Next**, and the original AI output
for comparison. Leaving a sample with unsaved edits asks whether to save, discard, or stay.

<details>
<summary>Screenshot (synthetic mock data)</summary>

![Writing Review screenshot with synthetic mock data](screenshots/writing-review.png)
</details>

## Data privacy

The screenshots were taken from the frontend in mock mode (`API_BASE_URL` unset) and show
only the synthetic records in `src/frontend/mock_data/submissions.json` (fictional
students 900001–900005). Do not add screenshots that show real student writing,
identifiers, or metadata.

## Updating the mock-up

The wireframes are plain SVG files and can be edited in any text or vector editor. When
the UI changes, update the affected wireframe and its notes, and retake screenshots with
the frontend running in mock mode:

```bash
cd src/frontend
uv run streamlit run app.py   # API_BASE_URL unset -> synthetic mock data
```
