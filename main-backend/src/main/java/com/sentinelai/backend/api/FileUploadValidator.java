package com.sentinelai.backend.api;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;
import org.springframework.web.multipart.MultipartFile;

import java.util.Locale;
import java.util.Set;

@Component
public class FileUploadValidator {

    private static final UploadRules IMAGE_RULES = new UploadRules(
            8L * 1024 * 1024,
            Set.of(".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"),
            Set.of("image/jpeg", "image/png", "image/webp", "image/bmp", "image/tiff"),
            "JPG, PNG, WEBP, BMP, or TIFF"
    );
    private static final UploadRules AUDIO_RULES = new UploadRules(
            20L * 1024 * 1024,
            Set.of(".wav", ".mp3", ".m4a", ".mp4", ".webm", ".ogg", ".flac"),
            Set.of("audio/wav", "audio/x-wav", "audio/mpeg", "audio/mp3", "audio/mp4", "audio/x-m4a", "audio/m4a", "audio/webm", "audio/ogg", "audio/flac", "audio/x-flac"),
            "WAV, MP3, M4A, WEBM, OGG, or FLAC"
    );
    private static final UploadRules VIDEO_RULES = new UploadRules(
            100L * 1024 * 1024,
            Set.of(".mp4", ".mov", ".mkv", ".webm", ".avi"),
            Set.of("video/mp4", "video/quicktime", "video/x-matroska", "video/webm", "video/x-msvideo", "video/avi"),
            "MP4, MOV, MKV, WEBM, or AVI"
    );

    public void validate(MultipartFile file, UploadType uploadType) {
        if (file == null || file.isEmpty()) {
            throw new InvalidUploadException(HttpStatus.BAD_REQUEST, "The uploaded " + uploadType.label + " file is empty.");
        }

        UploadRules rules = rulesFor(uploadType);
        if (file.getSize() > rules.maximumBytes) {
            throw new InvalidUploadException(
                    HttpStatus.PAYLOAD_TOO_LARGE,
                    "The uploaded " + uploadType.label + " exceeds the " + rules.maximumBytes / (1024 * 1024) + " MB limit."
            );
        }

        String filename = StringUtils.cleanPath(file.getOriginalFilename() == null ? "" : file.getOriginalFilename());
        String extension = StringUtils.getFilenameExtension(filename);
        String normalizedExtension = extension == null ? "" : "." + extension.toLowerCase(Locale.ROOT);
        String contentType = normalizeContentType(file.getContentType());
        if (!rules.extensions.contains(normalizedExtension)
                || (StringUtils.hasText(contentType) && !rules.contentTypes.contains(contentType))) {
            throw new InvalidUploadException(
                    HttpStatus.UNSUPPORTED_MEDIA_TYPE,
                    "Unsupported " + uploadType.label + " format. Upload " + rules.supportedFormats + "."
            );
        }
    }

    private UploadRules rulesFor(UploadType uploadType) {
        return switch (uploadType) {
            case IMAGE -> IMAGE_RULES;
            case AUDIO -> AUDIO_RULES;
            case VIDEO -> VIDEO_RULES;
        };
    }

    private String normalizeContentType(String contentType) {
        if (!StringUtils.hasText(contentType)) {
            return "";
        }
        return contentType.split(";", 2)[0].trim().toLowerCase(Locale.ROOT);
    }

    public enum UploadType {
        IMAGE("image"),
        AUDIO("audio"),
        VIDEO("video");

        private final String label;

        UploadType(String label) {
            this.label = label;
        }
    }

    private record UploadRules(
            long maximumBytes,
            Set<String> extensions,
            Set<String> contentTypes,
            String supportedFormats
    ) {
    }
}
