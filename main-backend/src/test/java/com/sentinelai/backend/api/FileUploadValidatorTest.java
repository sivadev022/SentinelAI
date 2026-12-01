package com.sentinelai.backend.api;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.mock.web.MockMultipartFile;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class FileUploadValidatorTest {

    private final FileUploadValidator validator = new FileUploadValidator();

    @Test
    void acceptsAnAllowedImageUpload() {
        MockMultipartFile image = new MockMultipartFile(
                "file", "message.png", "image/png", new byte[]{1, 2, 3}
        );

        assertDoesNotThrow(() -> validator.validate(image, FileUploadValidator.UploadType.IMAGE));
    }

    @Test
    void rejectsMismatchedContentTypeAndExtension() {
        MockMultipartFile invalid = new MockMultipartFile(
                "file", "message.png", "text/plain", new byte[]{1, 2, 3}
        );

        InvalidUploadException exception = assertThrows(
                InvalidUploadException.class,
                () -> validator.validate(invalid, FileUploadValidator.UploadType.IMAGE)
        );

        assertEquals(HttpStatus.UNSUPPORTED_MEDIA_TYPE, exception.getStatus());
    }

    @Test
    void rejectsEmptyUploads() {
        MockMultipartFile empty = new MockMultipartFile("file", "clip.mp4", "video/mp4", new byte[0]);

        InvalidUploadException exception = assertThrows(
                InvalidUploadException.class,
                () -> validator.validate(empty, FileUploadValidator.UploadType.VIDEO)
        );

        assertEquals(HttpStatus.BAD_REQUEST, exception.getStatus());
    }
}
