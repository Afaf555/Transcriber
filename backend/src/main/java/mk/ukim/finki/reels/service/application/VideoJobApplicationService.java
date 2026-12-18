package mk.ukim.finki.reels.service.application;

import mk.ukim.finki.reels.model.dto.DisplayVideoJobDto;
import mk.ukim.finki.reels.model.dto.ProgressUpdateDto;
import org.springframework.core.io.Resource;
import org.springframework.web.multipart.MultipartFile;

import java.util.List;

public interface VideoJobApplicationService {

    List<DisplayVideoJobDto> upload(List<MultipartFile> files);

    DisplayVideoJobDto addLink(String url);

    List<DisplayVideoJobDto> findAll();

    DisplayVideoJobDto findById(Long id);

    DisplayVideoJobDto applyProgress(Long id, ProgressUpdateDto update);

    DisplayVideoJobDto retry(Long id);

    Resource loadOutput(Long id);

    String outputFilename(Long id);

    void delete(Long id);
}
