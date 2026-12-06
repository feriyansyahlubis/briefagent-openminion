"""Render a validated Brief as publish-ready Markdown."""

from __future__ import annotations

from .models import Brief


def render_markdown(brief: Brief) -> str:
    lines = [f"# Daily Brief — {brief.date}", ""]
    lines.append(brief.summary)
    lines.append("")
    for asset in brief.assets:
        lines.append(f"## {asset.symbol} — ${asset.price_usd:,.2f} ({asset.change_24h_pct:+.2f}% 24h)")
        lines.append("")
        lines.append(f"- **Direction:** {asset.direction}")
        if asset.support_usd is not None:
            lines.append(f"- **Support:** ${asset.support_usd:,.2f}")
        if asset.resistance_usd is not None:
            lines.append(f"- **Resistance:** ${asset.resistance_usd:,.2f}")
        if asset.catalysts:
            lines.append("- **Catalysts:**")
            lines.extend(f"  - {c}" for c in asset.catalysts)
        if asset.risks:
            lines.append("- **Risks:**")
            lines.extend(f"  - {r}" for r in asset.risks)
        lines.append("")
    if brief.funding_note:
        lines.append(f"**Funding:** {brief.funding_note}")
        lines.append("")
    if brief.yesterday_context:
        lines.append(f"**vs yesterday:** {brief.yesterday_context}")
        lines.append("")
    lines.append(f"_Confidence: {brief.confidence:.2f} · Sources: {', '.join(brief.sources) or '—'}_")
    lines.append("")
    return "\n".join(lines)
