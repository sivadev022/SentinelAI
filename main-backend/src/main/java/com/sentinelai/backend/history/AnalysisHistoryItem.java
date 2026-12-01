package com.sentinelai.backend.history;

import java.time.Instant;

public record AnalysisHistoryItem(
        long id,
        String module,
        String outcome,
        Integer riskScore,
        String riskLevel,
        Instant createdAt
) {
    static AnalysisHistoryItem from(AnalysisRecord record) {
        return new AnalysisHistoryItem(
                record.getId(),
                record.getModule(),
                record.getOutcome(),
                record.getRiskScore(),
                record.getRiskLevel(),
                record.getCreatedAt()
        );
    }
}
