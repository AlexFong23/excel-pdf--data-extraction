"""Origin status of each part and alerts about its values.

Status (3-step rule):
  1. Non-originating declaration (criterion NE, NE sheet or file, a title that says
     ineligible/non-originating, confirmation NO)            -> non_originating
  2. The row says it is originating (criterion A-E or confirmation YES):
       any country outside USMCA                              -> review
       otherwise                                              -> originating
  3. The row says nothing:
       any country outside USMCA                              -> non_originating
       otherwise                                              -> review  (no_criterion)

status_reason lists ALL the signals found, separated by commas, so that in
'review' both sides can be seen.

Alerts: shape checks on each part. They do not change row_type or status.
"""
from parts import countries
from parts import vocabulary as voc

# Signals that declare non-originating (step 1)
CRITERION_NE = "criterion_ne"
SHEET_OR_FILE_NE = "sheet_or_file_ne"
TITLE_NON_ORIGINATING = "title_non_originating"
CONFIRMATION_NO = "confirmation_says_no"
# Signals that say originating (step 2)
ORIGINATING_CRITERION = "originating_criterion"
CONFIRMATION_YES = "confirmation_says_yes"
# Country
COUNTRY_OUTSIDE_USMCA = "country_outside_usmca"
NO_CRITERION = "no_criterion"

DECLARE_NON_ORIGINATING = {CRITERION_NE, SHEET_OR_FILE_NE, TITLE_NON_ORIGINATING, CONFIRMATION_NO}
SAY_ORIGINATING = {ORIGINATING_CRITERION, CONFIRMATION_YES}

# Alerts
ALERT_HTS = "hts_invalid_format"
ALERT_CRITERION = "criterion_not_recognized"
ALERT_COUNTRY = "country_not_recognized"
ALERT_CONFLICT = "conflict_between_sheets"


def signals(values, role):
    """Ordered list of signal codes for a part."""
    found = []
    criterion = (values.get("criterion") or "").strip().upper()
    confirmation = (values.get("origin_confirmation") or "").strip().upper()

    if criterion == voc.NON_ORIGINATING_CRITERION:
        found.append(CRITERION_NE)
    if role.has(voc.DETECTION_SHEET_INELIGIBLE) or role.has(voc.DETECTION_FILE_NE):
        found.append(SHEET_OR_FILE_NE)
    if role.has(voc.DETECTION_TITLE_NON_ORIGINATING):
        found.append(TITLE_NON_ORIGINATING)
    if confirmation in voc.NO_VALUES:
        found.append(CONFIRMATION_NO)
    if criterion in voc.ORIGINATING_CRITERIA:
        found.append(ORIGINATING_CRITERION)
    if confirmation in voc.YES_VALUES:
        found.append(CONFIRMATION_YES)

    codes, _ = countries.read_countries(values.get("country_of_origin"))
    if countries.outside_usmca(codes):
        found.append(COUNTRY_OUTSIDE_USMCA)
    return found


def calculate_status(values, role):
    """Return (status, status_reason)."""
    found = signals(values, role)
    declares_non = any(s in DECLARE_NON_ORIGINATING for s in found)
    says_yes = any(s in SAY_ORIGINATING for s in found)
    country_outside = COUNTRY_OUTSIDE_USMCA in found

    if declares_non:
        status = voc.STATUS_NON_ORIGINATING
    elif says_yes:
        status = voc.STATUS_REVIEW if country_outside else voc.STATUS_ORIGINATING
    elif country_outside:
        status = voc.STATUS_NON_ORIGINATING
    else:
        status = voc.STATUS_REVIEW
        found.append(NO_CRITERION)
    return status, ",".join(found)


def value_alerts(values):
    """List of alert codes for the shape of the values. The value is saved as it is."""
    alerts = []
    hts = (values.get("hts") or "").strip()
    if hts and not voc.HTS_RE.match(hts):
        alerts.append(ALERT_HTS)
    criterion = (values.get("criterion") or "").strip().upper()
    if criterion and criterion not in voc.CRITERIA:
        alerts.append(ALERT_CRITERION)
    _, not_recognized = countries.read_countries(values.get("country_of_origin"))
    if not_recognized:
        alerts.append(ALERT_COUNTRY)
    return alerts
