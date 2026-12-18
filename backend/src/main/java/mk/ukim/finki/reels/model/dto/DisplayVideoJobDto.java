package mk.ukim.finki.reels.model.dto;

import com.fasterxml.jackson.annotation.JsonRawValue;
import mk.ukim.finki.reels.model.domain.VideoJob;
import mk.ukim.finki.reels.model.enums.VideoStatus;

import java.time.LocalDateTime;
import java.util.List;

public record DisplayVideoJobDto(
        Long id,
        String originalFilename,
        String sourceUrl,
        VideoStatus status,
        Integer progress,
        String message,
        String selectedModel,
        Integer speakerCount,
        @JsonRawValue String modelStats,
        @JsonRawValue String transcript,
        LocalDateTime createdAt,
        LocalDateTime updatedAt,
        LocalDateTime finishedAt
) {
    public static DisplayVideoJobDto from(VideoJob job) {
        return new DisplayVideoJobDto(
                job.getId(),
                job.getOriginalFilename(),
                job.getSourceUrl(),
                job.getStatus(),
                job.getProgress(),
                job.getMessage(),
                job.getSelectedModel(),
                job.getSpeakerCount(),
                job.getModelStats(),
                job.getTranscript(),
                job.getCreatedAt(),
                job.getUpdatedAt(),
                job.getFinishedAt()
        );
    }

    public static List<DisplayVideoJobDto> from(List<VideoJob> jobs) {
        return jobs.stream().map(DisplayVideoJobDto::from).toList();
    }
}
