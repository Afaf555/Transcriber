package mk.ukim.finki.reels.service.domain;

import mk.ukim.finki.reels.model.domain.VideoJob;
import mk.ukim.finki.reels.model.dto.ProgressUpdateDto;
import mk.ukim.finki.reels.model.enums.VideoStatus;

import java.util.List;

public interface VideoJobService {

    VideoJob create(String originalFilename);

    VideoJob createFromLink(String url, String displayName);

    VideoJob findById(Long id);

    List<VideoJob> findAll();

    VideoJob setInputPath(Long id, String inputPath);

    VideoJob updateStatus(Long id, VideoStatus status, int progress, String message);

    VideoJob applyProgress(Long id, ProgressUpdateDto update);

    VideoJob resetForRetry(Long id);

    void deleteById(Long id);
}
