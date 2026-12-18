package mk.ukim.finki.reels.model.dto;

import jakarta.validation.constraints.NotBlank;

public record AddLinkDto(@NotBlank String url) {
}
