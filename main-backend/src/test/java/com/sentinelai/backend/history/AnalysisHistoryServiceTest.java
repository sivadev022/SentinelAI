package com.sentinelai.backend.history;

import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import tools.jackson.databind.ObjectMapper;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

class AnalysisHistoryServiceTest {

    @Test
    void storesOnlyNormalisedResultSummaryFields() throws Exception {
        AnalysisRecordRepository repository = mock(AnalysisRecordRepository.class);
        AnalysisHistoryService service = new AnalysisHistoryService(repository);
        ObjectMapper objectMapper = new ObjectMapper();

        service.record(objectMapper.readTree("""
                {
                  "module": "text_analysis",
                  "classification": "spam",
                  "risk_score": 91,
                  "risk_level": "high",
                  "text": "this sensitive request content must not be stored"
                }
                """));

        ArgumentCaptor<AnalysisRecord> captured = ArgumentCaptor.forClass(AnalysisRecord.class);
        verify(repository).save(captured.capture());
        AnalysisRecord record = captured.getValue();
        assertEquals("TEXT_ANALYSIS", record.getModule());
        assertEquals("SPAM", record.getOutcome());
        assertEquals(91, record.getRiskScore());
        assertEquals("HIGH", record.getRiskLevel());
    }
}
