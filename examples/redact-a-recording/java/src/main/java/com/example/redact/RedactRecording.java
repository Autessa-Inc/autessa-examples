/*
 * Copyright 2026 Autessa, Inc.
 * SPDX-License-Identifier: Apache-2.0
 */

package com.example.redact;

import com.autessa.generated.model.RedactItem;
import com.autessa.generated.model.RedactRequest;
import com.autessa.generated.model.RedactionType;
import com.autessa.redact.Redact;
import java.io.InputStream;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;

/** Redact card numbers from a recording with SecurePass, then save the redacted audio. */
public class RedactRecording {

  public static void main(String[] args) throws Exception {
    Path recording = Path.of(args.length > 0 ? args[0] : "../sample.wav");

    RedactItem item = Redact.fromEnv() // reads AUTESSA_API_KEY
        .redactFile(recording, new RedactRequest().addTypesItem(RedactionType.CARD_NUMBER)); // uploads and waits

    System.out.println("status: " + item.getStatus());
    item.getRedactions().forEach(span ->
        System.out.println("redacted " + span.getType() + " from " + span.getStartMs() + " ms to " + span.getEndMs() + " ms"));

    Path out = Path.of("redacted.wav");
    try (InputStream in = URI.create(item.getRedactedAudioUrl()).toURL().openStream()) { // a short-lived link
      Files.copy(in, out, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
    }
    System.out.println("saved " + out + " " + Files.size(out) + " bytes");
  }
}
