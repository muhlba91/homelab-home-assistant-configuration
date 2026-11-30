"""The Attention view: what needs a human, in lists that disappear when empty."""

import json

from dashboard.cards import greeting_section, lists_card
from dashboard.themes import PAGE_NAME, section_theme_name


def attention_view(config: dict) -> dict:
    """Return the Attention view.

    config: a validated config
    """
    name = json.dumps(config["registry"]["tabs"]["attention"])
    sections = [
        greeting_section(
            config,
            f"return bandSmall(this, eyebrow({name}));",
            "return bandHead(this, attention().headline());",
            name,
        ),
        {
            "type": "grid",
            "column_span": 3,
            "theme": section_theme_name("rooms"),
            "cards": [lists_card("return attention().lists();")],
        },
    ]
    return {
        "title": config["registry"]["tabs"]["attention"],
        "path": config["dashboard"]["attention_path"].rsplit("/", 1)[1],
        "icon": "mdi:wrench-outline",
        "theme": PAGE_NAME,
        "type": "sections",
        "max_columns": 3,
        "sections": sections,
    }
