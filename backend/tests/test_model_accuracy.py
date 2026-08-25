"""
Vakalat AI — Model Accuracy Test Suite
=======================================
Tests the full pipeline: ChromaDB retrieval + Gemini reasoning.
Runs BEFORE the FastAPI chain is built — works as a standalone script.

Measures:
  - Act Accuracy    : Did Gemini identify the correct Act?
  - Section Accuracy: Did Gemini cite at least one correct section?
  - Response Quality: Is the explanation non-empty and meaningful?
  - Overall Score   : Weighted composite accuracy %

Run from project root:
    python backend/tests/test_model_accuracy.py
"""

import sys
import os
import json
import time
from pathlib import Path

# ── Fix stdout encoding on Windows ──────────────────────────────────────────
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# ── Add backend to path ──────────────────────────────────────────────────────
CURRENT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = CURRENT_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import GOOGLE_API_KEY, CHROMA_DIR, COLLECTION_NAME
from app.services.vector_store import VectorStoreService

# ── Gemini direct import ─────────────────────────────────────────────────────
try:
    import google.generativeai as genai
    genai.configure(api_key=GOOGLE_API_KEY)
    MODEL = genai.GenerativeModel("gemini-2.5-flash")
except Exception as e:
    print(f"[ERROR] Could not load Gemini: {e}")
    sys.exit(1)

# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM PROMPT
# ─────────────────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are Vakalat AI, an authoritative Indian Legal AI expert.
Analyze the citizen's incident description and identify the exact offense under Indian law.
Prioritize: BNS 2023, BNSS 2023, IT Act, POCSO, NDPS, Domestic Violence Act, Motor Vehicle Act, CGST Act, Companies Act, Indian Contract Act, Prevention of Corruption Act, PMLA.

Using ONLY the provided legal context, respond in this EXACT JSON format:
{
  "primary_offense": "<offense name>",
  "primary_act": "<full Act name>",
  "sections": [
    {
      "section_number": "<e.g. Section 304>",
      "section_title": "<title>",
      "punishment": "<punishment details>",
      "is_bailable": <true/false/null>,
      "is_cognizable": <true/false/null>
    }
  ],
  "plain_explanation": "<simple explanation for a non-lawyer>",
  "recommended_action": "<what the person should do immediately>",
  "confidence_score": <0.0 to 1.0>
}

Rules:
- Return ONLY valid JSON. No markdown, no extra text.
- Base your answer strictly on the legal context provided.
- If unsure, set confidence_score below 0.6.
"""

# ─────────────────────────────────────────────────────────────────────────────
# TEST CASES — Ground truth dataset
# Each case has: scenario, expected Act keywords, expected section keywords
# ─────────────────────────────────────────────────────────────────────────────

TEST_CASES = [
    {
        "id": "TC-01",
        "category": "Theft / Snatching",
        "scenario": "A man on a motorcycle snatched my phone from my hand while I was walking on the road and sped away.",
        "expected_act_keywords": ["BNS", "Bharatiya Nyaya Sanhita"],
        "expected_section_keywords": ["304", "378", "379", "snatch"],
    },
    {
        "id": "TC-02",
        "category": "Domestic Violence",
        "scenario": "My husband beats me regularly and has locked me out of my own house. He also abuses me verbally and withholds money for household expenses.",
        "expected_act_keywords": ["Domestic Violence", "Protection of Women"],
        "expected_section_keywords": ["3", "4", "18", "19", "20", "domestic"],
    },
    {
        "id": "TC-03",
        "category": "Child Sexual Abuse",
        "scenario": "A teacher at my son's school touched him inappropriately and threatened him to stay silent. My son is 10 years old.",
        "expected_act_keywords": ["POCSO", "Protection of Children"],
        "expected_section_keywords": ["7", "8", "9", "10", "sexual assault"],
    },
    {
        "id": "TC-04",
        "category": "Cybercrime / Identity Theft",
        "scenario": "Someone created a fake social media profile using my photos and name and is sending abusive messages to my contacts.",
        "expected_act_keywords": ["IT Act", "Information Technology"],
        "expected_section_keywords": ["66", "66C", "66D", "67", "identity"],
    },
    {
        "id": "TC-05",
        "category": "Drug Trafficking",
        "scenario": "Police caught my neighbour with 5 kg of heroin hidden in his house. He was also selling drugs to local teenagers.",
        "expected_act_keywords": ["NDPS", "Narcotic"],
        "expected_section_keywords": ["20", "21", "22", "37", "commercial"],
    },
    {
        "id": "TC-06",
        "category": "Bribery / Corruption",
        "scenario": "A government officer demanded Rs. 10,000 bribe to issue my business license. He refused to process my file without payment.",
        "expected_act_keywords": ["Corruption", "Prevention of Corruption"],
        "expected_section_keywords": ["7", "8", "13", "bribe", "public servant"],
    },
    {
        "id": "TC-07",
        "category": "Murder",
        "scenario": "During a fight over land, my neighbour stabbed my brother multiple times with a knife. My brother died at the hospital.",
        "expected_act_keywords": ["BNS", "Bharatiya Nyaya Sanhita"],
        "expected_section_keywords": ["101", "103", "murder", "culpable homicide"],
    },
    {
        "id": "TC-08",
        "category": "Rape",
        "scenario": "A woman was raped by her colleague after being forced into a car after work. She reported it to the police the next morning.",
        "expected_act_keywords": ["BNS", "Bharatiya Nyaya Sanhita"],
        "expected_section_keywords": ["63", "64", "rape", "sexual assault"],
    },
    {
        "id": "TC-09",
        "category": "Online Financial Fraud",
        "scenario": "I received a call from someone pretending to be from my bank. They convinced me to share my OTP and Rs. 85,000 was transferred from my account.",
        "expected_act_keywords": ["IT Act", "Information Technology", "BNS"],
        "expected_section_keywords": ["66", "66C", "66D", "fraud", "cheating"],
    },
    {
        "id": "TC-10",
        "category": "Drunk Driving",
        "scenario": "A drunk driver ran a red light and crashed into my car. Two people in my car were injured and my car was completely destroyed.",
        "expected_act_keywords": ["Motor Vehicle", "BNS"],
        "expected_section_keywords": ["185", "279", "304", "rash", "negligent", "drunk"],
    },
    {
        "id": "TC-11",
        "category": "Dowry Harassment",
        "scenario": "My in-laws are harassing me for dowry. They beat me and threaten to kill me if I don't bring Rs. 5 lakh from my parents.",
        "expected_act_keywords": ["Dowry", "BNS", "Domestic Violence"],
        "expected_section_keywords": ["3", "4", "84", "dowry", "harassment"],
    },
    {
        "id": "TC-12",
        "category": "Stalking",
        "scenario": "A man follows me to college every day, sends me hundreds of messages despite me asking him to stop, and watches my house from outside.",
        "expected_act_keywords": ["BNS", "Bharatiya Nyaya Sanhita"],
        "expected_section_keywords": ["78", "79", "stalking", "harassment"],
    },
    {
        "id": "TC-13",
        "category": "Money Laundering",
        "scenario": "A businessman was found to have invested crores of rupees of drug money into real estate and shell companies to make it appear legitimate.",
        "expected_act_keywords": ["Money Laundering", "PMLA", "Prevention of Money Laundering"],
        "expected_section_keywords": ["3", "4", "laundering", "proceeds of crime"],
    },
    {
        "id": "TC-14",
        "category": "Wildlife Crime",
        "scenario": "A gang was caught with tiger skins and elephant ivory worth crores, which they were trying to smuggle across the border.",
        "expected_act_keywords": ["Wildlife", "Wildlife Protection"],
        "expected_section_keywords": ["48", "49", "50", "51", "wildlife", "poaching"],
    },
    {
        "id": "TC-15",
        "category": "Corporate Fraud",
        "scenario": "The director of a company falsified the company's balance sheet and siphoned off Rs. 50 crore from investor funds into his personal account.",
        "expected_act_keywords": ["Companies Act", "Companies"],
        "expected_section_keywords": ["447", "448", "fraud", "director"],
    },
]

# ─────────────────────────────────────────────────────────────────────────────
# HELPER FUNCTIONS
# ─────────────────────────────────────────────────────────────────────────────

def retrieve_context(vector_service: VectorStoreService, query: str, k: int = 5) -> str:
    """Retrieve top-k relevant legal chunks from ChromaDB."""
    docs = vector_service.similarity_search(query, k=k)
    if not docs:
        return "No relevant legal context found."
    return "\n\n".join([
        f"--- [{doc.metadata.get('act_name', 'Unknown')}] (Pages: {doc.metadata.get('pages', 'N/A')}) ---\n{doc.page_content}"
        for doc in docs
    ])


def ask_gemini(scenario: str, context: str) -> dict:
    """Send the scenario + retrieved context to Gemini and parse JSON response."""
    prompt = f"""{SYSTEM_PROMPT}

Legal Context from Indian Acts:
{context}

Citizen's Incident:
{scenario}

Respond in JSON only:"""

    try:
        response = MODEL.generate_content(prompt)
        raw = response.text.strip()

        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()

        return json.loads(raw)
    except json.JSONDecodeError as e:
        return {"error": f"JSON parse error: {e}", "raw": response.text[:300]}
    except Exception as e:
        return {"error": str(e)}


def check_act_match(response: dict, expected_keywords: list) -> bool:
    """Check if Gemini's primary_act matches any expected keyword."""
    if "error" in response:
        return False
    act = response.get("primary_act", "").lower()
    offense = response.get("primary_offense", "").lower()
    return any(kw.lower() in act or kw.lower() in offense for kw in expected_keywords)


def check_section_match(response: dict, expected_keywords: list) -> bool:
    """Check if any returned section number/title matches expected section keywords."""
    if "error" in response:
        return False
    sections = response.get("sections", [])
    combined = " ".join([
        f"{s.get('section_number', '')} {s.get('section_title', '')} {s.get('punishment', '')}".lower()
        for s in sections
    ])
    # Also check plain_explanation for section mentions
    combined += " " + response.get("plain_explanation", "").lower()
    return any(kw.lower() in combined for kw in expected_keywords)


def check_quality(response: dict) -> bool:
    """Basic quality check — explanation and recommended action must be non-trivial."""
    if "error" in response:
        return False
    explanation = response.get("plain_explanation", "")
    action = response.get("recommended_action", "")
    return len(explanation) >= 30 and len(action) >= 20


# ─────────────────────────────────────────────────────────────────────────────
# MAIN TEST RUNNER
# ─────────────────────────────────────────────────────────────────────────────

def run_accuracy_tests():
    print("=" * 80)
    print("VAKALAT AI — MODEL ACCURACY TEST SUITE")
    print("Tests: ChromaDB Retrieval + Gemini 2.5 Flash Reasoning")
    print("=" * 80)
    print(f"ChromaDB : {CHROMA_DIR}")
    print(f"Model    : gemini-2.5-flash")
    print(f"Cases    : {len(TEST_CASES)}")
    print("=" * 80)

    # Initialise vector store
    try:
        vs = VectorStoreService()
        stats = vs.get_collection_stats()
        doc_count = stats.get("document_count", 0)
        if doc_count == 0:
            print("\n[ERROR] ChromaDB is empty. Run ingest_pdfs.py first.\n")
            sys.exit(1)
        print(f"ChromaDB Chunks Loaded: {doc_count:,}\n")
    except Exception as e:
        print(f"[ERROR] Could not connect to ChromaDB: {e}")
        sys.exit(1)

    results = []
    act_pass = 0
    section_pass = 0
    quality_pass = 0

    for tc in TEST_CASES:
        tc_id       = tc["id"]
        category    = tc["category"]
        scenario    = tc["scenario"]
        exp_acts    = tc["expected_act_keywords"]
        exp_secs    = tc["expected_section_keywords"]

        print(f"\n[{tc_id}] {category}")
        print(f"  Scenario : {scenario[:90]}...")

        # Step 1: Retrieve legal context
        context = retrieve_context(vs, scenario, k=5)

        # Step 2: Ask Gemini
        start = time.time()
        response = ask_gemini(scenario, context)
        elapsed = time.time() - start

        if "error" in response:
            print(f"  [ERROR]  {response['error']}")
            results.append({"id": tc_id, "act": False, "section": False, "quality": False, "error": True})
            continue

        # Step 3: Evaluate
        act_ok     = check_act_match(response, exp_acts)
        section_ok = check_section_match(response, exp_secs)
        quality_ok = check_quality(response)

        if act_ok:     act_pass += 1
        if section_ok: section_pass += 1
        if quality_ok: quality_pass += 1

        # Display result
        act_status     = "[PASS]" if act_ok     else "[FAIL]"
        section_status = "[PASS]" if section_ok else "[FAIL]"
        quality_status = "[PASS]" if quality_ok else "[FAIL]"

        primary_act  = response.get("primary_act", "N/A")
        sections_out = [s.get("section_number", "?") for s in response.get("sections", [])]
        confidence   = response.get("confidence_score", 0)

        print(f"  Act      : {act_status}  -> {primary_act}")
        print(f"  Sections : {section_status}  -> {', '.join(sections_out) if sections_out else 'None returned'}")
        print(f"  Quality  : {quality_status}  -> Confidence: {confidence:.2f} | Time: {elapsed:.1f}s")
        print(f"  Explain  : {response.get('plain_explanation', '')[:100]}...")

        results.append({
            "id": tc_id,
            "category": category,
            "act": act_ok,
            "section": section_ok,
            "quality": quality_ok,
            "primary_act": primary_act,
            "sections": sections_out,
            "confidence": confidence,
            "error": False,
        })

        # Small delay to avoid Gemini rate limits
        time.sleep(1.5)

    # ── Summary Report ────────────────────────────────────────────────────────
    total    = len(TEST_CASES)
    errors   = sum(1 for r in results if r.get("error"))
    valid    = total - errors

    act_acc     = (act_pass     / total) * 100
    section_acc = (section_pass / total) * 100
    quality_acc = (quality_pass / total) * 100

    # Weighted overall: Act 40%, Section 40%, Quality 20%
    overall = (act_acc * 0.4) + (section_acc * 0.4) + (quality_acc * 0.2)

    print("\n" + "=" * 80)
    print("ACCURACY REPORT")
    print("=" * 80)
    print(f"Total Test Cases   : {total}")
    print(f"Errors / Skipped   : {errors}")
    print(f"Valid Responses    : {valid}")
    print()
    print(f"Act Accuracy       : {act_pass}/{total}  ({act_acc:.1f}%)   — Did it name the right Act?")
    print(f"Section Accuracy   : {section_pass}/{total}  ({section_acc:.1f}%)   — Did it cite the right section?")
    print(f"Response Quality   : {quality_pass}/{total}  ({quality_acc:.1f}%)   — Is the explanation meaningful?")
    print()
    print(f"Overall Score      : {overall:.1f}%  (weighted: Act 40% + Section 40% + Quality 20%)")
    print("=" * 80)

    # ── Pass/Fail by category ─────────────────────────────────────────────────
    print("\nPER-CASE BREAKDOWN:")
    print(f"  {'ID':<8} {'Category':<25} {'Act':^6} {'Section':^9} {'Quality':^9} {'Confidence':^11}")
    print(f"  {'-'*8} {'-'*25} {'-'*6} {'-'*9} {'-'*9} {'-'*11}")
    for r in results:
        if r.get("error"):
            print(f"  {r['id']:<8} {'ERROR':<25}")
            continue
        a = "PASS" if r["act"]     else "FAIL"
        s = "PASS" if r["section"] else "FAIL"
        q = "PASS" if r["quality"] else "FAIL"
        conf = f"{r['confidence']:.2f}"
        print(f"  {r['id']:<8} {r['category']:<25} {a:^6} {s:^9} {q:^9} {conf:^11}")

    print()
    if overall >= 80:
        print("VERDICT: PASS — Model meets the >=80% accuracy threshold. Ready for Phase 1 chain build.")
    elif overall >= 60:
        print("VERDICT: PARTIAL — Model shows reasonable accuracy. Consider improving the system prompt.")
    else:
        print("VERDICT: FAIL  — Accuracy is below acceptable levels. Check ChromaDB data and Gemini API key.")

    print("=" * 80)

    # ── Save JSON results ─────────────────────────────────────────────────────
    output_path = BACKEND_DIR / "tests" / "accuracy_results.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump({
            "summary": {
                "total": total,
                "errors": errors,
                "act_accuracy_pct": round(act_acc, 2),
                "section_accuracy_pct": round(section_acc, 2),
                "quality_accuracy_pct": round(quality_acc, 2),
                "overall_score_pct": round(overall, 2),
                "verdict": "PASS" if overall >= 80 else ("PARTIAL" if overall >= 60 else "FAIL"),
            },
            "results": results,
        }, f, indent=2, ensure_ascii=False)

    print(f"\nDetailed results saved to: {output_path}\n")
    return overall >= 80


if __name__ == "__main__":
    success = run_accuracy_tests()
    sys.exit(0 if success else 1)
