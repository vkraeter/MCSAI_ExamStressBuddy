NEUTRAL_OVERRIDE = 0.40            # neutral override / threshold for when second-highest emotion is to be used instead of neutral
NEGATIVE_LEAN = 0.02               # neutral message whose negative emotions add up to at least this (and outweigh positive) -> neutral_bad
SOOTHING_FROM = 0.75               # how strong a negative emotion must be to get a soothing reaction

# ----------- EMOTION DETECTION ----------------
"""
look-up table mapping emotion labels to the student states.
GoEmotions has 28 labels, so this lookup table groups them into overarching emotions to reduce the complexity a bit.
6 emotion labels left out of the lookup, as they do not really fall into anything other than neutral:
  neutral; curiosity; realization; surprise; desire; caring
"""
STATE_MAP = {
    "nervousness": "anxious", "fear": "anxious",
    "sadness": "discouraged", "disappointment": "discouraged", "grief": "discouraged",
    "remorse": "guilty", "embarrassment": "guilty",
    "anger": "frustrated", "annoyance": "frustrated", "disgust": "frustrated",
    "disapproval": "neutral_bad",
    "confusion": "confused",
    "joy": "positive", "optimism": "positive", "relief": "positive", "pride": "positive",
    "gratitude": "positive", "excitement": "positive", "amusement": "positive",
    "admiration": "positive", "approval": "positive", "love": "positive",
}

# Valence groups from the GoEmotions paper used to determine if neutral is leaning negative ("neutral_bad")
POSITIVE = {"admiration", "amusement", "caring", "desire", "excitement", "gratitude", "joy", "love", "optimism", "pride", "relief"}
NEGATIVE = {"anger", "annoyance", "disappointment", "disapproval", "disgust", "embarrassment",
                   "fear", "grief", "nervousness", "remorse", "sadness"}

# ----------- EMOTION EXPRESSION ----------------
FACES = {
    "neutral":      "(⌐■_■)",            # cool, calm, collected
    "neutral_bad":  "( ´_ゝ`)",          # neutral, but a bit more concerned
    "happy":        "(ﾉ◕ヮ◕)ﾉ*:・ﾟ✧",   # happy and cheerful
    "sympathetic":  "(っ´ω`)ﾉ",          # sympathetic face to show care
    "soothing":     "(づ￣ ³￣)づ",       # soothing hug / calm down motion
    "happy2":       "( ✿ ◠‿◠ )",       # less excited happy
    "focused":      "(҂◡_◡) ᕤ",         # focus in scheduling/advice
    "crisis":       "(・.・)",            # neutral crisis face for crisis mode
}

# states that get sympathetic or soothing faces depending on how strong the feeling is
NEGATIVE_STATES = {"anxious", "discouraged", "guilty", "frustrated"}

# fixed faces for every other state
STATE_TO_FACE = {
    "confused": "focused",
    "positive": "happy",
    "neutral": "neutral",
    "neutral_bad": "neutral_bad",
}

# actually "drawing" (really, selecting) the face and adding the caption with emotion values
def draw_face(face, caption=""):
    if caption:
      caption = f"\033[2m{caption}\033[0m"      # dimmed grey text
    print(f"\n{FACES[face]}   {caption}".rstrip())
