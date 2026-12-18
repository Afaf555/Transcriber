package mk.ukim.finki.reels.model.dto;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import mk.ukim.finki.reels.model.enums.VideoStatus;

public record ProgressUpdateDto(
        @NotNull VideoStatus status,
        @NotNull @Min(0) @Max(100) Integer progress,
        String message,
        String selectedModel,
        Integer speakerCount,
        String outputPath,
        String modelStats,
        String transcript,
        String title,
        String inputPath
) {
}
