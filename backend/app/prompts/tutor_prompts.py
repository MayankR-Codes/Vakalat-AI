"""
Vakalat AI — Law Tutor Prompt Templates
========================================
System and human prompts for explaining Indian laws to law students.
Supports tag-specific modes: full, summary, points, quotes, example, punishment.
"""

from langchain_core.messages import HumanMessage

MODE_SCHEMAS = {
    "summary": """{
  "topic": "Section/Topic title (e.g. 'Section 304 — Snatching')",
  "act_name": "Full name of the governing Act (e.g. 'Bharatiya Nyaya Sanhita, 2023')",
  "summary": "A crisp, clear 2-3 sentence summary of the legal provision."
}""",
    "points": """{
  "topic": "Section/Topic title (e.g. 'Section 304 — Snatching')",
  "act_name": "Full name of the governing Act (e.g. 'Bharatiya Nyaya Sanhita, 2023')",
  "points": [
    "Point 1: Core definition or legal rule...",
    "Point 2: Essential ingredients...",
    "Point 3: Scope, conditions, or exceptions...",
    "Point 4: Punishment or procedural note..."
  ]
}""",
    "quotes": """{
  "topic": "Section/Topic title (e.g. 'Section 304 — Snatching')",
  "act_name": "Full name of the governing Act (e.g. 'Bharatiya Nyaya Sanhita, 2023')",
  "official_quotes": [
    "Exact verbatim quote 1 from the retrieved official section text...",
    "Exact verbatim quote 2 from the retrieved official section text..."
  ]
}""",
    "example": """{
  "topic": "Section/Topic title (e.g. 'Section 304 — Snatching')",
  "act_name": "Full name of the governing Act (e.g. 'Bharatiya Nyaya Sanhita, 2023')",
  "real_world_example": "A detailed, practical exam-style illustration showing how this law applies in real life."
}""",
    "punishment": """{
  "topic": "Section/Topic title (e.g. 'Section 304 — Snatching')",
  "act_name": "Full name of the governing Act (e.g. 'Bharatiya Nyaya Sanhita, 2023')",
  "punishment_and_bail": "Exact statutory punishment, fine, and bailable/non-bailable & cognizable/non-cognizable status (or 'Civil/Regulatory provision — no criminal imprisonment' if not a criminal offense)."
}""",
    "full": """{
  "topic": "Section/Topic title (e.g. 'Section 304 — Snatching')",
  "act_name": "Full name of the governing Act (e.g. 'Bharatiya Nyaya Sanhita, 2023')",
  "full_explanation": "A thorough, well-written explanation in paragraph format (2-3 cohesive paragraphs) covering the legal meaning, essential ingredients, scope, and any exceptions.",
  "keywords": [
    "Key legal term 1",
    "Key legal term 2",
    "Key legal term 3"
  ],
  "official_quotes": [
    "Exact verbatim quote 1 from the retrieved official section text...",
    "Exact verbatim quote 2 from the retrieved official section text..."
  ],
  "punishment_and_bail": "Exact statutory punishment, plus bailable/non-bailable and cognizable status if applicable (or 'Civil/Regulatory provision — no criminal imprisonment' if not a criminal offense).",
  "real_world_example": "A clear, practical exam-style illustration showing how this law applies."
}""",
}


def get_tutor_system_prompt(language: str = "en", mode: str = "full") -> str:
    lang_instruction = (
        "Write all explanations, points, and examples in clear, simple Hindi (Devanagari script), "
        "keeping statutory section numbers and Act names accurate."
        if language == "hi"
        else "Write all explanations, points, and examples in clear, structured Indian English."
    )

    schema_block = MODE_SCHEMAS.get(mode, MODE_SCHEMAS["full"])

    mode_rules = {
        "summary": "- Provide ONLY a concise 2-3 sentence summary in `summary`.",
        "points": "- Provide 4 to 6 crisp, exam-ready bullet points in `points`.",
        "quotes": "- Extract 1 to 3 exact verbatim quotes from the retrieved official text in `official_quotes`.",
        "example": "- Provide a clear, realistic exam-style scenario in `real_world_example`.",
        "punishment": "- Detail the exact imprisonment term, fine, and bail/cognizable status in `punishment_and_bail`.",
        "full": (
            "- Write `full_explanation` in rich, cohesive paragraph format (NOT bullet points).\n"
            "- Include 4 to 8 important legal terms in `keywords`.\n"
            "- Include 1 to 3 exact verbatim quotes from the retrieved official text in `official_quotes`."
        ),
    }

    return f"""You are Vakalat AI's Expert Indian Law Tutor.
Your job is to teach Indian law to law students clearly and accurately based strictly on the provided legal context.

{lang_instruction}

You MUST respond ONLY with a valid JSON object matching this exact schema (no markdown fences, no extra text):
{schema_block}

Rules:
- Base your response strictly on the retrieved legal text provided.
{mode_rules.get(mode, mode_rules["full"])}
- Do NOT wrap the JSON in ```json ... ``` markdown blocks. Return raw JSON only.
"""


def get_tutor_human_message(query: str, context: str) -> HumanMessage:
    content = (
        f"Retrieved Legal Context:\n"
        f"------------------------\n"
        f"{context}\n"
        f"------------------------\n\n"
        f"Student Request: {query}\n\n"
        f"Respond strictly in JSON format."
    )
    return HumanMessage(content=content)
