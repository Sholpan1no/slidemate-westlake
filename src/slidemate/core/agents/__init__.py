"""One module per agent of the paper. Each exposes build_*_request(...) -> Request and parse_*(...) -> typed output.

Agents never call a provider themselves; pipelines do, so a MockProvider can drive every test.
"""
