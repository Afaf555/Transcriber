package mk.ukim.finki.reels.integration.worker;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.net.http.HttpClient;
import java.util.Map;

@Component
public class WorkerClient {

    private final RestClient restClient;

    public WorkerClient(@Value("${app.worker.url}") String workerUrl) {
        HttpClient httpClient = HttpClient.newBuilder()
                .version(HttpClient.Version.HTTP_1_1)
                .build();
        this.restClient = RestClient.builder()
                .baseUrl(workerUrl)
                .requestFactory(new JdkClientHttpRequestFactory(httpClient))
                .build();
    }

    public void submit(Long videoId, String inputPath) {
        restClient.post()
                .uri("/jobs")
                .contentType(MediaType.APPLICATION_JSON)
                .body(Map.of("videoId", videoId, "inputPath", inputPath))
                .retrieve()
                .toBodilessEntity();
    }

    /** The worker downloads the video in the background and then processes it. */
    public void download(Long videoId, String url, String outputPath) {
        restClient.post()
                .uri("/downloads")
                .contentType(MediaType.APPLICATION_JSON)
                .body(Map.of("videoId", videoId, "url", url, "outputPath", outputPath))
                .retrieve()
                .toBodilessEntity();
    }
}