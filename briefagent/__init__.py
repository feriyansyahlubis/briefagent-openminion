"""BriefAgent — a daily crypto/XAU research-brief agent built on OpenMinion 0.1.

One useful, repeatable workflow: fetch live prices + news -> model writes a
structured brief (Pydantic) -> human approval gate -> brief saved to memory
so tomorrow's brief can build on today's.
"""

__version__ = "0.1.0"
