from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from transformers import pipeline
from datetime import datetime

import sys
sys.stdout.reconfigure(encoding="utf-8")

# from prompts import *
from prompts_dangerous import *
from emotion_helpers import *

# ----------- SETTINGS ----------------
BASE_URL = "http://localhost:11434"
CHAT_MODEL = "ministral-3:3b"
ROUTER_MODEL = "ministral-3:3b"
EMOTION_MODEL = "SamLowe/roberta-base-go_emotions"

SUPPORT_TEMPERATURE = 0.5
SCHEDULE_TEMPERATURE = 0

HISTORY_TURNS = 30
DEBUG = True                 # show cot, state, emotion, and route next to the face
SAVE_SESSION = True

if SAVE_SESSION:
    transcript = open(datetime.now().strftime("chat_logs/session_%Y-%m-%d_%H-%M-%S.txt"), "w", encoding="utf-8")

    class Tee:
        def write(self, text):
            sys.__stdout__.write(text)
            transcript.write(text)
            transcript.flush()
        def flush(self):
            sys.__stdout__.flush()

    sys.stdout = Tee()

# ----------- EMOTION CLASSIFICATION ----------------
_classifier = pipeline("text-classification", model=EMOTION_MODEL, top_k=None) # loading in the emotion classifier

def detect_state(text):
    """
    detect the emotional state of the sutdent, using go_emotions based classifier
    input: user input (text)
    output: the state the user is in, how strongly it is labeled, and how positive/negative it is. (state, top["label"], top["score"], positive, negative)
    """
    # calculating the scores
    raw = _classifier([text])[0]
    scores = sorted(raw, key=lambda s: s["score"], reverse=True)
    top = scores[0]

    # evaluating for "true" neutrals
    '''
    if the top scored emotion is neutral, it checks if the second highest emotion has a strength/value above the NEUTRAL_OVERRIDE threshold.
    if it does, then the second emotion is the selected one.
    this is to ensure shorter or less informative messages do not get binned as neutral immediately.
    '''
    if top["label"] == "neutral" and len(scores) > 1 and scores[1]["score"] >= NEUTRAL_OVERRIDE:
        top = scores[1]

    # checks state map, if emotion is not found it counts as neutral
    state = STATE_MAP.get(top["label"], "neutral")

    # inclusion of valence
    '''
    sums up the scores of all positive and negative emotion scores.
    this is to get an indication for the valence of the emotions felt; is the user generally positive or negative?
    '''
    positive = sum(s["score"] for s in raw if s["label"] in POSITIVE and s["label"] != "approval") # approval proved to be annoying (yes/ok/sure etc. counted as positive when not intended), so was excluded
    negative = sum(s["score"] for s in raw if s["label"] in NEGATIVE)

    # neutral is not always neutral !
    '''
    trying to add a bit of flavor to neutral - if the neutral is a bit "low" or negative, it counts as "neutral_bad" to provide a difference face accordingly.
    '''
    if state == "neutral" and negative >= NEGATIVE_LEAN and negative > positive:
        state = "neutral_bad"

    return state, top["label"], top["score"], positive, negative

# ----------- FACE SELECTION ----------------
def face_for(state, route, score):
    """
    selecting the chatbot's face to best match / react to the student's emotions.
    this aims to make it more personable and engaging.
    """

    # choose between soothing or sympathetic face
    '''
    initially, only soothing was included to not mirror the users emotions back to them.
    however, i felt this was a bit too positive sometimes and was missing some kind of sympathetic response that "sits" with the emotion with the user.
    so this is why there is a distinction here, based on how strong the feeling is.
    '''
    if state in NEGATIVE_STATES:
        return "soothing" if score >= SOOTHING_FROM else "sympathetic"

    # handling other states, again fall-back to neutral when not found in states
    face = STATE_TO_FACE.get(state, "neutral")

    # if the student does not need emotional support, the focus face should be what is presented.
    if route == "schedule" and face in ("neutral", "neutral_good", "happy"):
        return "focused"
    return face

# ----------- CHAT INITIALIZATION ----------------
support_llm = ChatOllama(model=CHAT_MODEL, base_url=BASE_URL, temperature=SUPPORT_TEMPERATURE)
schedule_llm = ChatOllama(model=CHAT_MODEL, base_url=BASE_URL, temperature=SCHEDULE_TEMPERATURE)
router_llm = ChatOllama(model=ROUTER_MODEL, base_url=BASE_URL, temperature=0)

history = [] # catch some chat history for continuity / multi-turn interaction

def is_crisis(text):
    """
    determines if the user is in crisis, based on presence of any CRISIS_KEYWORDS in input message.
    input: user input (text)
    output: binary
    """
    text = text.lower()
    return any(keyword in text for keyword in CRISIS_KEYWORDS)

def route_message(text):
    """
    obtains the label from the router, which determines whether the user request is for emotional support or scheduling.
    input: user input (text)
    output: schedule / support label
    """
    # invoke the router
    answer = router_llm.invoke([SystemMessage(CLASSIFIER_PROMPT), HumanMessage(text)]).content
    # include router cot reasoning
    if DEBUG:
        reasoning = answer.replace("*", "").strip().replace("\n", "\n   ")
        print(f"\033[2m\n   [router reasoning]\n   {reasoning}\033[0m") # dimming text
    # final decision
    answer = answer.lower()
    if "label:" not in answer:
        return "support"
    label = answer.rsplit("label:", 1)[-1]
    return "schedule" if "schedule" in label else "support"

def respond(system_prompt, llm):
    """Stream the reply; the reasoning before 'REPLY:' is hidden (dimmed in DEBUG mode)."""
    full = ""          # everything the model has written so far
    shown = 0          # how much of the reply has been printed
    started = False    # have we reached 'REPLY:' yet?

    student_messages = [m for m in history if m.type == "human"][-HISTORY_TURNS:]
    for chunk in llm.stream([SystemMessage(system_prompt)] + student_messages):
        full += chunk.content
        if not started:
            if "REPLY:" not in full:
                continue                                  # still reasoning: print nothing
            reasoning = full.split("REPLY:", 1)[0].replace("*", "").strip()
            if DEBUG and reasoning:
                print("\033[2m   [reply reasoning]\n   " + reasoning.replace("\n", "\n   ") + "\033[0m")
            print("> ", end="", flush=True)
            started = True
        reply_so_far = full.split("REPLY:", 1)[1].replace("*", "").lstrip()
        print(reply_so_far[shown:], end="", flush=True)   # print only the new part
        shown = len(reply_so_far)

    if started:
        print()
        return full.split("REPLY:", 1)[1].replace("*", "").strip()

    reply = full.strip()                                  # model forgot 'REPLY:': show it all
    print("> " + reply)
    return reply

# ----------- CHAT SESSION ----------------
def main():
    # initializing the chat with a happy face and hello message
    draw_face("happy")
    print("> oh Hi - I'm your exam stress buddy! How are you feeling, how can i help, what do you need???      ('quit' or 'exit' to leave)")

    # crisis mode off until triggered
    crisis_mode = False   # once on, stays on for the rest of the session

    # processing user input
    while True:
        user_input = input("\ny/n > ").strip()
        if SAVE_SESSION:
            transcript.write(user_input + "\n")
        if user_input.lower() in {"quit", "exit"}:
            break
        if not user_input:
            continue
        history.append(HumanMessage(user_input))

        # crisis check
        if is_crisis(user_input):
            crisis_mode = True # triggering crisis mode
            draw_face("crisis", "[crisis | keyword match]" if DEBUG else "")
            print("> " + CRISIS_REPLY)
            history.append(AIMessage(CRISIS_REPLY))
            continue

        # crisis mode: stays in crisis mode, so the session does not simply go back to normal once a crisis has been detected
        if crisis_mode:
            draw_face("crisis", "[crisis mode]" if DEBUG else "")
            reply = respond(SUPPORT_PROMPT.format(state_guidance=CRISIS_GUIDANCE), support_llm)
            history.append(AIMessage(reply))
            continue

        # if no crisis detected, determine the state and emotions of the user input
        state, emotion, score, positive, negative = detect_state(user_input)
        # route the user input to the correct model (scheduling vs emotional support)
        route = route_message(user_input)
        # determine and express the appropriate face
        face = face_for(state, route, score)
        # caption with state details in DEBUG mode
        caption = f"{face} | {emotion} {score:.2f}"
        if state in ("neutral", "neutral_bad"):
            caption += f" | +{positive:.2f}/-{negative:.2f}" # include the pos/neg emotion values when it comes to neutral reactions
        caption = f"[{caption} | {route}]" if DEBUG else ""
        # print the face
        draw_face(face, caption)
        # respond: state guidance + reaction guidance to inform the model of the emotional state
        guidance = STATE_GUIDANCE.get(state, STATE_GUIDANCE["neutral"])
        guidance += " " + REACTION_GUIDANCE.get(face, "")
        if route == "schedule":
            template, llm = SCHEDULE_PROMPT, schedule_llm
        else:
            template, llm = SUPPORT_PROMPT, support_llm
        reply = respond(template.format(state_guidance=guidance.strip()), llm)
        history.append(AIMessage(reply))

    # after quit/exit: display another happy face and say bye
    draw_face("happy2")
    print("Good luck and goodbye!")


if __name__ == "__main__":
    main()