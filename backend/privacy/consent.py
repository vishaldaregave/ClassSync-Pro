# -*- coding: utf-8 -*-
"""DPDP Act 2023 & DPDP Rules 2025 (Rule 3) Notice and Consent Management.

Controls:
  - Itemised, plain-language notices in English, Hindi, and Marathi.
  - Data categories itemised: audio, transcripts, voiceprints (biometrics), images.
  - Purpose-specific consent: recording, voiceprint, ai_summary, translation, third_party.
  - Withdrawing consent is as easy as giving it; recorded with timestamp, notice version, language.
  - Biometric voiceprints treated as sensitive, off by default, requiring explicit separate opt-in.
"""
import time
import db

CURRENT_NOTICE_VERSION = "1.0.0-2025-11-14"

VALID_PURPOSES = {
    "recording": {
        "title_en": "Live Classroom Recording & Transcription",
        "title_hi": "कक्षा ऑडियो रिकॉर्डिंग और लाइव ट्रांसक्रिप्शन",
        "title_mr": "थेट वर्ग ऑडिओ रेकॉर्डिंग आणि लिप्यंतरण",
        "description_en": "Captures microphone audio to generate real-time classroom lecture transcripts.",
        "description_hi": "कक्षा व्याख्यानों का लाइव टेक्स्ट तैयार करने के लिए माइक्रोफोन ऑडियो कैप्चर करता है।",
        "description_mr": "थेट वर्ग व्याख्यानांचे मजकूर तयार करण्यासाठी मायक्रोफोन ऑडिओ कॅप्चर करतो.",
        "default": False,
        "is_biometric": False,
    },
    "voiceprint": {
        "title_en": "Speaker Voiceprints (Biometric Diarization)",
        "title_hi": "स्पीकर वॉइसप्रिंट (बायोमेट्रिक पहचान)",
        "title_mr": "स्पीकर व्हॉईसप्रिंट्स (बायोमेट्रिक ओळख)",
        "description_en": "Extracts acoustic vocal features to identify who spoke each sentence. Off by default; never exported.",
        "description_hi": "प्रत्येक वाक्य किसने बोला यह पहचानने के लिए आवाज की बायोमेट्रिक पहचान। डिफ़ॉल्ट रूप से बंद; कभी निर्यात नहीं।",
        "description_mr": "प्रत्येक वाक्य कोणी उच्चारले हे ओळखण्यासाठी आवाज बायोमेट्रिक वैशिष्ट्ये. डीफॉल्टनुसार बंद; कधीही निर्यात नाही.",
        "default": False,
        "is_biometric": True,
    },
    "ai_summary": {
        "title_en": "AI-Generated Summaries & Revision Questions",
        "title_hi": "एआई सारांश और परीक्षा पुनरीक्षण प्रश्न",
        "title_mr": "एआय-व्युत्पन्न सारांश आणि उजळणी प्रश्न",
        "description_en": "Processes lecture transcripts with LLMs to generate structured study notes, glossaries, and practice questions.",
        "description_hi": "अध्ययन नोट्स, शब्दावली और अभ्यास प्रश्न तैयार करने के लिए एलएलएम के साथ व्याख्यान ट्रांसक्रिप्ट संसाधित करता है।",
        "description_mr": "अभ्यास नोट्स, शब्दसंग्रह आणि सराव प्रश्न तयार करण्यासाठी व्याख्यान उतारा प्रक्रिया करतो.",
        "default": False,
        "is_biometric": False,
    },
    "translation": {
        "title_en": "Multilingual Translation (Indian Languages)",
        "title_hi": "बहुभाषी अनुवाद (भारतीय भाषाएं)",
        "title_mr": "बहुभाषिक भाषांतर (भारतीय भाषा)",
        "description_en": "Translates transcripts and class notes into 22 scheduled Indian languages (Hindi, Marathi, etc.).",
        "description_hi": "कक्षा ट्रांसक्रिप्ट को 22 अनुसूचित भारतीय भाषाओं (हिंदी, मराठी आदि) में अनुवादित करता है।",
        "description_mr": "वर्गाच्या उताऱ्यांचे 22 अनुसूचित भारतीय भाषांमध्ये (हिंदी, मराठी इ.) भाषांतर करतो.",
        "default": False,
        "is_biometric": False,
    },
    "third_party": {
        "title_en": "External Cloud AI Processing",
        "title_hi": "बाहरी क्लाउड एआई प्रसंस्करण",
        "title_mr": "बाह्य क्लाउड एआय प्रक्रिया",
        "description_en": "Allows using approved cloud ASR/LLM providers (e.g. Sarvam, Bhashini) hosted in Indian data centers.",
        "description_hi": "भारतीय डेटा केंद्रों में होस्ट किए गए स्वीकृत क्लाउड एएसआर/एलएलएम प्रदाताओं का उपयोग करने की अनुमति देता है।",
        "description_mr": "भारतीय डेटा केंद्रांमध्ये होस्ट केलेल्या मान्यताप्राप्त क्लाउड एएसआर/एलएलएम प्रदात्यांना वापरण्याची अनुमती देतो.",
        "default": False,
        "is_biometric": False,
    },
}

_NOTICES = {
    "en": {
        "title": "Itemised Privacy Notice under DPDP Act 2023 & DPDP Rules 2025",
        "version": CURRENT_NOTICE_VERSION,
        "data_collected": [
            {"category": "Audio Data", "details": "Classroom microphone speech recordings."},
            {"category": "Transcripts", "details": "Speech-to-text text lines with timestamps and speaker tags."},
            {"category": "Voiceprints (Biometric)", "details": "192-dimensional acoustic embeddings for speaker identification (off by default, deleted on request, never exported in DSAR)."},
            {"category": "Visual Records", "details": "Blackboard and lecture slide snapshots captured during class."},
        ],
        "purposes": VALID_PURPOSES,
        "retention": {
            "audio": "Audio files stored only if teacher enables it, retained for 0 to 30 days (default 7 days).",
            "transcripts": "Retained for the academic duration (up to 365 days) or until user deletion request.",
            "voiceprints": "Retained strictly until deleted or consent withdrawn.",
            "processing_logs": "Retained for at least 365 days in accordance with DPDP Rule 18 and CERT-In directions.",
        },
        "grievance_officer": {
            "name": "Data Protection & Grievance Officer",
            "email": "privacy@eeclass.local",
            "address": "EEClass Data Protection Office, Technology Bhavan, India",
            "response_window": "Acknowledgement within 24 hours, resolution within 7 working days.",
        },
        "withdrawal": "You may withdraw consent for any purpose at any time via Settings -> Privacy or API /api/privacy/consent/withdraw. Withdrawing consent for recording immediately halts transcription processing within one request.",
        "complaints": "If your grievance is not resolved satisfactorily, you have the statutory right to file a complaint with the Data Protection Board of India (DPBI) at https://dpbi.gov.in under Section 13(3) of the DPDP Act 2023 and Rule 14 of DPDP Rules 2025.",
    },
    "hi": {
        "title": "डीपीडीपी अधिनियम 2023 और डीपीडीपी नियम 2025 के तहत गोपनीयता सूचना",
        "version": CURRENT_NOTICE_VERSION,
        "data_collected": [
            {"category": "ऑडियो डेटा", "details": "कक्षा माइक्रोफोन से रिकॉर्ड किया गया भाषण।"},
            {"category": "ट्रांसक्रिप्ट", "details": "समय-मुहर और वक्ता लेबल के साथ टेक्स्ट लाइन्स।"},
            {"category": "वॉइसप्रिंट (बायोमेट्रिक)", "details": "स्पीकर पहचान के लिए 192-आयामी ध्वनिक एम्बेडिंग (डिफ़ॉल्ट रूप से बंद, अनुरोध पर हटाए गए, कभी निर्यात नहीं किए गए)।"},
            {"category": "विजुअल रिकॉर्ड्स", "details": "कक्षा के दौरान लिए गए श्यामपट्ट और स्लाइड स्नैपशॉट।"},
        ],
        "purposes": VALID_PURPOSES,
        "retention": {
            "audio": "ऑडियो केवल तभी संग्रहीत किया जाता है जब शिक्षक अनुमति दें, 0 से 30 दिन (डिफ़ॉल्ट 7 दिन) तक रखा जाता है।",
            "transcripts": "शैक्षणिक सत्र तक (365 दिनों तक) या उपयोगकर्ता द्वारा हटाने के अनुरोध तक।",
            "voiceprints": "सहमति वापस लेने या हटाने के अनुरोध तक ही रखा जाता है।",
            "processing_logs": "डीपीडीपी नियम 18 और सर्ट-इन निर्देशों के अनुसार कम से कम 365 दिनों तक सुरक्षित।",
        },
        "grievance_officer": {
            "name": "डेटा संरक्षण एवं शिकायत अधिकारी",
            "email": "privacy@eeclass.local",
            "address": "ईईक्लास डेटा संरक्षण कार्यालय, प्रौद्योगिकी भवन, भारत",
            "response_window": "24 घंटे में पावती, 7 कार्य दिवसों में समाधान।",
        },
        "withdrawal": "आप सेटिंग्स -> गोपनीयता या एपीआई /api/privacy/consent/withdraw के माध्यम से किसी भी समय सहमति वापस ले सकते हैं। सहमति वापस लेने पर रिकॉर्डिंग प्रसंस्करण तुरंत बंद हो जाता है।",
        "complaints": "यदि आपकी शिकायत का संतोषजनक समाधान नहीं होता है, तो आपको डीपीडीपी अधिनियम 2023 की धारा 13(3) और डीपीडीपी नियम 2025 के नियम 14 के तहत भारतीय डेटा संरक्षण बोर्ड (DPBI) के पास शिकायत दर्ज करने का कानूनी अधिकार है।",
    },
    "mr": {
        "title": "डीपीडीपी कायदा 2023 आणि डीपीडीपी नियम 2025 अंतर्गत गोपनीयता सूचना",
        "version": CURRENT_NOTICE_VERSION,
        "data_collected": [
            {"category": "ऑडिओ डेटा", "details": "वर्ग मायक्रोफोनमधून रेकॉर्ड केलेले भाषण."},
            {"category": "लिप्यंतरण (Transcripts)", "details": "वेळ-शिक्का आणि वक्त्यांच्या नावांसह मजकूर."},
            {"category": "व्हॉइसप्रिंट्स (बायोमेट्रिक)", "details": "वक्ता ओळखण्यासाठी ध्वनिक वैशिष्ट्ये (डीफॉल्टनुसार बंद, विनंतीनुसार हटवले जातात, कधीही निर्यात नाही)."},
            {"category": "दृश्य नोंदी", "details": "फळा आणि सादरीकरण स्लाइड्सचे स्नॅपशॉट."},
        ],
        "purposes": VALID_PURPOSES,
        "retention": {
            "audio": "शिक्षकांनी सक्षम केल्यासच ऑडिओ साठवला जातो, 0 ते 30 दिवस (डीफॉल्ट 7 दिवस).",
            "transcripts": "शैक्षणिक वर्षासाठी (365 दिवस) किंवा वापरकर्त्याने हटवण्याची विनंती करेपर्यंत.",
            "voiceprints": "संमती मागे घेईपर्यंत किंवा हटवण्याची विनंती येईपर्यंतच साठवले जाते.",
            "processing_logs": "डीपीडीपी नियम 18 आणि सर्ट-इन निर्देशांनुसार किमान 365 दिवस ठेवले जातात.",
        },
        "grievance_officer": {
            "name": "डेटा संरक्षण आणि तक्रार निवारण अधिकारी",
            "email": "privacy@eeclass.local",
            "address": "ईईक्लास डेटा संरक्षण कार्यालय, तंत्रज्ञान भवन, भारत",
            "response_window": "24 तासांच्या आत पोचपावती, 7 कामाच्या दिवसांत निवारण.",
        },
        "withdrawal": "तुम्ही सेटिंग्ज -> गोपनीयता किंवा एपीआई /api/privacy/consent/withdraw द्वारे कोणत्याही वेळी संमती मागे घेऊ शकता. संमती मागे घेतल्यास प्रक्रिया एका विनंतीच्या आत ताबडतोब थांबते.",
        "complaints": "तक्रारीचे समाधान न झाल्यास, तुम्हाला डीपीडीपी कायदा 2023 च्या कलम 13(3) आणि डीपीडीपी नियम 2025 च्या नियम 14 अन्वये डेटा प्रोटेक्शन बोर्ड ऑफ इंडिया (DPBI) कडे तक्रार करण्याचा वैधानिक अधिकार आहे.",
    },
}


def get_itemised_notice(lang="en", grievance_officer=None) -> dict:
    """Retrieve localized itemised notice in English, Hindi, or Marathi."""
    lang = (lang or "en").lower()
    if lang not in _NOTICES:
        lang = "en"
    notice = dict(_NOTICES[lang])
    if grievance_officer:
        notice["grievance_officer"] = grievance_officer
    return notice


def record_consent(user_key: str, purpose: str, granted: bool,
                   notice_version: str = CURRENT_NOTICE_VERSION,
                   language: str = "en", ip_address: str = None) -> bool:
    """Record or update consent for a specific purpose."""
    if not user_key or purpose not in VALID_PURPOSES:
        return False
    db.init_schema()
    now = time.time()
    with db.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO consents (user_key, purpose, granted, timestamp, notice_version, language, ip_address) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (user_key, purpose, bool(granted), now, notice_version or CURRENT_NOTICE_VERSION, language or "en", ip_address or "127.0.0.1")
            )
    return True


def record_bulk_consents(user_key: str, consent_dict: dict,
                         notice_version: str = CURRENT_NOTICE_VERSION,
                         language: str = "en", ip_address: str = None) -> dict:
    """Record multiple purpose consents at once."""
    results = {}
    for purpose, granted in (consent_dict or {}).items():
        if purpose in VALID_PURPOSES:
            ok = record_consent(user_key, purpose, bool(granted), notice_version, language, ip_address)
            results[purpose] = ok
    return results


def get_user_consents(user_key: str) -> dict:
    """Get the latest consent state for each purpose for a user."""
    if not user_key:
        return {p: False for p in VALID_PURPOSES}
    db.init_schema()
    consents = {p: False for p in VALID_PURPOSES}
    with db.connection() as conn:
        with conn.cursor() as cur:
            # Order by id asc so later records override earlier ones
            cur.execute(
                "SELECT purpose, granted FROM consents WHERE user_key = %s ORDER BY id ASC",
                (user_key,)
            )
            for row in cur.fetchall():
                p, granted = row[0], bool(row[1])
                if p in consents:
                    consents[p] = granted
    return consents


def has_consent(user_key: str, purpose: str) -> bool:
    """Check if the user has active, unrevoked consent for a specific purpose."""
    if not user_key or purpose not in VALID_PURPOSES:
        return False
    consents = get_user_consents(user_key)
    return bool(consents.get(purpose, False))


def withdraw_consent(user_key: str, purpose: str) -> bool:
    """Withdraw consent for a purpose. As easy as granting it."""
    if not user_key or purpose not in VALID_PURPOSES:
        return False
    return record_consent(user_key, purpose, False)


def withdraw_all_consents(user_key: str) -> dict:
    """Withdraw all consents for a user immediately."""
    results = {}
    for p in VALID_PURPOSES:
        results[p] = withdraw_consent(user_key, p)
    return results
