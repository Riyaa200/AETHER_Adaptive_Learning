BORED_EMOTIONS = ['Sad', 'Neutral', 'Disgust', 'Fear']
BORED_THRESHOLD_SECONDS = 10  # can be 8–15 seconds

bored_time = 0

def is_bored(emotion, fps=5):
    """
    emotion: predicted emotion label
    fps: how many emotion predictions per second
    """

    global bored_time

    if emotion in BORED_EMOTIONS:
        bored_time += 1 / fps
    else:
        bored_time = 0

    if bored_time >= BORED_THRESHOLD_SECONDS:
        return "BORED"
    else:
        return "NOT BORED"
