package mk.ukim.finki.reels.service.application.impl;

import mk.ukim.finki.reels.integration.worker.WorkerClient;
import mk.ukim.finki.reels.model.domain.VideoJob;
import mk.ukim.finki.reels.model.dto.DisplayVideoJobDto;
import mk.ukim.finki.reels.model.dto.ProgressUpdateDto;
import mk.ukim.finki.reels.model.enums.VideoStatus;
import mk.ukim.finki.reels.model.exception.InvalidVideoException;
import mk.ukim.finki.reels.service.application.VideoJobApplicationService;
import mk.ukim.finki.reels.service.domain.VideoJobService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Set;

@Service
public class VideoJobApplicationServiceImpl implements VideoJobApplicationService {

    private static final Logger log = LoggerFactory.getLogger(VideoJobApplicationServiceImpl.class);
    private static final Set<String> ALLOWED_EXTENSIONS = Set.of(".mp4", ".mov", ".m4v", ".webm", ".mkv");

    private final VideoJobService videoJobService;
    private final WorkerClient workerClient;
    private final Path uploadDir;

    public VideoJobApplicationServiceImpl(VideoJobService videoJobService,
                                          WorkerClient workerClient,
                                          @Value("${app.storage.dir}") String storageDir) throws IOException {
        this.videoJobService = videoJobService;
        this.workerClient = workerClient;
        this.uploadDir = Path.of(storageDir, "uploads").toAbsolutePath();
        Files.createDirectories(uploadDir);
    }

    @Override
    public List<DisplayVideoJobDto> upload(List<MultipartFile> files) {
        if (files == null || files.isEmpty()) {
            throw new InvalidVideoException("No files were sent");
        }
        files.forEach(this::validate);

        List<DisplayVideoJobDto> created = new ArrayList<>();
        for (MultipartFile file : files) {
            VideoJob job = videoJobService.create(file.getOriginalFilename());
            Path target = uploadDir.resolve(job.getId() + extension(file.getOriginalFilename()));
            try (InputStream in = file.getInputStream()) {
                Files.copy(in, target, StandardCopyOption.REPLACE_EXISTING);
            } catch (IOException e) {
                videoJobService.updateStatus(job.getId(), VideoStatus.FAILED, 100, "Could not save file: " + e.getMessage());
                created.add(DisplayVideoJobDto.from(videoJobService.findById(job.getId())));
                continue;
            }
            videoJobService.setInputPath(job.getId(), target.toString());
            created.add(DisplayVideoJobDto.from(dispatch(job.getId())));
        }
        return created;
    }

    private VideoJob dispatch(Long id) {
        VideoJob job = videoJobService.updateStatus(id, VideoStatus.QUEUED, 0, "Чека во редица");
        try {
            workerClient.submit(id, job.getInputPath());
            return job;
        } catch (Exception e) {
            log.error("Worker unreachable for video {}", id, e);
            return videoJobService.updateStatus(id, VideoStatus.FAILED, 100, "Worker unreachable: " + e.getMessage());
        }
    }

    private void validate(MultipartFile file) {
        if (file.isEmpty()) {
            throw new InvalidVideoException("File %s is empty".formatted(file.getOriginalFilename()));
        }
        if (!ALLOWED_EXTENSIONS.contains(extension(file.getOriginalFilename()))) {
            throw new InvalidVideoException("Unsupported file type: %s (allowed: %s)"
                    .formatted(file.getOriginalFilename(), ALLOWED_EXTENSIONS));
        }
    }

    private static String extension(String filename) {
        if (filename == null || !filename.contains(".")) return "";
        return filename.substring(filename.lastIndexOf('.')).toLowerCase(Locale.ROOT);
    }

    @Override
    public List<DisplayVideoJobDto> findAll() {
        return DisplayVideoJobDto.from(videoJobService.findAll());
    }

    @Override
    public DisplayVideoJobDto findById(Long id) {
        return DisplayVideoJobDto.from(videoJobService.findById(id));
    }

    @Override
    public DisplayVideoJobDto applyProgress(Long id, ProgressUpdateDto update) {
        return DisplayVideoJobDto.from(videoJobService.applyProgress(id, update));
    }

    @Override
    public DisplayVideoJobDto retry(Long id) {
        VideoJob job = videoJobService.findById(id);
        if (job.getStatus() != VideoStatus.FAILED) {
            throw new InvalidVideoException("Only failed videos can be retried");
        }
        videoJobService.resetForRetry(id);
        return DisplayVideoJobDto.from(dispatch(id));
    }

    @Override
    public Resource loadOutput(Long id) {
        VideoJob job = videoJobService.findById(id);
        if (job.getStatus() != VideoStatus.FINISHED || job.getOutputPath() == null) {
            throw new InvalidVideoException("Video %d is not finished yet".formatted(id));
        }
        Resource resource = new FileSystemResource(job.getOutputPath());
        if (!resource.exists()) {
            throw new InvalidVideoException("Output file for video %d is missing".formatted(id));
        }
        return resource;
    }

    @Override
    public String outputFilename(Long id) {
        String name = videoJobService.findById(id).getOriginalFilename();
        String base = name != null && name.contains(".") ? name.substring(0, name.lastIndexOf('.')) : "video";
        return base + "_titlovi.mp4";
    }

    @Override
    public void delete(Long id) {
        VideoJob job = videoJobService.findById(id);
        if (!job.getStatus().isTerminal()) {
            throw new InvalidVideoException("Video %d is still processing".formatted(id));
        }
        deleteQuietly(job.getInputPath());
        deleteQuietly(job.getOutputPath());
        videoJobService.deleteById(id);
    }

    private void deleteQuietly(String path) {
        if (path == null) return;
        try {
            Files.deleteIfExists(Path.of(path));
        } catch (IOException e) {
            log.warn("Could not delete {}", path, e);
        }
    }
}
