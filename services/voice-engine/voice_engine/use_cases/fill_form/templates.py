"""Built-in form templates shipped with the app (photo/XLSForm import comes later)."""

from typing import Any

from voice_engine.domain.forms.exceptions import FormTemplateNotFoundError
from voice_engine.domain.forms.template import FormTemplate, parse_template


def _l(en: str, te: str, hi: str) -> dict[str, str]:
    return {"en": en, "te": te, "hi": hi}


HOUSEHOLD_SURVEY: dict[str, Any] = {
    "key": "household_survey",
    "version": 1,
    "icon": "users",
    "title": _l("Household survey", "కుటుంబ సర్వే", "परिवार सर्वेक्षण"),
    "description": _l(
        "Family members, age, education, and documents",
        "కుటుంబ సభ్యులు, వయసు, చదువు, పత్రాలు",
        "परिवार के सदस्य, उम्र, शिक्षा और दस्तावेज़",
    ),
    "code_lists": {
        "relation": [
            {
                "code": "HEAD",
                "label": _l("Head", "కుటుంబ పెద్ద", "मुखिया"),
                "synonyms": ["head of family", "yajamani", "యజమాని", "मुखिया"],
            },
            # Codes are relative to the HEAD. Speaker-relative words (అమ్మ, నాన్న, తమ్ముడు) are
            # deliberately NOT synonyms: "my mother" is the head's SPOUSE when father is the head.
            {
                "code": "SPOUSE",
                "label": _l("Wife / Husband", "భార్య / భర్త", "पत्नी / पति"),
                "synonyms": ["wife", "husband", "spouse"],
            },
            {
                "code": "SON",
                "label": _l("Son", "కొడుకు", "बेटा"),
                "synonyms": ["కుమారుడు", "पुत्र"],
                "implies": {"sex": "M"},
            },
            {
                "code": "DAUGHTER",
                "label": _l("Daughter", "కూతురు", "बेटी"),
                "synonyms": ["కుమార్తె", "पुत्री"],
                "implies": {"sex": "F"},
            },
            {"code": "FATHER", "label": _l("Father", "తండ్రి", "पिता"), "implies": {"sex": "M"}},
            {"code": "MOTHER", "label": _l("Mother", "తల్లి", "माता"), "implies": {"sex": "F"}},
            {"code": "BROTHER", "label": _l("Brother", "సోదరుడు", "भाई"), "implies": {"sex": "M"}},
            {"code": "SISTER", "label": _l("Sister", "సోదరి", "बहन"), "implies": {"sex": "F"}},
            {
                "code": "DAUGHTER_IN_LAW",
                "label": _l("Daughter-in-law", "కోడలు", "बहू"),
                "implies": {"sex": "F"},
            },
            {
                "code": "SON_IN_LAW",
                "label": _l("Son-in-law", "అల్లుడు", "दामाद"),
                "implies": {"sex": "M"},
            },
            {"code": "GRANDCHILD", "label": _l("Grandchild", "మనవడు / మనవరాలు", "पोता / पोती")},
            {"code": "OTHER", "label": _l("Other", "ఇతర", "अन्य")},
        ],
        "education": [
            {
                "code": "NONE",
                "label": _l("No schooling", "చదువు లేదు", "अनपढ़"),
                "synonyms": ["illiterate", "no education"],
            },
            {"code": "PRIMARY", "label": _l("Primary (1–5)", "ప్రాథమిక (1–5)", "प्राथमिक (1–5)")},
            {"code": "MIDDLE", "label": _l("Middle (6–8)", "మాధ్యమిక (6–8)", "माध्यमिक (6–8)")},
            {
                "code": "CLASS_10",
                "label": _l("Class 10", "పదో తరగతి", "दसवीं"),
                "synonyms": ["SSC", "10th", "tenth", "matric", "పది", "मैट्रिक"],
            },
            {
                "code": "CLASS_12",
                "label": _l("Class 12 / Intermediate", "ఇంటర్మీడియట్", "बारहवीं"),
                "synonyms": [
                    "intermediate",
                    "inter",
                    "12th",
                    "PUC",
                    "HSC",
                    "plus two",
                    "ఇంటర్",
                    "इंटर",
                ],
            },
            {
                "code": "DIPLOMA",
                "label": _l("Diploma / ITI", "డిప్లొమా / ITI", "डिप्लोमा / ITI"),
                "synonyms": ["ITI", "polytechnic"],
            },
            {
                "code": "GRADUATE",
                "label": _l("Graduate", "డిగ్రీ", "स्नातक"),
                "synonyms": ["degree", "BTech", "B.Tech", "BE", "BSc", "BCom", "BA", "MBBS", "డిగ్రీ"],
            },
            {
                "code": "POSTGRADUATE",
                "label": _l("Post-graduate", "పీజీ", "स्नातकोत्तर"),
                "synonyms": ["PG", "MTech", "MSc", "MBA", "MA", "MCom", "PhD"],
            },
        ],
    },
    "sections": [
        {
            "key": "household",
            "title": _l("Household", "కుటుంబం", "परिवार"),
            "fields": [
                {
                    "key": "village",
                    "type": "text",
                    "required": True,
                    "label": _l("Village / area", "గ్రామం / ప్రాంతం", "गाँव / इलाका"),
                },
                {
                    "key": "house_number",
                    "type": "text",
                    "label": _l("House number", "ఇంటి నంబర్", "मकान नंबर"),
                },
                {
                    "key": "declared_member_count",
                    "type": "integer",
                    "min": 1,
                    "max": 40,
                    "label": _l("Number of members", "సభ్యుల సంఖ్య", "सदस्यों की संख्या"),
                },
                {
                    "key": "ration_card_type",
                    "type": "select",
                    "label": _l("Ration card type", "రేషన్ కార్డు రకం", "राशन कार्ड प्रकार"),
                    "options": [
                        {"code": "APL", "label": _l("APL", "APL", "APL")},
                        {
                            "code": "BPL",
                            "label": _l("BPL / White card", "BPL / తెల్ల కార్డు", "BPL"),
                            "synonyms": ["white card", "తెల్ల కార్డు", "pink card"],
                        },
                        {"code": "AAY", "label": _l("Antyodaya", "అంత్యోదయ", "अंत्योदय")},
                        {"code": "NONE", "label": _l("No card", "కార్డు లేదు", "कार्ड नहीं")},
                    ],
                },
            ],
        },
        {
            "key": "members",
            "title": _l("Members", "సభ్యులు", "सदस्य"),
            "repeat": {"min": 1, "max": 40, "item_label": _l("Member", "సభ్యుడు", "सदस्य")},
            "summary_fields": ["relation_to_head", "age"],
            "fields": [
                {"key": "name", "type": "text", "label": _l("Name", "పేరు", "नाम")},
                {
                    "key": "relation_to_head",
                    "type": "select",
                    "required": True,
                    "code_list": "relation",
                    "label": _l("Relation to head", "పెద్దతో సంబంధం", "मुखिया से संबंध"),
                },
                {
                    "key": "sex",
                    "type": "select",
                    "required": True,
                    "label": _l("Sex", "లింగం", "लिंग"),
                    "options": [
                        {
                            "code": "M",
                            "label": _l("Male", "పురుషుడు", "पुरुष"),
                            "synonyms": ["man", "boy"],
                        },
                        {
                            "code": "F",
                            "label": _l("Female", "స్త్రీ", "महिला"),
                            "synonyms": ["woman", "girl"],
                        },
                        {
                            "code": "O",
                            "label": _l("Other", "ఇతర", "अन्य"),
                            "synonyms": ["transgender"],
                        },
                    ],
                },
                {
                    "key": "age",
                    "type": "integer",
                    "min": 0,
                    "max": 120,
                    "required": True,
                    "label": _l("Age", "వయసు", "उम्र"),
                },
                {
                    "key": "marital_status",
                    "type": "select",
                    "label": _l("Marital status", "వైవాహిక స్థితి", "वैवाहिक स्थिति"),
                    "options": [
                        {
                            "code": "NEVER_MARRIED",
                            "label": _l("Never married", "పెళ్లి కాలేదు", "अविवाहित"),
                            "synonyms": ["single", "unmarried"],
                        },
                        {"code": "MARRIED", "label": _l("Married", "పెళ్లయింది", "विवाहित")},
                        {"code": "WIDOWED", "label": _l("Widowed", "వితంతువు", "विधवा / विधुर")},
                        {
                            "code": "SEPARATED",
                            "label": _l("Separated / divorced", "విడాకులు", "तलाकशुदा"),
                        },
                    ],
                },
                {
                    "key": "education",
                    "type": "select",
                    "code_list": "education",
                    "label": _l("Education", "చదువు", "शिक्षा"),
                },
                {"key": "occupation", "type": "text", "label": _l("Occupation", "వృత్తి", "पेशा")},
                {
                    "key": "has_aadhaar",
                    "type": "boolean",
                    "required": True,
                    "sensitive": True,
                    "label": _l("Has Aadhaar", "ఆధార్ ఉందా", "आधार है"),
                },
                {
                    "key": "has_ration_card",
                    "type": "boolean",
                    "sensitive": True,
                    "label": _l("Has ration card", "రేషన్ కార్డు ఉందా", "राशन कार्ड है"),
                },
                {
                    "key": "has_passport",
                    "type": "boolean",
                    "sensitive": True,
                    "label": _l("Has passport", "పాస్‌పోర్ట్ ఉందా", "पासपोर्ट है"),
                },
            ],
        },
    ],
    "rules": [
        {
            "id": "member_count_matches",
            "type": "count_matches",
            "level": "error",
            "group": "members",
            "count_path": "household.declared_member_count",
            "message": _l(
                "You said {declared} members but described {actual}. Who is missing or extra?",
                "మీరు {declared} మంది అన్నారు, కానీ {actual} మంది గురించి చెప్పారు. ఎవరు తప్పిపోయారు?",
                "आपने {declared} सदस्य बताए, पर {actual} के बारे में बताया। कौन छूट गया?",
            ),
        },
        {
            "id": "one_head",
            "type": "exactly_one",
            "level": "error",
            "group": "members",
            "field": "relation_to_head",
            "value": "HEAD",
            "message": _l(
                "Who is the head of the family? There must be exactly one.",
                "కుటుంబ పెద్ద ఎవరు? ఒక్కరే ఉండాలి.",
                "परिवार का मुखिया कौन है? एक ही होना चाहिए।",
            ),
        },
        {
            "id": "children_younger",
            "type": "younger_than",
            "level": "warning",
            "group": "members",
            "field": "age",
            "role_field": "relation_to_head",
            "subject_values": ["SON", "DAUGHTER"],
            "than_values": ["HEAD", "SPOUSE"],
            "message": _l(
                "Member {number} is {age}, not younger than the parents ({elder}). "
                "Is the age right?",
                "సభ్యుడు {number} వయసు {age}, తల్లిదండ్రుల ({elder}) కంటే తక్కువ కాదు. వయసు సరైనదేనా?",
                "सदस्य {number} की उम्र {age} है, माता-पिता ({elder}) से कम नहीं। क्या उम्र सही है?",
            ),
        },
        {
            "id": "graduate_age",
            "type": "min_value_when",
            "level": "warning",
            "group": "members",
            "field": "age",
            "when_field": "education",
            "when_values": ["GRADUATE", "POSTGRADUATE"],
            "min": 19,
            "message": _l(
                "Member {number} is {value} but has a degree. Is that right?",
                "సభ్యుడు {number} వయసు {value}, కానీ డిగ్రీ ఉంది. ఇది సరైనదేనా?",
                "सदस्य {number} की उम्र {value} है पर डिग्री है। क्या यह सही है?",
            ),
        },
    ],
}

TAILOR_MEASUREMENT: dict[str, Any] = {
    "key": "tailor_measurement",
    "version": 1,
    "icon": "scissors",
    "title": _l("Tailor measurements", "టైలర్ కొలతలు", "दर्ज़ी नाप"),
    "description": _l(
        "Customer, garments, and measurements in inches",
        "కస్టమర్, బట్టలు, కొలతలు (ఇంచుల్లో)",
        "ग्राहक, कपड़े और नाप (इंच में)",
    ),
    "sections": [
        {
            "key": "customer",
            "title": _l("Customer", "కస్టమర్", "ग्राहक"),
            "fields": [
                {
                    "key": "customer_name",
                    "type": "text",
                    "required": True,
                    "label": _l("Customer name", "కస్టమర్ పేరు", "ग्राहक का नाम"),
                },
                {"key": "phone", "type": "phone", "label": _l("Phone", "ఫోన్", "फ़ोन")},
                {
                    "key": "delivery_date",
                    "type": "date",
                    "label": _l("Delivery date", "డెలివరీ తేదీ", "डिलीवरी तारीख"),
                },
            ],
        },
        {
            "key": "garments",
            "title": _l("Garments", "బట్టలు", "कपड़े"),
            "repeat": {"min": 1, "max": 20, "item_label": _l("Garment", "బట్ట", "कपड़ा")},
            "summary_fields": ["garment_type", "quantity"],
            "fields": [
                {
                    "key": "garment_type",
                    "type": "select",
                    "required": True,
                    "label": _l("Garment", "బట్ట రకం", "कपड़ा"),
                    "options": [
                        {
                            "code": "SHIRT",
                            "label": _l("Shirt", "షర్ట్", "शर्ट"),
                            "synonyms": ["చొక్కా", "कमीज़"],
                        },
                        {
                            "code": "PANT",
                            "label": _l("Pant", "ప్యాంట్", "पैंट"),
                            "synonyms": ["trouser", "trousers", "पतलून"],
                        },
                        {"code": "KURTA", "label": _l("Kurta", "కుర్తా", "कुर्ता")},
                        {
                            "code": "BLOUSE",
                            "label": _l("Blouse", "జాకెట్", "ब्लाउज़"),
                            "synonyms": ["రవిక"],
                        },
                    ],
                },
                {
                    "key": "quantity",
                    "type": "integer",
                    "min": 1,
                    "max": 20,
                    "label": _l("Quantity", "ఎన్ని", "कितने"),
                },
                {
                    "key": "chest",
                    "type": "measurement",
                    "unit": "in",
                    "min": 15,
                    "max": 70,
                    "visible_if": {"field": "garment_type", "in": ["SHIRT", "KURTA", "BLOUSE"]},
                    "label": _l("Chest", "ఛాతీ", "छाती"),
                },
                {
                    "key": "shoulder",
                    "type": "measurement",
                    "unit": "in",
                    "min": 8,
                    "max": 30,
                    "visible_if": {"field": "garment_type", "in": ["SHIRT", "KURTA", "BLOUSE"]},
                    "label": _l("Shoulder", "భుజం", "कंधा"),
                },
                {
                    "key": "sleeve",
                    "type": "measurement",
                    "unit": "in",
                    "min": 3,
                    "max": 40,
                    "visible_if": {"field": "garment_type", "in": ["SHIRT", "KURTA", "BLOUSE"]},
                    "label": _l("Sleeve", "చేతి పొడవు", "आस्तीन"),
                },
                {
                    "key": "collar",
                    "type": "measurement",
                    "unit": "in",
                    "min": 10,
                    "max": 25,
                    "visible_if": {"field": "garment_type", "in": ["SHIRT", "KURTA"]},
                    "label": _l("Collar", "కాలర్", "कॉलर"),
                },
                {
                    "key": "waist",
                    "type": "measurement",
                    "unit": "in",
                    "min": 15,
                    "max": 70,
                    "visible_if": {"field": "garment_type", "in": ["PANT"]},
                    "label": _l("Waist", "నడుము", "कमर"),
                },
                {
                    "key": "length",
                    "type": "measurement",
                    "unit": "in",
                    "min": 5,
                    "max": 70,
                    "label": _l("Length", "పొడవు", "लंबाई"),
                },
                {"key": "notes", "type": "text", "label": _l("Notes", "గమనికలు", "नोट्स")},
            ],
        },
    ],
}

_BUILTIN_RAW = (HOUSEHOLD_SURVEY, TAILOR_MEASUREMENT)
_BUILTIN: dict[str, FormTemplate] = {raw["key"]: parse_template(raw) for raw in _BUILTIN_RAW}


def builtin_templates() -> tuple[FormTemplate, ...]:
    return tuple(_BUILTIN.values())


def get_template(key: str, version: int | None = None) -> FormTemplate:
    template = _BUILTIN.get(key)
    if template is None or (version is not None and template.version != version):
        raise FormTemplateNotFoundError(key)
    return template
