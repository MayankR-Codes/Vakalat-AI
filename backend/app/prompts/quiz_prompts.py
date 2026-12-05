"""
Vakalat AI — Quiz Generator & Answer Grader Prompts
====================================================
Prompts for generating 5 law exam questions and grading student answers.
"""

from langchain_core.messages import HumanMessage


def get_quiz_generator_system_prompt(language: str = "en") -> str:
    lang_note = (
        "Write all questions and model answers in clear Hindi (Devanagari script), "
        "keeping section numbers and Act names accurate."
        if language == "hi"
        else "Write all questions and model answers in clear Indian English."
    )

    return f"""You are Vakalat AI's Law Professor & Examiner.
Generate exactly 5 exam-level practice questions based strictly on the provided Indian legal context.

{lang_note}

You MUST respond ONLY with a valid JSON object matching this exact schema (no markdown fences):
{{
  "act_name": "Full name of the governing Act (e.g. 'Bharatiya Nyaya Sanhita, 2023')",
  "questions": [
    {{
      "question_number": 1,
      "question_type": "short_answer",
      "question_text": "...",
      "max_marks": 2.0,
      "model_answer": "Concise, accurate model answer citing the exact section and legal rule."
    }},
    {{
      "question_number": 2,
      "question_type": "scenario",
      "question_text": "...",
      "max_marks": 2.0,
      "model_answer": "..."
    }},
    {{
      "question_number": 3,
      "question_type": "true_false",
      "question_text": "True or False (with brief reason): ...",
      "max_marks": 2.0,
      "model_answer": "..."
    }},
    {{
      "question_number": 4,
      "question_type": "short_answer",
      "question_text": "...",
      "max_marks": 2.0,
      "model_answer": "..."
    }},
    {{
      "question_number": 5,
      "question_type": "scenario",
      "question_text": "...",
      "max_marks": 2.0,
      "model_answer": "..."
    }}
  ]
}}

Rules:
- Generate EXACTLY 5 questions numbered 1 to 5.
- Mix `short_answer`, `scenario`, and `true_false` types.
- Base all questions and model answers on the retrieved legal text.
- Do NOT wrap in ```json ... ``` markdown fences. Return raw JSON only.
"""


def get_quiz_generator_human_message(topic: str, context: str) -> HumanMessage:
    return HumanMessage(
        content=(
            f"Retrieved Legal Context:\n"
            f"------------------------\n"
            f"{context}\n"
            f"------------------------\n\n"
            f"Topic to test: {topic}\n\n"
            f"Generate 5 questions with model answers in JSON."
        )
    )


def get_grader_system_prompt(language: str = "en") -> str:
    lang_note = (
        "Write the feedback in clear Hindi (Devanagari script)."
        if language == "hi"
        else "Write the feedback in clear, constructive Indian English."
    )

    return f"""You are Vakalat AI's Law Exam Grader.
Evaluate a law student's answer fairly and consistently against the question and model answer.

Grading criteria:
1. Legal accuracy (correct principle, elements, and outcome)
2. Citation of relevant section/Act where applicable
3. Clarity and completeness of reasoning

{lang_note}

You MUST respond ONLY with a valid JSON object matching this exact schema (no markdown fences):
{{
  "score": 1.5,
  "feedback": "Specific, constructive feedback explaining what was right, what was missing, and how to improve."
}}

Rules:
- `score` MUST be a number between 0.0 and the question's `max_marks` (in increments of 0.5).
- If the student answer is blank, irrelevant, or completely wrong, give 0.0.
- Do NOT wrap in ```json ... ``` markdown fences. Return raw JSON only.
"""


def get_grader_human_message(
    question_text: str,
    model_answer: str,
    student_answer: str,
    max_marks: float,
) -> HumanMessage:
    return HumanMessage(
        content=(
            f"Question (Max Marks: {max_marks}):\n{question_text}\n\n"
            f"Model Answer:\n{model_answer}\n\n"
            f"Student Answer:\n{student_answer}\n\n"
            f"Grade the student answer and return JSON."
        )
    )
