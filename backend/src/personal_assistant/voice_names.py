"""Kokoro's voices. Kept apart from speech.py, which loads the models' heavy libraries."""

NAMES = {
    "af": "alloy aoede bella heart jessica kore nicole nova river sarah sky",
    "am": "adam echo eric fenrir liam michael onyx puck santa",
    "bf": "alice emma isabella lily",
    "bm": "daniel fable george lewis",
    "ef": "dora",
    "em": "alex santa",
    "ff": "siwis",
    "hf": "alpha beta",
    "hm": "omega psi",
    "if": "sara",
    "im": "nicola",
    "jf": "alpha gongitsune nezumi tebukuro",
    "jm": "kumo",
    "pf": "dora",
    "pm": "alex santa",
    "zf": "xiaobei xiaoni xiaoxiao xiaoyi",
    "zm": "yunjian yunxi yunxia yunyang",
}
ACCENTS = {
    "a": "American English",
    "b": "British English",
    "e": "Spanish",
    "f": "French",
    "h": "Hindi",
    "i": "Italian",
    "j": "Japanese",
    "p": "Brazilian Portuguese",
    "z": "Mandarin Chinese",
}
KINDS = {kind: f"{ACCENTS[kind[0]]}, {'female' if kind[1] == 'f' else 'male'}" for kind in NAMES}
VOICES = {f"{kind}_{name}": kind for kind, names in NAMES.items() for name in names.split()}
DEFAULT_VOICE = "af_heart"
SAMPLE = "Hi, this is how I sound. What would you like to talk about?"
