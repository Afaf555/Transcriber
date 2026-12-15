package mk.ukim.finki.reels.model.exception;

public class VideoJobNotFoundException extends RuntimeException {
    public VideoJobNotFoundException(Long id) {
        super("Video with id %d does not exist".formatted(id));
    }
}
