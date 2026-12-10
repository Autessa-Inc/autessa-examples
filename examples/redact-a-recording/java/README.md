# Redact a recording (Java)

> Uses early releases (0.x) of the Autessa libraries; APIs may change before 1.0.

The Java version of [Redact a recording](../README.md): send `../sample.wav` to SecurePass, print where the card number was, and save the redacted audio.

## Run it (3 steps)

1. Install the Autessa Java libraries once (not on Maven Central yet; see [deps/java/pom.xml](../../../deps/java/pom.xml)):
   ```bash
   git clone https://github.com/Autessa-Inc/autessa-java && (cd autessa-java && ./mvnw install -DskipTests)
   ```

   On Windows (PowerShell):

   ```powershell
   git clone https://github.com/Autessa-Inc/autessa-java
   Push-Location autessa-java
   .\mvnw.cmd install -DskipTests
   Pop-Location
   ```
2. `export AUTESSA_API_KEY="<keyId>:<secret>"` (PowerShell: `$env:AUTESSA_API_KEY = "<keyId>:<secret>"`)
3. `mvn -q compile exec:java` (or `mvn -q compile exec:java -Dexec.args=your-call.wav`; in PowerShell, quote that option: `"-Dexec.args=your-call.wav"`)

Java 17+ and Maven 3.9+.

## The lines that add Autessa

[RedactRecording.java](src/main/java/com/example/redact/RedactRecording.java):

```diff
+RedactItem item = Redact.fromEnv()
+    .redactFile(recording, new RedactRequest().addTypesItem(RedactionType.CARD_NUMBER)); // uploads and waits
 item.getRedactions().forEach(span ->
     System.out.println("redacted " + span.getType() + " from " + span.getStartMs() + " ms to " + span.getEndMs() + " ms"));
```

and in [pom.xml](pom.xml):

```diff
+    <dependency>
+      <groupId>com.autessa</groupId>
+      <artifactId>autessa-redact</artifactId>
+    </dependency>
```

## Expected output

```
status: COMPLETED
redacted CARD_NUMBER from 2000 ms to 4000 ms
saved redacted.wav 96044 bytes
```

(From the mock run; a real run reports where the digits really are.)

## Mock mode

```bash
python ../../_stub/mockrun.py --expect "POST /clients/call-redaction/redact" --expect-output "redacted CARD_NUMBER" \
  -- mvn -q compile exec:java
```

On Windows (PowerShell):

```powershell
python ..\..\_stub\mockrun.py --expect "POST /clients/call-redaction/redact" --expect-output "redacted CARD_NUMBER" `
  -- mvn -q compile exec:java
```

A real run needs `AUTESSA_API_KEY`.
