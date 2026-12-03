# ECON521 Beamer presentation: 1966 Saturday-IV analysis

This is an Overleaf-ready Beamer deck based on the MLB/NBA analysis in `results/saturday_iv_1966_strike_covid_excluded/`.

## Files

- `main.tex` — editable Beamer source.
- `figures/` — vector PDF figures used by the slides, including the 1966 analysis figures and the robustness plot.
- `notes/speaker_notes.md` — a concise 10-minute speaking guide.
- `main.pdf` — compiled presentation.
- `overleaf_upload.zip` — source bundle for a new Overleaf project.

## Open in Overleaf

1. Create a blank project in Overleaf.
2. Upload `overleaf_upload.zip` (or upload `main.tex` and the PDFs in `figures/`).
3. Set `main.tex` as the main document and compile with pdfLaTeX.

The deck uses standard Beamer packages and keeps figures in PDF format for crisp paper and presentation reproduction. The TeX source searches both the repository's `figures/` folder and the project root, so it works with Overleaf's ZIP import as well as the local repository layout.

## Analysis source

The estimates, counts, and main figures come from `results/saturday_iv_1966_strike_covid_excluded/analysis_report.md`, with full summaries in `summary_statistics.csv`, first-stage and 2SLS details in `model_results.csv`, and sample audit counts in `data_audit.json`. The robustness figure is rebuilt with `make_robustness_plot.py` from the report's saved estimates.

The deck distinguishes statistical relevance from the untestable exclusion assumption. Its conclusion does not treat the Saturday first stage as evidence that the exclusion restriction holds, and does not claim that this analysis alone proves Ganz and Allsop's instrument invalid.
