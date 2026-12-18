"""Plain-language explanation of every check code (shown in the GUI, usable by the CLI)."""
from __future__ import annotations

from dataclasses import dataclass

from .models import ERROR, INFO, WARNING


@dataclass(frozen=True)
class Explanation:
    title: str
    meaning: str
    action: str


CODE_HELP = {
    "EMPTY_NAME": Explanation(
        "A name is empty",
        "A row has a registry number but no company name.",
        "Double-click the name cell and type the name from the PDF, or delete the row if it is junk.",
    ),
    "EMPTY_REG": Explanation(
        "A registry number is empty",
        "A row has a name but no commercial registry number.",
        "Type the registry number from the PDF, or delete the row if it should not be there.",
    ),
    "BAD_REG": Explanation(
        "A registry number is not a valid number",
        "The registry number contains letters or symbols, or it is zero or negative.",
        "Compare with the PDF. Usually the scan was misread; retype digits only.",
    ),
    "LEADING_ZERO_REG": Explanation(
        "Registry number starts with 0",
        "It will be saved as text so the zero is not lost.",
        "Fine if the PDF really shows the zero. If not, remove it.",
    ),
    "NAME_HAS_LATIN": Explanation(
        "English letters inside an Arabic name",
        "Names are normally fully Arabic, so this may be a scan mistake.",
        "Check the PDF. Ignore it if the company name really contains English letters.",
    ),
    "NAME_HAS_DIGIT": Explanation(
        "A digit inside a name",
        "A number inside a company name is unusual and may be a scan mistake.",
        "Check the PDF. Ignore it if the digit belongs to the name.",
    ),
    "NAME_ODD_CHAR": Explanation(
        "Unexpected symbols in a name",
        "The name contains symbols that normally do not appear in names.",
        "Check the PDF and remove stray marks left by the scan.",
    ),
    "NAME_ONE_WORD": Explanation(
        "A name with only one word",
        "Most company names have two or more words; the rest may be missing.",
        "Check the PDF. Ignore it if the name really is one word.",
    ),
    "NAME_DOUBLE_SPACE": Explanation(
        "Double space inside a name",
        "Harmless. The name is saved exactly as typed.",
        "Nothing is required. Retype the name if you want it tidy.",
    ),
    "EMPTY_GROUP": Explanation(
        "A certificate has no rows",
        "An empty certificate cannot be saved.",
        "Add rows to it, or delete the certificate.",
    ),
    "MISSING_CERT": Explanation(
        "Certificate number is missing",
        "Every certificate needs its number. Saving is blocked until it is typed.",
        "Select the certificate in step 2, type its number and press Enter.",
    ),
    "BAD_CERT": Explanation(
        "Certificate number is not valid",
        "The number is zero or negative.",
        "Type the real certificate number from the PDF.",
    ),
    "CERT_ODD_LENGTH": Explanation(
        "Certificate number is unusually long",
        "Numbers with more than 7 digits are rare; it is probably a typing mistake.",
        "Compare with the PDF and fix the number.",
    ),
    "CERT_IN_TARGET": Explanation(
        "This certificate number is already in the master",
        "The master already has a certificate with this number.",
        "Check the number. If it is correct, this certificate may already have been added.",
    ),
    "CERT_DUPLICATE_IN_PLAN": Explanation(
        "Two certificates have the same number",
        "You may have forgotten to merge pages that belong to one certificate.",
        "Merge the two certificates, or correct one of the numbers.",
    ),
    "REG_NAME_SPELLING": Explanation(
        "Same registry number, name spelled a little differently",
        "The master already has this registry number with a very similar name. Probably the same company with a spelling or scan difference.",
        "Compare with the PDF. Fix the name here, or accept it if the PDF really says so.",
    ),
    "REG_NAME_DIFFERENT": Explanation(
        "Registry number belongs to a different company",
        "The master already has this registry number under a very different name. Either the name or the number was misread, or the master has a mistake.",
        "Compare the PDF with both names. Correct whichever is wrong here; if the master is wrong, fix it in Excel later.",
    ),
    "NAME_REG_DIFFERENT": Explanation(
        "Known company with a different registry number",
        "The master already has this name with another registry number.",
        "Check the number on the PDF. It may be a misread digit, or a different company with the same name.",
    ),
    "DUP_IN_BATCH": Explanation(
        "Same company appears more than once in this batch",
        "Often legitimate in this data (a company can appear on several certificates). Information only.",
        "Nothing is required unless it is a real duplicate row.",
    ),
    "REAPPEND_SUSPECTED": Explanation(
        "This batch may already be in the master",
        "The first rows of this batch already appear in the master, one after another.",
        "Make sure you did not already save this batch. If you did, use Undo on the Save page or pick another file.",
    ),
    "SOURCE_ALREADY_APPENDED": Explanation(
        "This exact staging file was already saved",
        "The history log shows this same file was appended to this master before.",
        "Continue only if you really want it twice; otherwise pick the next staging file.",
    ),
    "PLAN_INVALID": Explanation(
        "The certificate grouping is inconsistent",
        "Some PDF pages are not part of any certificate, or are used twice.",
        "Go back to step 2 and review the groups.",
    ),
}

_FALLBACK = Explanation("Check result", "No extra explanation is available for this check.", "Read the message and compare with the PDF.")


def explain(code: str) -> Explanation:
    return CODE_HELP.get(code, _FALLBACK)


SEVERITY_TEXT = {
    ERROR: "Error: must be fixed before saving",
    WARNING: "Warning: please review, saving is still possible",
    INFO: "Note: information only",
}
