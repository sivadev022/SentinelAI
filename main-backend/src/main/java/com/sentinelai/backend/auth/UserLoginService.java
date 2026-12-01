package com.sentinelai.backend.auth;

import org.springframework.context.annotation.Profile;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Locale;

@Service
@Profile("postgres")
public class UserLoginService {

    private final UserAccountRepository repository;
    private final PasswordEncoder passwordEncoder;

    public UserLoginService(
            UserAccountRepository repository,
            PasswordEncoder passwordEncoder
    ) {
        this.repository = repository;
        this.passwordEncoder = passwordEncoder;
    }

    @Transactional(readOnly = true)
    public RegistrationResponse login(LoginRequest request) {
        String email = request.email() == null
                ? ""
                : request.email().trim().toLowerCase(Locale.ROOT);

        UserAccount account = repository.findByEmail(email)
                .orElseThrow(InvalidLoginException::new);

        if (!passwordEncoder.matches(request.password(), account.getPasswordHash())) {
            throw new InvalidLoginException();
        }

        return RegistrationResponse.from(account);
    }
}
