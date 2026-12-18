package mk.ukim.finki.reels.service.domain.impl;

import mk.ukim.finki.reels.model.domain.VideoJob;
import mk.ukim.finki.reels.model.dto.ProgressUpdateDto;
import mk.ukim.finki.reels.model.enums.VideoStatus;
import mk.ukim.finki.reels.model.exception.VideoJobNotFoundException;
import mk.ukim.finki.reels.repository.VideoJobRepository;
import mk.ukim.finki.reels.service.domain.VideoJobService;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
import java.util.List;

@Service
public class VideoJobServiceImpl implements VideoJobService {

    private final VideoJobRepository videoJobRepository;

    public VideoJobServiceImpl(VideoJobRepository videoJobRepository) {
        this.videoJobRepository = videoJobRepository;
    }

    @Override
    public VideoJob create(String originalFilename) {
        return videoJobRepository.save(new VideoJob(originalFilename));
    }

    @Override
    public VideoJob createFromLink(String url, String displayName) {
        VideoJob job = new VideoJob(displayName);
        job.setSourceUrl(url);
        job.setStatus(VideoStatus.DOWNLOADING);
        job.setMessage("Чека за симнување");
        return videoJobRepository.save(job);
    }

    @Override
    public VideoJob findById(Long id) {
        return videoJobRepository.findById(id).orElseThrow(() -> new VideoJobNotFoundException(id));
    }

    @Override
    public List<VideoJob> findAll() {
        return videoJobRepository.findAllByOrderByCreatedAtDesc();
    }

    @Override
    @Transactional
    public VideoJob setInputPath(Long id, String inputPath) {
        VideoJob job = findById(id);
        job.setInputPath(inputPath);
        job.setUpdatedAt(LocalDateTime.now());
        return videoJobRepository.save(job);
    }

    @Override
    @Transactional
    public VideoJob updateStatus(Long id, VideoStatus status, int progress, String message) {
        VideoJob job = findById(id);
        job.setStatus(status);
        job.setProgress(progress);
        job.setMessage(message);
        job.setUpdatedAt(LocalDateTime.now());
        if (status.isTerminal()) {
            job.setFinishedAt(LocalDateTime.now());
        }
        return videoJobRepository.save(job);
    }

    @Override
    @Transactional
    public VideoJob applyProgress(Long id, ProgressUpdateDto update) {
        VideoJob job = findById(id);
        if (job.getStatus().isTerminal()) {
            return job;
        }
        job.setStatus(update.status());
        job.setProgress(update.progress());
        job.setMessage(update.message());
        if (update.selectedModel() != null) job.setSelectedModel(update.selectedModel());
        if (update.speakerCount() != null) job.setSpeakerCount(update.speakerCount());
        if (update.outputPath() != null) job.setOutputPath(update.outputPath());
        if (update.modelStats() != null) job.setModelStats(update.modelStats());
        if (update.transcript() != null) job.setTranscript(update.transcript());
        if (update.title() != null && !update.title().isBlank()) {
            String title = update.title().strip();
            job.setOriginalFilename(title.length() > 255 ? title.substring(0, 255) : title);
        }
        if (update.inputPath() != null) job.setInputPath(update.inputPath());
        job.setUpdatedAt(LocalDateTime.now());
        if (update.status().isTerminal()) {
            job.setFinishedAt(LocalDateTime.now());
        }
        return videoJobRepository.save(job);
    }

    @Override
    @Transactional
    public VideoJob resetForRetry(Long id) {
        VideoJob job = findById(id);
        job.setStatus(VideoStatus.UPLOADED);
        job.setProgress(0);
        job.setMessage(null);
        job.setSelectedModel(null);
        job.setSpeakerCount(null);
        job.setOutputPath(null);
        job.setModelStats(null);
        job.setTranscript(null);
        job.setFinishedAt(null);
        job.setUpdatedAt(LocalDateTime.now());
        return videoJobRepository.save(job);
    }

    @Override
    public void deleteById(Long id) {
        videoJobRepository.deleteById(id);
    }
}
