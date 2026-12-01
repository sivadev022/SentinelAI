package com.sentinelai.backend.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.util.List;

@ConfigurationProperties(prefix = "sentinel.cors")
public record CorsProperties(List<String> allowedOrigins) {
}
