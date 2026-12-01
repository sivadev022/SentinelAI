package com.sentinelai.backend.auth;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class UserRegistrationServiceTest {

    private UserAccountRepository repository;
    private PasswordEncoder passwordEncoder;
    private UserRegistrationService service;

    @BeforeEach
    void setUp() {
        repository = mock(UserAccountRepository.class);
        passwordEncoder = new BCryptPasswordEncoder(4);
        service = new UserRegistrationService(repository, passwordEncoder);
    }

    @Test
    void normalizesAccountDetailsAndStoresOnlyABcryptHash() {
        String rawPassword = "SecurePassword9";
        when(repository.existsByEmail("analyst@example.com")).thenReturn(false);
        when(repository.saveAndFlush(any(UserAccount.class)))
                .thenAnswer(invocation -> invocation.getArgument(0));

        RegistrationResponse response = service.register(new RegistrationRequest(
                "  Security   Analyst  ",
                " ANALYST@Example.COM ",
                rawPassword
        ));

        ArgumentCaptor<UserAccount> accountCaptor = ArgumentCaptor.forClass(UserAccount.class);
        verify(repository).saveAndFlush(accountCaptor.capture());
        UserAccount saved = accountCaptor.getValue();

        assertEquals("Security Analyst", saved.getFullName());
        assertEquals("analyst@example.com", saved.getEmail());
        assertTrue(passwordEncoder.matches(rawPassword, saved.getPasswordHash()));
        assertFalse(rawPassword.equals(saved.getPasswordHash()));
        assertEquals("Security Analyst", response.fullName());
        assertEquals("analyst@example.com", response.email());
    }

    @Test
    void rejectsDuplicateEmailBeforeSaving() {
        when(repository.existsByEmail("analyst@example.com")).thenReturn(true);

        assertThrows(EmailAlreadyRegisteredException.class, () -> service.register(new RegistrationRequest(
                "Security Analyst",
                "analyst@example.com",
                "SecurePassword9"
        )));

        verify(repository, never()).saveAndFlush(any(UserAccount.class));
    }

    @Test
    void rejectsPasswordsThatDoNotMeetTheServerSidePolicy() {
        assertThrows(RegistrationValidationException.class, () -> service.register(new RegistrationRequest(
                "Security Analyst",
                "analyst@example.com",
                "lowercaseonly"
        )));

        verify(repository, never()).existsByEmail(eq("analyst@example.com"));
        verify(repository, never()).saveAndFlush(any(UserAccount.class));
    }
}
