package com.sentinelai.backend.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.StringUtils;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;
import org.springframework.web.multipart.MultipartFile;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.node.JsonNodeFactory;

@Service
public class AiEngineService {

    private static final Logger logger = LoggerFactory.getLogger(AiEngineService.class);

    private final RestClient aiEngineRestClient;
    private final ObjectMapper objectMapper;

    public AiEngineService(RestClient aiEngineRestClient, ObjectMapper objectMapper) {
        this.aiEngineRestClient = aiEngineRestClient;
        this.objectMapper = objectMapper;
    }

    public JsonNode analyzeJson(String endpoint, JsonNode request) {
        return execute(endpoint, () -> aiEngineRestClient.post()
                .uri(endpoint)
                .contentType(MediaType.APPLICATION_JSON)
                .body(request)
                .retrieve()
                .body(JsonNode.class));
    }

    public JsonNode analyzeFile(String endpoint, MultipartFile file) {
        HttpHeaders fileHeaders = new HttpHeaders();
        fileHeaders.setContentDispositionFormData("file", safeFileName(file));
        fileHeaders.setContentType(contentType(file));

        MultiValueMap<String, Object> body = new LinkedMultiValueMap<>();
        body.add("file", new HttpEntity<>(file.getResource(), fileHeaders));

        return execute(endpoint, () -> aiEngineRestClient.post()
                .uri(endpoint)
                .contentType(MediaType.MULTIPART_FORM_DATA)
                .body(body)
                .retrieve()
                .body(JsonNode.class));
    }

    public JsonNode health() {
        return execute("/health", () -> aiEngineRestClient.get()
                .uri("/health")
                .retrieve()
                .body(JsonNode.class));
    }

    private JsonNode execute(String endpoint, AiEngineCall call) {
        try {
            logger.info("Forwarding request to AI engine endpoint {}", endpoint);
            JsonNode response = call.execute();
            if (response == null) {
                throw new AiEngineUnavailableException();
            }
            return response;
        } catch (RestClientResponseException exception) {
            logger.info("AI engine endpoint {} returned HTTP {}", endpoint, exception.getStatusCode().value());
            throw new AiEngineResponseException(exception.getStatusCode(), responseBody(exception));
        } catch (ResourceAccessException exception) {
            logger.warn("AI engine endpoint {} could not be reached", endpoint);
            throw new AiEngineUnavailableException();
        } catch (AiEngineResponseException | AiEngineUnavailableException exception) {
            throw exception;
        } catch (RestClientException exception) {
            logger.warn("AI engine request to {} failed: {}", endpoint, exception.getClass().getSimpleName());
            throw new AiEngineUnavailableException();
        }
    }

    private JsonNode responseBody(RestClientResponseException exception) {
        try {
            return objectMapper.readTree(exception.getResponseBodyAsString());
        } catch (JacksonException ignored) {
            return JsonNodeFactory.instance.objectNode()
                    .put("detail", "The AI engine returned an invalid error response.");
        }
    }

    private MediaType contentType(MultipartFile file) {
        try {
            return StringUtils.hasText(file.getContentType())
                    ? MediaType.parseMediaType(file.getContentType())
                    : MediaType.APPLICATION_OCTET_STREAM;
        } catch (IllegalArgumentException ignored) {
            return MediaType.APPLICATION_OCTET_STREAM;
        }
    }

    private String safeFileName(MultipartFile file) {
        String originalName = StringUtils.cleanPath(file.getOriginalFilename() == null ? "" : file.getOriginalFilename());
        String fileName = StringUtils.getFilename(originalName);
        return StringUtils.hasText(fileName) ? fileName : "upload";
    }

    @FunctionalInterface
    private interface AiEngineCall {
        JsonNode execute();
    }
}
