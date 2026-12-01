package com.sentinelai.backend;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

@RestController
public class HealthController {

    @GetMapping("/")
    public Map<String, String> root() {
        return Map.of(
                "application", "SentinelAI",
                "status", "UP",
                "service", "Spring Boot API"
        );
    }

    @GetMapping({"/health", "/api/health"})
    public Map<String, String> health() {
        return Map.of(
                "project", "SentinelAI",
                "status", "UP",
                "backend", "Spring Boot"
        );
    }
}
