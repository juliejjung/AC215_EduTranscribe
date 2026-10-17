# Data Processor

This preprocesses early-grade student handwriting PDFs and creates a structured handoff file for the downstream OCR and agentic-analysis.

The service:
1. Finds student composition PDFs stored in Google Drive.
2. Groups files by student ID and instrument.
3. Combines front/back or numbered PDF files into one composition.
4. Converts PDF pages into PNG images.
5. Matches each composition to student metadata in an Excel workbook.
6. Produces a manifest containing image paths, writing-quality scores, verbatim
   text, and adult-readable translations.

## Data privacy

Student PDFs, PNGs, Excel files, manifests, and reports are stored in a
restricted Google Drive folder, NOT IN GITHUB. GitHub contains only the preprocessing code, configuration files, and
documentation.
