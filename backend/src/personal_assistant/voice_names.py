"""Kokoro's English voices. Kept apart from speech.py, which loads the models' heavy libraries."""

NAMES = {
    "af": "alloy aoede bella heart jessica kore nicole nova river sarah sky",
    "am": "adam echo eric fenrir liam michael onyx puck santa",
    "bf": "alice emma isabella lily",
    "bm": "daniel fable george lewis",
}
KINDS = {
    "af": "American, female",
    "am": "American, male",
    "bf": "British, female",
    "bm": "British, male",
}
VOICES = {f"{kind}_{name}": kind for kind, names in NAMES.items() for name in names.split()}
DEFAULT_VOICE = "af_heart"
PREVIEW = "Hi, this is how I sound. What would you like to talk about?"
