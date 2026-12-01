package com.sentinelai.backend.history;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Index;
import jakarta.persistence.Table;

import java.time.Instant;

@Entity
@Table(name = "analysis_history", indexes = @Index(name = "analysis_history_created_at_idx", columnList = "created_at"))
public class AnalysisRecord {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false, length = 80)
    private String module;

    @Column(nullable = false, length = 80)
    private String outcome;

    @Column(name = "risk_score")
    private Integer riskScore;

    @Column(name = "risk_level", length = 16)
    private String riskLevel;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    protected AnalysisRecord() {
    }

    AnalysisRecord(String module, String outcome, Integer riskScore, String riskLevel, Instant createdAt) {
        this.module = module;
        this.outcome = outcome;
        this.riskScore = riskScore;
        this.riskLevel = riskLevel;
        this.createdAt = createdAt;
    }

    public Long getId() {
        return id;
    }

    public String getModule() {
        return module;
    }

    public String getOutcome() {
        return outcome;
    }

    public Integer getRiskScore() {
        return riskScore;
    }

    public String getRiskLevel() {
        return riskLevel;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }
}
