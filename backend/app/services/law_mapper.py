"""
Vakalat AI — Old Law ↔ New Law Mapper
======================================
Maps between legacy Indian criminal/evidence statutes and the 2023 Criminal Laws:
  - IPC (Indian Penal Code, 1860)            ↔ BNS  (Bharatiya Nyaya Sanhita, 2023)
  - CrPC (Code of Criminal Procedure, 1973)  ↔ BNSS (Bharatiya Nagarik Suraksha Sanhita, 2023)
  - IEA (Indian Evidence Act, 1872)          ↔ BNSA (Bharatiya Sakshya Adhiniyam, 2023)
"""

import re
from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class LawMappingEntry:
    old_act: str
    old_section: str
    new_act: str
    new_section: str
    title: str
    note: str = ""

    @property
    def old_label(self) -> str:
        return f"{self.old_act} Section {self.old_section}" if self.old_section != "N/A" else "No direct old equivalent"

    @property
    def new_label(self) -> str:
        return f"{self.new_act} Section {self.new_section}"


LAW_MAPPINGS: List[LawMappingEntry] = [
    # ── IPC ↔ BNS (Substantive Criminal Law) ─────────────────────────────────
    LawMappingEntry("IPC", "120B", "BNS", "61", "Criminal conspiracy"),
    LawMappingEntry("IPC", "124A", "BNS", "152", "Acts endangering sovereignty, unity and integrity of India", "Sedition repealed; replaced by Section 152"),
    LawMappingEntry("IPC", "141", "BNS", "189", "Unlawful assembly"),
    LawMappingEntry("IPC", "147", "BNS", "191(2)", "Rioting"),
    LawMappingEntry("IPC", "153A", "BNS", "196", "Promoting enmity between different groups"),
    LawMappingEntry("IPC", "279", "BNS", "281", "Rash driving or riding on a public way"),
    LawMappingEntry("IPC", "294", "BNS", "296", "Obscene acts and songs"),
    LawMappingEntry("IPC", "295A", "BNS", "299", "Deliberate and malicious acts intended to outrage religious feelings"),
    LawMappingEntry("IPC", "302", "BNS", "103", "Punishment for murder", "Sub-section 103(2) specifically covers mob lynching"),
    LawMappingEntry("IPC", "304", "BNS", "105", "Punishment for culpable homicide not amounting to murder"),
    LawMappingEntry("IPC", "304A", "BNS", "106", "Causing death by negligence", "Includes hit-and-run provisions under 106(2)"),
    LawMappingEntry("IPC", "304B", "BNS", "80", "Dowry death"),
    LawMappingEntry("IPC", "306", "BNS", "108", "Abetment of suicide"),
    LawMappingEntry("IPC", "307", "BNS", "109", "Attempt to murder"),
    LawMappingEntry("IPC", "323", "BNS", "115(2)", "Punishment for voluntarily causing hurt"),
    LawMappingEntry("IPC", "324", "BNS", "118(1)", "Voluntarily causing hurt by dangerous weapons or means"),
    LawMappingEntry("IPC", "325", "BNS", "117(2)", "Punishment for voluntarily causing grievous hurt"),
    LawMappingEntry("IPC", "326A", "BNS", "124(1)", "Voluntarily causing grievous hurt by use of acid"),
    LawMappingEntry("IPC", "341", "BNS", "126(2)", "Wrongful restraint"),
    LawMappingEntry("IPC", "342", "BNS", "127(2)", "Wrongful confinement"),
    LawMappingEntry("IPC", "354", "BNS", "74", "Assault or criminal force to woman with intent to outrage her modesty"),
    LawMappingEntry("IPC", "354A", "BNS", "75", "Sexual harassment"),
    LawMappingEntry("IPC", "354C", "BNS", "77", "Voyeurism"),
    LawMappingEntry("IPC", "354D", "BNS", "78", "Stalking"),
    LawMappingEntry("IPC", "363", "BNS", "137(2)", "Punishment for kidnapping"),
    LawMappingEntry("IPC", "366", "BNS", "87", "Kidnapping, abducting or inducing woman to compel her marriage"),
    LawMappingEntry("IPC", "376", "BNS", "64", "Punishment for rape"),
    LawMappingEntry("IPC", "376D", "BNS", "70(1)", "Gang rape"),
    LawMappingEntry("IPC", "379", "BNS", "303(2)", "Punishment for theft"),
    LawMappingEntry("IPC", "380", "BNS", "305", "Theft in a dwelling house, or means of transportation or place of worship"),
    LawMappingEntry("IPC", "356", "BNS", "304", "Snatching", "Newly defined standalone Snatching offense in BNS 304 (previously IPC 356/379)"),
    LawMappingEntry("IPC", "384", "BNS", "308(2)", "Punishment for extortion"),
    LawMappingEntry("IPC", "392", "BNS", "309(4)", "Punishment for robbery"),
    LawMappingEntry("IPC", "395", "BNS", "310(2)", "Punishment for dacoity"),
    LawMappingEntry("IPC", "406", "BNS", "316(2)", "Punishment for criminal breach of trust"),
    LawMappingEntry("IPC", "411", "BNS", "317(2)", "Dishonestly receiving stolen property"),
    LawMappingEntry("IPC", "420", "BNS", "318(4)", "Cheating and dishonestly inducing delivery of property"),
    LawMappingEntry("IPC", "427", "BNS", "324(4)", "Mischief causing damage"),
    LawMappingEntry("IPC", "447", "BNS", "329(3)", "Punishment for criminal trespass"),
    LawMappingEntry("IPC", "448", "BNS", "329(4)", "Punishment for house-trespass"),
    LawMappingEntry("IPC", "465", "BNS", "336(2)", "Punishment for forgery"),
    LawMappingEntry("IPC", "468", "BNS", "336(3)", "Forgery for purpose of cheating"),
    LawMappingEntry("IPC", "471", "BNS", "340(2)", "Using as genuine a forged document or electronic record"),
    LawMappingEntry("IPC", "498A", "BNS", "85", "Husband or relative of husband of a woman subjecting her to cruelty"),
    LawMappingEntry("IPC", "499", "BNS", "356(1)", "Defamation"),
    LawMappingEntry("IPC", "500", "BNS", "356(2)", "Punishment for defamation"),
    LawMappingEntry("IPC", "504", "BNS", "352", "Intentional insult with intent to provoke breach of peace"),
    LawMappingEntry("IPC", "506", "BNS", "351(2)", "Punishment for criminal intimidation"),
    LawMappingEntry("IPC", "509", "BNS", "79", "Word, gesture or act intended to insult the modesty of a woman"),
    LawMappingEntry("IPC", "N/A", "BNS", "111", "Organised crime", "New offense in BNS 2023"),
    LawMappingEntry("IPC", "N/A", "BNS", "112", "Petty organised crime", "New offense in BNS 2023"),
    LawMappingEntry("IPC", "N/A", "BNS", "113", "Terrorist act", "New offense in BNS 2023"),
    LawMappingEntry("IPC", "N/A", "BNS", "69", "Sexual intercourse by employing deceitful means (false promise of marriage)", "New standalone offense in BNS 2023"),

    # ── CrPC ↔ BNSS (Criminal Procedure) ──────────────────────────────────────
    LawMappingEntry("CrPC", "41", "BNSS", "35", "When police may arrest without warrant"),
    LawMappingEntry("CrPC", "41A", "BNSS", "35(3)", "Notice of appearance before police officer"),
    LawMappingEntry("CrPC", "50", "BNSS", "47", "Person arrested to be informed of grounds of arrest and of right to bail"),
    LawMappingEntry("CrPC", "100", "BNSS", "103", "Persons in charge of closed place to allow search"),
    LawMappingEntry("CrPC", "125", "BNSS", "144", "Order for maintenance of wives, children and parents"),
    LawMappingEntry("CrPC", "144", "BNSS", "163", "Power to issue order in urgent cases of nuisance or apprehended danger"),
    LawMappingEntry("CrPC", "154", "BNSS", "173", "Information in cognizable cases (FIR / Zero FIR / e-FIR)"),
    LawMappingEntry("CrPC", "156", "BNSS", "175", "Police officer's power to investigate cognizable case"),
    LawMappingEntry("CrPC", "161", "BNSS", "180", "Examination of witnesses by police"),
    LawMappingEntry("CrPC", "164", "BNSS", "183", "Recording of confessions and statements"),
    LawMappingEntry("CrPC", "167", "BNSS", "187", "Procedure when investigation cannot be completed in twenty-four hours (Remand)"),
    LawMappingEntry("CrPC", "173", "BNSS", "193", "Report of police officer on completion of investigation (Chargesheet)"),
    LawMappingEntry("CrPC", "197", "BNSS", "218", "Prosecution of Judges and public servants"),
    LawMappingEntry("CrPC", "227", "BNSS", "250", "Discharge by Sessions Court"),
    LawMappingEntry("CrPC", "313", "BNSS", "351", "Power to examine the accused"),
    LawMappingEntry("CrPC", "320", "BNSS", "359", "Compounding of offences"),
    LawMappingEntry("CrPC", "436", "BNSS", "478", "In what cases bail to be taken (Bailable offences)"),
    LawMappingEntry("CrPC", "437", "BNSS", "480", "When bail may be taken in case of non-bailable offence"),
    LawMappingEntry("CrPC", "438", "BNSS", "482", "Direction for grant of bail to person apprehending arrest (Anticipatory Bail)"),
    LawMappingEntry("CrPC", "439", "BNSS", "483", "Special powers of High Court or Court of Session regarding bail"),
    LawMappingEntry("CrPC", "482", "BNSS", "528", "Saving of inherent powers of High Court (Quashing)"),

    # ── IEA ↔ BNSA (Evidence Act) ─────────────────────────────────────────────
    LawMappingEntry("IEA", "24", "BNSA", "22", "Confession caused by inducement, threat or promise"),
    LawMappingEntry("IEA", "25", "BNSA", "23(1)", "Confession to police officer not to be proved"),
    LawMappingEntry("IEA", "27", "BNSA", "23(2)", "How much of information received from accused may be proved"),
    LawMappingEntry("IEA", "32", "BNSA", "26", "Cases in which statement of relevant fact by person who is dead or cannot be found (Dying Declaration)"),
    LawMappingEntry("IEA", "45", "BNSA", "39", "Opinions of experts"),
    LawMappingEntry("IEA", "65B", "BNSA", "63", "Admissibility of electronic records (Certificate)"),
    LawMappingEntry("IEA", "101", "BNSA", "104", "Burden of proof"),
    LawMappingEntry("IEA", "113A", "BNSA", "117", "Presumption as to abetment of suicide by a married woman"),
    LawMappingEntry("IEA", "113B", "BNSA", "118", "Presumption as to dowry death"),
]

_ACT_NORM = {
    "ipc": "IPC",
    "indian penal code": "IPC",
    "bns": "BNS",
    "bharatiya nyaya sanhita": "BNS",
    "crpc": "CrPC",
    "cr.p.c": "CrPC",
    "code of criminal procedure": "CrPC",
    "bnss": "BNSS",
    "bharatiya nagarik suraksha sanhita": "BNSS",
    "iea": "IEA",
    "evidence act": "IEA",
    "indian evidence act": "IEA",
    "bnsa": "BNSA",
    "bsa": "BNSA",
    "bharatiya sakshya adhiniyam": "BNSA",
}


def _base_sec(sec: str) -> str:
    """Normalizes '318(4)' -> '318' for flexible matching."""
    return re.sub(r"\(.*?\)", "", sec).strip().upper()


def lookup_law_mapping(
    act: Optional[str] = None,
    section: Optional[str] = None,
    query: Optional[str] = None,
) -> List[dict]:
    """
    Finds matching Old ↔ New law mappings by act+section or free-text query.
    """
    target_act = _ACT_NORM.get((act or "").strip().lower())
    target_sec = (section or "").strip().upper()

    if query and not (target_act and target_sec):
        m = re.search(
            r"\b(IPC|BNS|CrPC|BNSS|IEA|BNSA|BSA)\b\s*(?:section|sec\.?|s\.?)?\s*(\d+[a-zA-Z]*(?:\(\d+\))?)",
            query,
            re.IGNORECASE,
        )
        if m:
            target_act = _ACT_NORM.get(m.group(1).lower(), m.group(1).upper())
            target_sec = m.group(2).upper()

    matches: List[LawMappingEntry] = []
    if target_act and target_sec:
        base_target = _base_sec(target_sec)
        for entry in LAW_MAPPINGS:
            if target_act in ("IPC", "CrPC", "IEA"):
                if entry.old_act == target_act and (
                    entry.old_section.upper() == target_sec
                    or _base_sec(entry.old_section) == base_target
                ):
                    matches.append(entry)
            else:
                if entry.new_act == target_act and (
                    entry.new_section.upper() == target_sec
                    or _base_sec(entry.new_section) == base_target
                ):
                    matches.append(entry)

    # Keyword search fallback if no exact act+section matched
    if not matches and query:
        q_low = query.lower()
        for entry in LAW_MAPPINGS:
            if any(w in entry.title.lower() for w in q_low.split() if len(w) > 3):
                matches.append(entry)

    return [
        {
            "old_act": e.old_act,
            "old_section": e.old_section,
            "old_label": e.old_label,
            "new_act": e.new_act,
            "new_section": e.new_section,
            "new_label": e.new_label,
            "title": e.title,
            "note": e.note,
        }
        for e in matches[:10]
    ]


def resolve_legacy_to_new(query: str) -> Optional[LawMappingEntry]:
    """
    If query mentions an old law like 'IPC 420', 'CrPC 154', or 'IEA 65B',
    returns the corresponding new LawMappingEntry (BNS/BNSS/BNSA).
    """
    m = re.search(
        r"\b(IPC|CrPC|Cr\.P\.C|IEA)\b\s*(?:section|sec\.?|s\.?)?\s*(\d+[a-zA-Z]*)",
        query,
        re.IGNORECASE,
    )
    if not m:
        return None
    old_act = _ACT_NORM.get(m.group(1).lower(), m.group(1).upper())
    old_sec = m.group(2).upper()
    base = _base_sec(old_sec)

    for entry in LAW_MAPPINGS:
        if entry.old_act == old_act and (
            entry.old_section.upper() == old_sec or _base_sec(entry.old_section) == base
        ):
            return entry
    return None


def augment_query_with_new_law(query: str) -> str:
    """
    If query references a legacy law (e.g. 'IPC 420'), appends its BNS/BNSS/BNSA
    equivalent so ChromaDB retrieval finds the new Act text accurately.
    """
    entry = resolve_legacy_to_new(query)
    if not entry:
        return query
    return f"{query} ({entry.new_label}: {entry.title})"
