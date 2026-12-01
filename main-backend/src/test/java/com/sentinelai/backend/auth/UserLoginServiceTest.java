package com.sentinelai.backend.auth;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;

import java.time.Instant;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class UserLoginServiceTest {

    private UserAccountRepository repository;
    private PasswordEncoder passwordEncoder;
    private UserLoginService service;

    @BeforeEach
    void setUp() {
        repository = mock(UserAccountRepository.class);
        passwordEncoder = new BCryptPasswordEncoder(4);
        service = new UserLoginService(repository, passwordEncoder);
    }

    @Test
    void normalizesEmailAndReturnsOnlyTheSafeAccountProfile() {
        String password = "SecurePassword9";
        UserAccount account = new UserAccount(
                "Security Analyst",
                "analyst@example.com",
                passwordEncoder.encode(password),
                Instant.now()
        );
        when(repository.findByEmail("analyst@example.com")).thenReturn(java.util.Optional.of(account));

        RegistrationResponse response = service.login(new LoginRequest(
                " ANALYST@Example.COM ",
                password
        ));

        verify(repository).findByEmail("analyst@example.com");
        assertEquals("Security Analyst", response.fullName());
        assertEquals("analyst@example.com", response.email());
    }

    @Test
    void rejectsUnknownAccountsAndIncorrectPasswordsWithTheSameException() {
        when(repository.findByEmail("unknown@example.com")).thenReturn(java.util.Optional.empty());

        assertThrows(InvalidLoginException.class, () -> service.login(new LoginRequest(
                "unknown@example.com",
                "SecurePassword9"
        )));

        UserAccount account = new UserAccount(
                "Security Analyst",
                "analyst@example.com",
                passwordEncoder.encode("SecurePassword9"),
                Instant.now()
        );
        when(repository.findByEmail("analyst@example.com")).thenReturn(java.util.Optional.of(account));

        assertThrows(InvalidLoginException.class, () -> service.login(new LoginRequest(
                "analyst@example.com",
                "IncorrectPassword9"
        )));
    }

    @Test
    void redactsPasswordsFromRequestLogging() {
        assertEquals(
                "LoginRequest[password=REDACTED]",
                new LoginRequest("analyst@example.com", "SecurePassword9").toString()
        );
    }
}
