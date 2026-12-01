package com.sentinelai.backend.api;

import com.sentinelai.backend.history.AnalysisHistoryService;
import com.sentinelai.backend.service.AiEngineService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestPart;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;
import tools.jackson.databind.JsonNode;

import java.util.Optional;

@RestController
@RequestMapping("/api")
public class AiEngineProxyController {

    private static final Logger logger = LoggerFactory.getLogger(AiEngineProxyController.class);

    private final AiEngineService aiEngineService;
    private final FileUploadValidator fileUploadValidator;
    private final Optional<AnalysisHistoryService> analysisHistoryService;

    public AiEngineProxyController(
            AiEngineService aiEngineService,
            FileUploadValidator fileUploadValidator,
            Optional<AnalysisHistoryService> analysisHistoryService
    ) {
        this.aiEngineService = aiEngineService;
        this.fileUploadValidator = fileUploadValidator;
        this.analysisHistoryService = analysisHistoryService;
    }

    @PostMapping(value = "/analyze/text", consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<JsonNode> analyzeText(@RequestBody JsonNode request) {
        return analyzeJson("/analyze/text", request);
    }

    @PostMapping(value = "/analyze/url", consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<JsonNode> analyzeUrl(@RequestBody JsonNode request) {
        return analyzeJson("/analyze/url", request);
    }

    @PostMapping(value = "/analyze/multimodal", consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<JsonNode> analyzeMultimodal(@RequestBody JsonNode request) {
        return analyzeJson("/analyze/multimodal", request);
    }

    @PostMapping(value = "/analyze/behavior", consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<JsonNode> analyzeBehavior(@RequestBody JsonNode request) {
        return analyzeJson("/analyze/behavior", request);
    }

    @PostMapping(value = "/analyze/image", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<JsonNode> analyzeImage(@RequestPart("file") MultipartFile file) {
        return analyzeFile("/analyze/image", file, FileUploadValidator.UploadType.IMAGE);
    }

    @PostMapping(value = "/analyze/audio", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<JsonNode> analyzeAudio(@RequestPart("file") MultipartFile file) {
        return analyzeFile("/analyze/audio", file, FileUploadValidator.UploadType.AUDIO);
    }

    @PostMapping(value = "/analyze/video", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<JsonNode> analyzeVideo(@RequestPart("file") MultipartFile file) {
        return analyzeFile("/analyze/video", file, FileUploadValidator.UploadType.VIDEO);
    }

    @PostMapping(value = "/analyze/deepfake/image", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<JsonNode> analyzeDeepfakeImage(@RequestPart("file") MultipartFile file) {
        return analyzeFile("/analyze/deepfake/image", file, FileUploadValidator.UploadType.IMAGE);
    }

    @PostMapping(value = "/analyze/deepfake/video", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<JsonNode> analyzeDeepfakeVideo(@RequestPart("file") MultipartFile file) {
        return analyzeFile("/analyze/deepfake/video", file, FileUploadValidator.UploadType.VIDEO);
    }

    @GetMapping("/health/ai-engine")
    public ResponseEntity<JsonNode> aiEngineHealth() {
        return ResponseEntity.ok(aiEngineService.health());
    }

    private ResponseEntity<JsonNode> analyzeJson(String endpoint, JsonNode request) {
        JsonNode response = aiEngineService.analyzeJson(endpoint, request);
        saveHistory(response);
        return ResponseEntity.ok(response);
    }

    private ResponseEntity<JsonNode> analyzeFile(
            String endpoint,
            MultipartFile file,
            FileUploadValidator.UploadType uploadType
    ) {
        fileUploadValidator.validate(file, uploadType);
        JsonNode response = aiEngineService.analyzeFile(endpoint, file);
        saveHistory(response);
        return ResponseEntity.ok(response);
    }

    private void saveHistory(JsonNode response) {
        analysisHistoryService.ifPresent(service -> {
            try {
                service.record(response);
            } catch (RuntimeException exception) {
                // An analysis response is still useful if the optional history database is down.
                logger.warn("Analysis completed, but its non-sensitive history summary could not be saved");
            }
        });
    }
}
