package com.sentinelai.backend.service;

public class AiEngineUnavailableException extends RuntimeException {

    public AiEngineUnavailableException() {
        super("The AI engine is unavailable.");
    }
}
