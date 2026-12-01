package com.sentinelai.backend.auth;

public class EmailAlreadyRegisteredException extends RuntimeException {

    EmailAlreadyRegisteredException() {
        super("An account with this email already exists.");
    }
}
