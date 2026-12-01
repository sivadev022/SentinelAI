package com.sentinelai.backend.auth;

import java.time.Instant;

public record RegistrationResponse(Long id, String fullName, String email, Instant createdAt) {

    static RegistrationResponse from(UserAccount account) {
        return new RegistrationResponse(
                account.getId(),
                account.getFullName(),
                account.getEmail(),
                account.getCreatedAt()
        );
    }
}
