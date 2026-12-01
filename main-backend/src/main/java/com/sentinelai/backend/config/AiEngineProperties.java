package com.sentinelai.backend.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.time.Duration;

@ConfigurationProperties(prefix = "sentinel.ai-engine")
public record AiEngineProperties(
        String baseUrl,
        Duration connectTimeout,
        Duration readTimeout
) {
}
