package com.sentinelai.backend.api;

import com.sentinelai.backend.auth.EmailAlreadyRegisteredException;
import com.sentinelai.backend.auth.RegistrationValidationException;
import com.sentinelai.backend.service.AiEngineResponseException;
import com.sentinelai.backend.service.AiEngineUnavailableException;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.transaction.TransactionException;
import org.springframework.validation.FieldError;
import org.springframework.web.HttpMediaTypeNotSupportedException;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.multipart.MaxUploadSizeExceededException;
import org.springframework.web.multipart.MultipartException;
import org.springframework.web.multipart.support.MissingServletRequestPartException;

import java.util.LinkedHashMap;
import java.util.Map;

import tools.jackson.databind.JsonNode;

@RestControllerAdvice
public class ApiExceptionHandler {

    @ExceptionHandler(RegistrationValidationException.class)
    public ResponseEntity<Map<String, Object>> invalidRegistration(RegistrationValidationException exception) {
        return ResponseEntity.badRequest()
                .body(Map.of(
                        "error", "Validation failed",
                        "message", "Check the highlighted registration fields.",
                        "fields", exception.getFieldErrors()
                ));
    }

    @ExceptionHandler(EmailAlreadyRegisteredException.class)
    public ResponseEntity<Map<String, String>> duplicateEmail() {
        return ResponseEntity.status(HttpStatus.CONFLICT)
                .body(Map.of(
                        "error", "Registration unavailable",
                        "message", "An account with this email already exists."
                ));
    }

    @ExceptionHandler({DataAccessException.class, TransactionException.class})
    public ResponseEntity<Map<String, String>> databaseUnavailable() {
        return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                .body(Map.of(
                        "error", "Account data unavailable",
                        "message", "The account database is unavailable. Verify PostgreSQL is running and try again."
                ));
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<Map<String, Object>> invalidRequestFields(MethodArgumentNotValidException exception) {
        Map<String, String> fieldErrors = new LinkedHashMap<>();
        exception.getBindingResult().getAllErrors().forEach(error -> {
            if (error instanceof FieldError fieldError) {
                fieldErrors.putIfAbsent(fieldError.getField(), fieldError.getDefaultMessage());
            }
        });

        return ResponseEntity.badRequest()
                .body(Map.of(
                        "error", "Validation failed",
                        "message", "Check the submitted fields and try again.",
                        "fields", fieldErrors
                ));
    }

    @ExceptionHandler(InvalidUploadException.class)
    public ResponseEntity<Map<String, String>> invalidUpload(InvalidUploadException exception) {
        return ResponseEntity.status(exception.getStatus())
                .body(Map.of("error", "Upload rejected", "message", exception.getMessage()));
    }

    @ExceptionHandler(AiEngineResponseException.class)
    public ResponseEntity<JsonNode> aiEngineResponse(AiEngineResponseException exception) {
        return ResponseEntity.status(exception.getStatusCode()).body(exception.getResponseBody());
    }

    @ExceptionHandler(AiEngineUnavailableException.class)
    public ResponseEntity<Map<String, String>> aiEngineUnavailable() {
        return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                .body(Map.of(
                        "error", "AI engine unavailable",
                        "message", "The AI engine could not be reached. Start it and try again."
                ));
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<Map<String, String>> invalidJson() {
        return ResponseEntity.badRequest()
                .body(Map.of("error", "Invalid request", "message", "Request body must contain valid JSON."));
    }

    @ExceptionHandler(MultipartException.class)
    public ResponseEntity<Map<String, String>> invalidUpload() {
        return ResponseEntity.status(HttpStatus.CONTENT_TOO_LARGE)
                .body(Map.of("error", "Upload rejected", "message", "The upload is invalid or exceeds the 100 MB request limit."));
    }

    @ExceptionHandler(MaxUploadSizeExceededException.class)
    public ResponseEntity<Map<String, String>> uploadTooLarge() {
        return ResponseEntity.status(HttpStatus.PAYLOAD_TOO_LARGE)
                .body(Map.of("error", "Upload rejected", "message", "The upload exceeds the 100 MB request limit."));
    }

    @ExceptionHandler(MissingServletRequestPartException.class)
    public ResponseEntity<Map<String, String>> missingUpload() {
        return ResponseEntity.badRequest()
                .body(Map.of("error", "Invalid request", "message", "Provide the upload in a multipart field named file."));
    }

    @ExceptionHandler(HttpMediaTypeNotSupportedException.class)
    public ResponseEntity<Map<String, String>> unsupportedContentType() {
        return ResponseEntity.status(HttpStatus.UNSUPPORTED_MEDIA_TYPE)
                .body(Map.of("error", "Unsupported media type", "message", "Use JSON for text, URL, multimodal, and behavior analysis; use multipart form-data for media uploads."));
    }

    @ExceptionHandler(Exception.class)
    public ResponseEntity<Map<String, String>> unexpectedError() {
        return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR)
                .body(Map.of(
                        "error", "Request could not be completed",
                        "message", "An unexpected server error occurred. Please try again."
                ));
    }
}
