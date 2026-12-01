package com.sentinelai.backend.history;

import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.JsonNode;

import java.time.Instant;
import java.util.List;
import java.util.Locale;

@Service
@Profile("postgres")
public class AnalysisHistoryService {

    private final AnalysisRecordRepository repository;

    public AnalysisHistoryService(AnalysisRecordRepository repository) {
        this.repository = repository;
    }

    /**
     * Stores only a short result summary. Request text, URLs, transcripts,
     * filenames, and uploaded media are deliberately never persisted here.
     */
    @Transactional
    public void record(JsonNode response) {
        String module = boundedText(response, "module", "unknown");
        String outcome = firstText(response, "classification", "assessment", "UNKNOWN");
        Integer score = firstScore(response, "risk_score", "combined_risk_score", "fake_score", "average_fake_score");
        String riskLevel = firstText(response, "risk_level", "combined_risk_level", riskLevelFor(outcome));

        repository.save(new AnalysisRecord(module, outcome, score, riskLevel, Instant.now()));
    }

    @Transactional(readOnly = true)
    public List<AnalysisHistoryItem> recent() {
        return repository.findTop100ByOrderByCreatedAtDesc().stream()
                .map(AnalysisHistoryItem::from)
                .toList();
    }

    private String firstText(JsonNode response, String primary, String secondary, String fallback) {
        String first = boundedText(response, primary, "");
        return first.isBlank() ? boundedText(response, secondary, fallback) : first;
    }

    private String boundedText(JsonNode response, String field, String fallback) {
        String value = response.path(field).isTextual() ? response.path(field).asText() : fallback;
        String normalized = value.trim().toUpperCase(Locale.ROOT);
        return normalized.length() > 80 ? normalized.substring(0, 80) : normalized;
    }

    private Integer firstScore(JsonNode response, String... fields) {
        for (String field : fields) {
            JsonNode value = response.path(field);
            if (value.isNumber()) {
                return Math.clamp((int) Math.round(value.asDouble()), 0, 100);
            }
        }
        return null;
    }

    private String riskLevelFor(String outcome) {
        return switch (outcome) {
            case "POTENTIALLY_AI_GENERATED", "SUSPICIOUS", "SPAM" -> "HIGH";
            case "LIKELY_AUTHENTIC", "HAM", "LOW_SIGNAL" -> "LOW";
            default -> "MEDIUM";
        };
    }
}
