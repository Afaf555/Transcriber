package mk.ukim.finki.reels.web;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import mk.ukim.finki.reels.model.dto.AddLinkDto;
import mk.ukim.finki.reels.model.dto.DisplayVideoJobDto;
import mk.ukim.finki.reels.service.application.VideoJobApplicationService;
import org.springframework.core.io.Resource;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.nio.charset.StandardCharsets;
import java.util.List;

@RestController
@RequestMapping("/api/videos")
@Tag(name = "Videos", description = "Upload reels, follow processing, download with subtitles")
public class VideoJobController {

    private final VideoJobApplicationService videoJobApplicationService;

    public VideoJobController(VideoJobApplicationService videoJobApplicationService) {
        this.videoJobApplicationService = videoJobApplicationService;
    }

    @Operation(summary = "Upload one or more videos; each is processed in the background")
    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<List<DisplayVideoJobDto>> upload(@RequestPart("files") List<MultipartFile> files) {
        return ResponseEntity.ok(videoJobApplicationService.upload(files));
    }

    @Operation(summary = "Add a video by link (YouTube, YouTube Shorts, TikTok; max 5 minutes, no playlists). "
            + "Returns at once with status DOWNLOADING; the worker downloads and processes it in the background")
    @PostMapping(value = "/link", consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<DisplayVideoJobDto> addLink(@Valid @RequestBody AddLinkDto body) {
        return ResponseEntity.ok(videoJobApplicationService.addLink(body.url()));
    }

    @Operation(summary = "All videos with their status and progress")
    @GetMapping
    public ResponseEntity<List<DisplayVideoJobDto>> findAll() {
        return ResponseEntity.ok(videoJobApplicationService.findAll());
    }

    @GetMapping("/{id}")
    public ResponseEntity<DisplayVideoJobDto> findById(@PathVariable Long id) {
        return ResponseEntity.ok(videoJobApplicationService.findById(id));
    }

    @Operation(summary = "Play the video with subtitles in the browser (supports seeking via Range requests)")
    @GetMapping("/{id}/stream")
    public ResponseEntity<Resource> stream(@PathVariable Long id) {
        // Spring answers Range headers for Resource bodies itself (206 Partial Content)
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, ContentDisposition.inline().build().toString())
                .contentType(MediaType.parseMediaType("video/mp4"))
                .body(videoJobApplicationService.loadOutput(id));
    }

    @Operation(summary = "Download the video with burned-in subtitles (only when FINISHED)")
    @GetMapping("/{id}/download")
    public ResponseEntity<Resource> download(@PathVariable Long id) {
        Resource resource = videoJobApplicationService.loadOutput(id);
        ContentDisposition disposition = ContentDisposition.attachment()
                .filename(videoJobApplicationService.outputFilename(id), StandardCharsets.UTF_8)
                .build();
        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, disposition.toString())
                .contentType(MediaType.parseMediaType("video/mp4"))
                .body(resource);
    }

    @Operation(summary = "Send a failed video to the worker again")
    @PostMapping("/{id}/retry")
    public ResponseEntity<DisplayVideoJobDto> retry(@PathVariable Long id) {
        return ResponseEntity.ok(videoJobApplicationService.retry(id));
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<Void> delete(@PathVariable Long id) {
        videoJobApplicationService.delete(id);
        return ResponseEntity.noContent().build();
    }
}
