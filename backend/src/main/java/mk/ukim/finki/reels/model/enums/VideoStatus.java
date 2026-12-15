package mk.ukim.finki.reels.model.enums;

public enum VideoStatus {
    UPLOADED,
    QUEUED,
    EXTRACTING_AUDIO,
    DIARIZING,
    TRANSCRIBING,
    SELECTING_MODEL,
    RENDERING,
    FINISHED,
    FAILED;

    public boolean isTerminal() {
        return this == FINISHED || this == FAILED;
    }
}
