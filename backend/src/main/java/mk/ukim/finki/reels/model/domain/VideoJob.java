package mk.ukim.finki.reels.model.domain;

import jakarta.persistence.*;
import mk.ukim.finki.reels.model.enums.VideoStatus;

import java.time.LocalDateTime;

@Entity
@Table(name = "video_jobs")
public class VideoJob {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private String originalFilename;

    @Column(length = 2000)
    private String sourceUrl;

    private String inputPath;

    private String outputPath;

    @Enumerated(EnumType.STRING)
    private VideoStatus status;

    private Integer progress;

    @Column(length = 1000)
    private String message;

    private String selectedModel;

    private Integer speakerCount;

    @Column(columnDefinition = "TEXT")
    private String modelStats;

    @Column(columnDefinition = "TEXT")
    private String transcript;

    private LocalDateTime createdAt;

    private LocalDateTime updatedAt;

    private LocalDateTime finishedAt;

    public VideoJob() {
    }

    public VideoJob(String originalFilename) {
        this.originalFilename = originalFilename;
        this.status = VideoStatus.UPLOADED;
        this.progress = 0;
        this.createdAt = LocalDateTime.now();
        this.updatedAt = this.createdAt;
    }

    public Long getId() { return id; }

    public String getOriginalFilename() { return originalFilename; }
    public void setOriginalFilename(String originalFilename) { this.originalFilename = originalFilename; }

    public String getSourceUrl() { return sourceUrl; }
    public void setSourceUrl(String sourceUrl) { this.sourceUrl = sourceUrl; }

    public String getInputPath() { return inputPath; }
    public void setInputPath(String inputPath) { this.inputPath = inputPath; }

    public String getOutputPath() { return outputPath; }
    public void setOutputPath(String outputPath) { this.outputPath = outputPath; }

    public VideoStatus getStatus() { return status; }
    public void setStatus(VideoStatus status) { this.status = status; }

    public Integer getProgress() { return progress; }
    public void setProgress(Integer progress) { this.progress = progress; }

    public String getMessage() { return message; }
    public void setMessage(String message) { this.message = message; }

    public String getSelectedModel() { return selectedModel; }
    public void setSelectedModel(String selectedModel) { this.selectedModel = selectedModel; }

    public Integer getSpeakerCount() { return speakerCount; }
    public void setSpeakerCount(Integer speakerCount) { this.speakerCount = speakerCount; }

    public String getModelStats() { return modelStats; }
    public void setModelStats(String modelStats) { this.modelStats = modelStats; }

    public String getTranscript() { return transcript; }
    public void setTranscript(String transcript) { this.transcript = transcript; }

    public LocalDateTime getCreatedAt() { return createdAt; }

    public LocalDateTime getUpdatedAt() { return updatedAt; }
    public void setUpdatedAt(LocalDateTime updatedAt) { this.updatedAt = updatedAt; }

    public LocalDateTime getFinishedAt() { return finishedAt; }
    public void setFinishedAt(LocalDateTime finishedAt) { this.finishedAt = finishedAt; }
}
