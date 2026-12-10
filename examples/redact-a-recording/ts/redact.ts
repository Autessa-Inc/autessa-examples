// Copyright 2026 Autessa, Inc.
// SPDX-License-Identifier: Apache-2.0
// Redact card numbers from a recording with SecurePass, then save the redacted audio.
import { writeFile } from 'node:fs/promises';
import { Redact } from '@autessa/redact';

const recording = process.argv[2] ?? new URL('../sample.wav', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');

const item = await new Redact().redactFile(recording, { types: ['CARD_NUMBER'] }); // reads AUTESSA_API_KEY

console.log('status:', item.status);
for (const span of item.redactions ?? []) {
  console.log(`redacted ${span.type} from ${span.startMs} ms to ${span.endMs} ms`);
}

const audio = new Uint8Array(await (await fetch(item.redactedAudioUrl!)).arrayBuffer()); // a short-lived link
await writeFile('redacted.wav', audio);
console.log('saved redacted.wav', audio.byteLength, 'bytes');
