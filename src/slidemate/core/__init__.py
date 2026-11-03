"""Research core of SlideMate: the paper's data model, agents, policies and pipelines.

This package is pure: it never imports slidemate.app, sqlite3 or http.server and never reads
os.environ. Model calls go through a slidemate.llm.base.Provider that callers inject.
"""
