package mk.ukim.finki.reels.config;

import mk.ukim.finki.reels.model.enums.VideoStatus;
import mk.ukim.finki.reels.service.domain.VideoJobService;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.stereotype.Component;

/**
 * After a restart the worker no longer knows about videos that were in progress.
 * Mark them as FAILED so they can be retried from the UI.
 */
@Component
public class InterruptedJobsRecovery {

    private final VideoJobService videoJobService;

    public InterruptedJobsRecovery(VideoJobService videoJobService) {
        this.videoJobService = videoJobService;
    }

    @EventListener(ApplicationReadyEvent.class)
    public void markInterruptedJobsAsFailed() {
        videoJobService.findAll().stream()
                .filter(job -> !job.getStatus().isTerminal())
                .forEach(job -> videoJobService.updateStatus(job.getId(), VideoStatus.FAILED, 100,
                        "Прекинато со рестарт – кликни Повтори"));
    }
}
