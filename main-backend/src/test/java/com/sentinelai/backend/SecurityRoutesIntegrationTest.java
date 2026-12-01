package com.sentinelai.backend;

import com.sentinelai.backend.service.AiEngineService;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Import;
import org.springframework.context.annotation.Primary;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.test.context.ActiveProfiles;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.JsonNodeFactory;

import static org.hamcrest.Matchers.containsString;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.options;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("no-database")
@Import(SecurityRoutesIntegrationTest.AiEngineTestConfiguration.class)
class SecurityRoutesIntegrationTest {

    @Autowired
    private MockMvc mockMvc;

    @Test
    void permitsUnauthenticatedRootAndHealthChecks() throws Exception {
        mockMvc.perform(get("/"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.application").value("SentinelAI"))
                .andExpect(jsonPath("$.status").value("UP"));

        mockMvc.perform(get("/health"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.backend").value("Spring Boot"));

        mockMvc.perform(get("/api/health"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.backend").value("Spring Boot"));
    }

    @Test
    void permitsAnalysisRequestsAndViteCorsPreflight() throws Exception {
        mockMvc.perform(post("/api/analyze/text")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"text\":\"Please verify your account.\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.module").value("text_analysis"));

        mockMvc.perform(options("/api/analyze/text")
                        .header("Origin", "http://localhost:5173")
                        .header("Access-Control-Request-Method", "POST")
                        .header("Access-Control-Request-Headers", "content-type"))
                .andExpect(status().isOk())
                .andExpect(header().string("Access-Control-Allow-Origin", "http://localhost:5173"))
                .andExpect(header().string("Access-Control-Allow-Methods", containsString("POST")));
    }

    @Test
    void returnsASafeRegistrationConfigurationErrorWhenPersistenceIsDisabled() throws Exception {
        mockMvc.perform(post("/api/auth/register")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {
                                  "fullName": "Security Analyst",
                                  "email": "analyst@example.com",
                                  "password": "SecurePassword9"
                                }
                                """))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.error").value("Registration unavailable"));
    }

    @Test
    void returnsASafeLoginConfigurationErrorWhenPersistenceIsDisabled() throws Exception {
        mockMvc.perform(post("/api/auth/login")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {
                                  "email": "analyst@example.com",
                                  "password": "SecurePassword9"
                                }
                                """))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.error").value("Login unavailable"));
    }

    @TestConfiguration(proxyBeanMethods = false)
    static class AiEngineTestConfiguration {

        @Bean
        @Primary
        AiEngineService aiEngineService() {
            AiEngineService service = mock(AiEngineService.class);
            JsonNode textResponse = JsonNodeFactory.instance.objectNode()
                    .put("module", "text_analysis")
                    .put("classification", "HAM")
                    .put("risk_score", 12)
                    .put("risk_level", "LOW");
            when(service.analyzeJson(eq("/analyze/text"), any(JsonNode.class))).thenReturn(textResponse);
            return service;
        }
    }
}
