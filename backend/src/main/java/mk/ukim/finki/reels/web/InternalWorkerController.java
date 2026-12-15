package mk.ukim.finki.reels.web;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import mk.ukim.finki.reels.model.dto.DisplayVideoJobDto;
import mk.ukim.finki.reels.model.dto.ProgressUpdateDto;
import mk.ukim.finki.reels.service.application.VideoJobApplicationService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/internal/videos")
@Tag(name = "Internal", description = "Callbacks from the Python worker")
public class InternalWorkerController {

    private final VideoJobApplicationService videoJobApplicationService;

    public InternalWorkerController(VideoJobApplicationService videoJobApplicationService) {
        this.videoJobApplicationService = videoJobApplicationService;
    }

    @Operation(summary = "Worker reports the current pipeline step")
    @PutMapping("/{id}/progress")
    public ResponseEntity<DisplayVideoJobDto> progress(@PathVariable Long id,
                                                       @Valid @RequestBody ProgressUpdateDto update) {
        return ResponseEntity.ok(videoJobApplicationService.applyProgress(id, update));
    }
}
