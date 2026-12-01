package com.sentinelai.backend.auth;

import org.springframework.context.annotation.Profile;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;

@Service
@Profile("postgres")
public class UserRegistrationService {

    private final UserAccountRepository repository;
    private final PasswordEncoder passwordEncoder;

    public UserRegistrationService(UserAccountRepository repository, PasswordEncoder passwordEncoder) {
        this.repository = repository;
        this.passwordEncoder = passwordEncoder;
    }

    @Transactional
    public RegistrationResponse register(RegistrationRequest request) {
        String fullName = normalizeName(request.fullName());
        String email = normalizeEmail(request.email());
        validateNormalizedDetails(fullName, email, request.password());

        if (repository.existsByEmail(email)) {
            throw new EmailAlreadyRegisteredException();
        }

        UserAccount account = new UserAccount(
                fullName,
                email,
                passwordEncoder.encode(request.password()),
                Instant.now()
        );

        try {
            return RegistrationResponse.from(repository.saveAndFlush(account));
        } catch (DataIntegrityViolationException exception) {
            // The unique constraint remains the final protection against concurrent registrations.
            throw new EmailAlreadyRegisteredException();
        }
    }

    private String normalizeName(String value) {
        return value == null ? "" : value.trim().replaceAll("\\s+", " ");
    }

    private String normalizeEmail(String value) {
        return value == null ? "" : value.trim().toLowerCase(Locale.ROOT);
    }

    private void validateNormalizedDetails(String fullName, String email, String password) {
        Map<String, String> errors = new LinkedHashMap<>();

        if (fullName.length() < 2) {
            errors.put("fullName", "Enter your full name.");
        }
        if (fullName.length() > 120) {
            errors.put("fullName", "Full name must be 120 characters or fewer.");
        }
        if (email.isBlank()) {
            errors.put("email", "Email is required.");
        }
        validatePassword(password, errors);

        if (!errors.isEmpty()) {
            throw new RegistrationValidationException(errors);
        }
    }

    private void validatePassword(String password, Map<String, String> errors) {
        if (password == null || password.length() < 12) {
            errors.put("password", "Password must contain at least 12 characters.");
            return;
        }
        if (password.getBytes(StandardCharsets.UTF_8).length > 72) {
            errors.put("password", "Password must be 72 UTF-8 bytes or fewer.");
            return;
        }
        if (!password.chars().anyMatch(Character::isUpperCase)
                || !password.chars().anyMatch(Character::isLowerCase)
                || !password.chars().anyMatch(Character::isDigit)) {
            errors.put("password", "Password must include uppercase, lowercase, and numeric characters.");
        }
    }
}
