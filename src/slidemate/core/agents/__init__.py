"""One module per agent of the paper. Each exposes build_request(...) -> Request and parse(...) -> typed output (the tutor has build_hint_request/parse_hint and build_explanation_request/parse_explanation).

Agents never call a provider themselves; pipelines do, so a MockProvider can drive every test.
"""
