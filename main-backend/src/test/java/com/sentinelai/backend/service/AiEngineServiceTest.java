package com.sentinelai.backend.service;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestClient;
import tools.jackson.databind.ObjectMapper;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.content;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.method;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withStatus;

class AiEngineServiceTest {

    private final ObjectMapper objectMapper = new ObjectMapper();
    private AiEngineService service;
    private MockRestServiceServer server;

    @BeforeEach
    void setUp() {
        RestClient.Builder builder = RestClient.builder().baseUrl("http://ai-engine.test");
        server = MockRestServiceServer.bindTo(builder).build();
        service = new AiEngineService(builder.build(), objectMapper);
    }

    @Test
    void forwardsJsonAndKeepsTheAiEngineResponse() throws Exception {
        server.expect(requestTo("http://ai-engine.test/analyze/text"))
                .andExpect(method(org.springframework.http.HttpMethod.POST))
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                .andExpect(content().json("{\"text\":\"Urgent: share your OTP now.\"}"))
                .andRespond(withStatus(HttpStatus.OK)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body("{\"module\":\"text_analysis\",\"risk_score\":91}"));

        var response = service.analyzeJson(
                "/analyze/text",
                objectMapper.readTree("{\"text\":\"Urgent: share your OTP now.\"}")
        );

        assertEquals("text_analysis", response.get("module").asString());
        assertEquals(91, response.get("risk_score").asInt());
        server.verify();
    }

    @Test
    void relaysAiEngineValidationFailuresWithoutChangingTheBody() {
        server.expect(requestTo("http://ai-engine.test/analyze/url"))
                .andExpect(method(org.springframework.http.HttpMethod.POST))
                .andRespond(withStatus(HttpStatus.UNPROCESSABLE_CONTENT)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body("{\"detail\":\"Invalid URL: a hostname is required\"}"));

        AiEngineResponseException exception = assertThrows(
                AiEngineResponseException.class,
                () -> service.analyzeJson("/analyze/url", objectMapper.createObjectNode().put("url", "not a url"))
        );

        assertEquals(422, exception.getStatusCode().value());
        assertEquals("Invalid URL: a hostname is required", exception.getResponseBody().get("detail").asString());
        server.verify();
    }

    @Test
    void forwardsUploadsUnderTheFilePartName() {
        server.expect(requestTo("http://ai-engine.test/analyze/image"))
                .andExpect(method(org.springframework.http.HttpMethod.POST))
                .andExpect(content().contentTypeCompatibleWith(MediaType.MULTIPART_FORM_DATA))
                .andExpect(content().string(org.hamcrest.Matchers.containsString("name=\"file\"")))
                .andExpect(content().string(org.hamcrest.Matchers.containsString("filename=\"message.png\"")))
                .andRespond(withStatus(HttpStatus.OK)
                        .contentType(MediaType.APPLICATION_JSON)
                        .body("{\"module\":\"image_analysis\"}"));

        var response = service.analyzeFile(
                "/analyze/image",
                new MockMultipartFile("file", "message.png", "image/png", "image content".getBytes())
        );

        assertEquals("image_analysis", response.get("module").asString());
        server.verify();
    }
}
