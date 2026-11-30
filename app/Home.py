"""GreenLend UI entry point. Run from the repo root: make ui (streamlit run app/Home.py)."""

import streamlit as st

import api_client
import ui

st.set_page_config(page_title="GreenLend", page_icon=":material/eco:", layout="wide")

api_client.wake_api_in_background()  # nudge a sleeping Render API; never waits
ui.sign_in_gate()

# (file, title, short nav label, icon, tooltip). Home is the landing page.
PAGES = [
    ("app_pages/home.py", "Home", "Home", ":material/home:",
     "Where to start today: quick score, top groups to approach, and your decisions."),
    ("app_pages/score.py", "Score a profile", "Score", ":material/person_search:",
     "Score one person, read why, then accept, edit or reject the suggestion."),
    ("app_pages/portfolio.py", "Priority portfolio", "Portfolio", ":material/groups:",
     "Groups of unbanked people worth an outreach campaign. Click a group to see why."),
    ("app_pages/country_lens.py", "Country lens", "Countries", ":material/public:",
     "Which markets look ready for green lending, and how people there reach finance."),
]

# Streamlit's own menu is hidden: ui.header is the only navigation (top on wide
# screens, bottom bar on phones). No sidebar.
page = st.navigation(
    [st.Page(path, title=title, icon=icon, help=help_, default=(i == 0))
     for i, (path, title, _, icon, help_) in enumerate(PAGES)],
    position="hidden",
)

active = next(path for path, title, *_ in PAGES if title == page.title)
ui.header([(path, short, icon) for path, _, short, icon, _ in PAGES], active)
st.title(page.title, icon=page.icon)
page.run()
ui.footer()
