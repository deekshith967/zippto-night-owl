# Research and Architecture

## Architecture: approved

See the [design document](docs/design/2026-12-23-night-owl-design.md), sections 4 to 6, and later changes in [DECISIONS.md](DECISIONS.md). In short: Python builds and checks the tables, DuckDB SQL independently confirms the 12 answers, and the Streamlit dashboard, PDF report and Ask the Data all use the same metric functions.

ECC agents help during development only. They are not part of the finished application.

## Research: pending

**No research has been done yet.** It is a separate later phase and needs approval to start.

| Topic | Status |
|---|---|
| Quick-commerce unit economics | Pending |
| Delivery and dark-store cost allocation | Pending |
| Online experimentation and randomisation diagnostics | Pending |
| CUPED and other experiment analysis methods | Pending |
| Customer retention and cohort analysis | Pending |
| Short-term retail demand forecasting | Pending |
| Open-source analytics engineering tools | Pending |
| Natural-language-to-SQL and grounded conversational analytics | Pending |
| Multi-agent analytics architectures | Pending |

Only sources that have been opened and read may be listed. For each one, record: title and URL, author or organisation, publication date, methodology, what was implemented and what was only proposed, strengths and limitations, relevance to Zippto, and a recommendation to adopt, adapt or reject.
