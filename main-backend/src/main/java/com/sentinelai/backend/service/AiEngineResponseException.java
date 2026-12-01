package com.sentinelai.backend.service;

import org.springframework.http.HttpStatusCode;
import tools.jackson.databind.JsonNode;

public class AiEngineResponseException extends RuntimeException {

    private final HttpStatusCode statusCode;
    private final JsonNode responseBody;

    public AiEngineResponseException(HttpStatusCode statusCode, JsonNode responseBody) {
        this.statusCode = statusCode;
        this.responseBody = responseBody;
    }

    public HttpStatusCode getStatusCode() {
        return statusCode;
    }

    public JsonNode getResponseBody() {
        return responseBody;
    }
}
