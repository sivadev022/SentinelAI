package com.sentinelai.backend.auth;

import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;
import java.util.Optional;

@RestController
@RequestMapping("/api/auth")
public class UserRegistrationController {

    private final Optional<UserRegistrationService> registrationService;
    private final Optional<UserLoginService> loginService;

    public UserRegistrationController(
            Optional<UserRegistrationService> registrationService,
            Optional<UserLoginService> loginService
    ) {
        this.registrationService = registrationService;
        this.loginService = loginService;
    }


    @PostMapping(value = "/login", consumes = MediaType.APPLICATION_JSON_VALUE, produces = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<?> login(@Valid @RequestBody LoginRequest request) {
        if (loginService.isEmpty()) {
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                    .body(Map.of(
                            "error", "Login unavailable",
                            "message", "Login requires the PostgreSQL profile to be configured."
                    ));
        }

        try {
            RegistrationResponse response = loginService.get().login(request);
            return ResponseEntity.ok(response);
        } catch (InvalidLoginException exception) {
            return ResponseEntity.status(HttpStatus.UNAUTHORIZED)
                    .body(Map.of(
                            "error", "Invalid credentials",
                            "message", "Invalid email or password."
                    ));
        }
    }

    @PostMapping(value = "/register", consumes = MediaType.APPLICATION_JSON_VALUE, produces = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<?> register(@Valid @RequestBody RegistrationRequest request) {
        if (registrationService.isEmpty()) {
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                    .body(Map.of(
                            "error", "Registration unavailable",
                            "message", "Registration requires the PostgreSQL profile to be configured."
                    ));
        }

        RegistrationResponse response = registrationService.get().register(request);
        return ResponseEntity.status(HttpStatus.CREATED).body(response);
    }
}
