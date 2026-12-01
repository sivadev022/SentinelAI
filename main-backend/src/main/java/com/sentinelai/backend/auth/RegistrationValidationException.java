package com.sentinelai.backend.auth;

import java.util.Map;

public class RegistrationValidationException extends RuntimeException {

    private final Map<String, String> fieldErrors;

    RegistrationValidationException(Map<String, String> fieldErrors) {
        super("Registration details are invalid.");
        this.fieldErrors = Map.copyOf(fieldErrors);
    }

    public Map<String, String> getFieldErrors() {
        return fieldErrors;
    }
}
